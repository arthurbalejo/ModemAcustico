"""Ensaios acusticos repetidos do sistema integrado, nas mesmas condicoes.

Cada transmissao (fluxo A e fluxo B com CRC-8 + Hamming (7,4) + TDM) e
classificada em uma categoria:

    recuperados          quadro encontrado, cabecalho e os dois fluxos com CRC ok
                         e iguais aos enviados
    rejeitado_crc        quadro encontrado, mas o CRC do cabecalho ou de algum
                         fluxo falhou (erro detectado, dado nao entregue)
    quadro_perdido       SFD abaixo do limiar: o quadro nao foi encontrado
    erro_nao_detectado   todos os CRCs ok, mas algum fluxo difere do enviado

Modos:
    uma-maquina   toca e grava no mesmo computador, N vezes seguidas
    celular       a cada execucao grava uma janela fixa enquanto o WAV e
                  tocado em outro aparelho (gere o WAV com `sistema tx`)
    arquivos      reclassifica WAVs ja gravados (reproduz a contagem)

Exemplos:
    python -m modem_py.ensaios uma-maquina -n 20 --condicoes "volume 50%, microfone 50%"
    python -m modem_py.sistema tx --a-texto OLA --b-texto MUNDO --wav tdm.wav
    python -m modem_py.ensaios celular -n 20 --gravar 10 --condicoes "30 cm, volume 50%"
    python -m modem_py.ensaios arquivos evidencias/ensaios_celular_*/execucao_*.wav

Cada ensaio gera evidencias/ensaios_<modo>_<data>/ com o WAV de cada
execucao, resumo.json, resumo.csv, resumo.md e resultados.png.
"""

import argparse
import csv
import json
import os
import time

import numpy as np

from . import _args, tdm
from .audio import read_wav, write_wav
from .config import RxConfig, TxConfig
from .evidence import decision_snr_db, frame_slice
from .framing import bits_to_text, text_to_bits
from .receiver import receive_bits
from .seq import compare_bits
from .sistema import best_frame
from .transmitter import transmit_bits

CATEGORIAS = ("recuperados", "rejeitado_crc", "quadro_perdido", "erro_nao_detectado")
ROTULOS = {
    "recuperados": "dois fluxos recuperados",
    "rejeitado_crc": "rejeitada pelo CRC",
    "quadro_perdido": "quadro perdido",
    "erro_nao_detectado": "erro nao detectado",
}


# ----------------------------------------------------------------------
# Classificacao de uma execucao
# ----------------------------------------------------------------------
def classificar(rx_info, tinfo, esperados):
    """Categoria de uma execucao e o motivo (texto curto)."""
    if not rx_info["ok"]:
        return "quadro_perdido", "SFD %.0f/32 abaixo do limiar" % abs(rx_info["peak"])
    falhas = []
    if not tinfo["cabecalho_ok"]:
        falhas.append("cabecalho")
    else:
        for nome, f in zip("AB", tinfo["fluxos"]):
            if not f.get("crc_ok", False):
                falhas.append("fluxo " + nome)
    if falhas:
        return "rejeitado_crc", "CRC falhou: " + ", ".join(falhas)
    return None, ""


# Pico da correlacao com o sinal transmitido, dividido pela mediana: ~4 em ruido,
# >= 18 nas gravacoes mais fracas dos ensaios (volume 10%).
LIMIAR_LOCALIZACAO = 10.0


def localizar_quadro(audio, y_tx, fs):
    """Onde o sinal transmitido esta na gravacao.

    Correlaciona o envelope complexo (banda da portadora) da gravacao com o do
    sinal transmitido inteiro, permitindo sobreposicao parcial. Devolve
    (inicio_s, fim_s, significancia); inicio < 0 ou fim > duracao indica que a
    gravacao comecou depois ou terminou antes do quadro (erro de procedimento).
    """
    from scipy.signal import butter, fftconvolve, hilbert, sosfiltfilt
    sos = butter(4, [1500, 2500], btype="bandpass", fs=fs, output="sos")
    ya = hilbert(sosfiltfilt(sos, np.asarray(audio, float)))
    ta = hilbert(np.asarray(y_tx, float))
    c = np.abs(fftconvolve(ya, np.conj(ta[::-1]), mode="full"))
    k = int(np.argmax(c))
    inicio = (k - (len(ta) - 1)) / fs
    return inicio, inicio + len(ta) / fs, float(c[k] / max(np.median(c), 1e-12))


def gravacao_incompleta(e):
    return bool(e.get("gravacao_incompleta", False))


def analisar(audio, esperados, rcfg=None, y_tx=None):
    """Audio recebido -> dict com a categoria e os detalhes da execucao.

    Com y_tx (sinal transmitido), tambem verifica se a gravacao contem o quadro
    inteiro; se nao contem, marca gravacao_incompleta (execucao descartada).
    """
    rcfg = rcfg or RxConfig()
    payload, rx_info = receive_bits(audio, rcfg)
    payload, rx_info = best_frame(rx_info, rcfg.sfd_threshold)
    a, b, tinfo = tdm.demux(payload)
    cat, motivo = classificar(rx_info, tinfo, esperados)
    # Sem quadro, o "cabecalho" lido e ruido: nada e separado.
    cab_ok = bool(rx_info["ok"] and tinfo["cabecalho_ok"])
    recebidos = [a, b] if cab_ok else [np.zeros(0, np.uint8)] * 2
    cmps = [compare_bits(e, r) for e, r in zip(esperados, recebidos)]
    if cat is None:
        if all(c["equal"] for c in cmps):
            cat, motivo = "recuperados", "CRCs ok, fluxos iguais aos enviados"
        else:
            cat, motivo = "erro_nao_detectado", "CRCs ok, mas fluxo diferente do enviado"
    snr = None
    if rx_info["ok"]:
        snr = decision_snr_db(rx_info["diag"]["samples"], frame_slice(rx_info))
    h = tinfo["cabecalho"]
    loc = {}
    if y_tx is not None and len(audio) >= 2:
        ini, fim, sig = localizar_quadro(audio, y_tx, rcfg.fa)
        dur = len(audio) / rcfg.fa
        loc = dict(inicio_quadro_s=round(ini, 2), fim_quadro_s=round(fim, 2),
                   significancia_localizacao=round(sig, 1),
                   gravacao_incompleta=bool(sig >= LIMIAR_LOCALIZACAO
                                            and (ini < 0 or fim > dur)))
    return dict(
        loc,
        categoria=cat, motivo=motivo,
        pico_sfd=float(rx_info["peak"]), quadro_ok=bool(rx_info["ok"]),
        snr_decisao_db=None if snr is None else round(float(snr), 1),
        pico_gravado=round(float(np.max(np.abs(audio))), 3) if len(audio) else 0.0,
        cabecalho_ok=cab_ok,
        correcoes_cabecalho=int(h["corrigidos"]) if rx_info["ok"] else 0,
        fluxos=[dict(nome=n,
                     crc_ok=bool(f.get("crc_ok", False)) if cab_ok else False,
                     correcoes=int(f.get("corrigidos", 0)) if cab_ok else 0,
                     erros=int(c["n_errors"]),
                     texto=bits_to_text(r) if cab_ok else None)
                for n, f, c, r in zip("AB", tinfo["fluxos"], cmps, recebidos)],
    )


# ----------------------------------------------------------------------
# Resumo
# ----------------------------------------------------------------------
def contar(execucoes):
    n = len(execucoes)
    cont = {c: sum(e["categoria"] == c for e in execucoes) for c in CATEGORIAS}
    pct = {c: (100.0 * v / n if n else 0.0) for c, v in cont.items()}
    return n, cont, pct


def imprimir_execucao(i, e):
    fa, fb = e["fluxos"]
    print("  %2d  %-23s SFD %3.0f  SNR %5s dB  cab %s  A: %s  B: %s"
          % (i, ROTULOS[e["categoria"]], abs(e["pico_sfd"]),
             "-" if e["snr_decisao_db"] is None else "%.1f" % e["snr_decisao_db"],
             "ok" if e["cabecalho_ok"] else "--",
             _fluxo_curto(fa), _fluxo_curto(fb)))


def _fluxo_curto(f):
    if f["texto"] is None:
        return "nao separado"
    return "%r CRC %s, %d corr." % (f["texto"], "ok" if f["crc_ok"] else "FALHOU",
                                    f["correcoes"])


def salvar_resumo(d, meta, execucoes):
    n, cont, pct = contar(execucoes)
    res = dict(meta, execucoes=n, contagem=cont, percentual=pct, detalhes=execucoes)
    with open(os.path.join(d, "resumo.json"), "w") as fh:
        json.dump(res, fh, indent=2, ensure_ascii=True)
    with open(os.path.join(d, "resumo.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["execucao", "arquivo", "categoria", "motivo", "pico_sfd", "snr_decisao_db",
                    "pico_gravado", "cabecalho_ok", "correcoes_cabecalho",
                    "A_crc_ok", "A_correcoes", "A_erros", "A_texto",
                    "B_crc_ok", "B_correcoes", "B_erros", "B_texto"])
        for i, e in enumerate(execucoes, 1):
            fa, fb = e["fluxos"]
            w.writerow([i, e.get("arquivo", ""), e["categoria"], e["motivo"], e["pico_sfd"],
                        e["snr_decisao_db"], e["pico_gravado"], e["cabecalho_ok"],
                        e["correcoes_cabecalho"],
                        fa["crc_ok"], fa["correcoes"], fa["erros"], fa["texto"],
                        fb["crc_ok"], fb["correcoes"], fb["erros"], fb["texto"]])
    linhas = ["# Ensaio: %s" % meta["cenario"], "",
              "- Data: %s" % meta["data"],
              "- Montagem: %s" % meta["montagem"],
              "- Condicoes: %s" % meta["condicoes"],
              "- Fluxos: A = %s, B = %s (slot %d, CRC-8 + Hamming (7,4))"
              % (meta["fluxo_a"], meta["fluxo_b"], meta["slot"]),
              "", "| Resultado | Execucoes | % |", "|---|---|---|"]
    for c in CATEGORIAS:
        linhas.append("| %s | %d | %.0f%% |" % (ROTULOS[c], cont[c], pct[c]))
    linhas.append("| **total** | **%d** | |" % n)
    if meta.get("descartadas"):
        linhas += ["", "Gravacoes descartadas por nao conterem o quadro inteiro (erro de "
                   "procedimento, nao entram na contagem): %d." % meta["descartadas"]]
    with open(os.path.join(d, "resumo.md"), "w") as fh:
        fh.write("\n".join(linhas) + "\n")
    plot_resultados(d, meta, execucoes)
    return res


def plot_resultados(d, meta, execucoes):
    from .evidence import C2, C3, CERR, INK2, _save, plt
    cores = {"recuperados": C3, "rejeitado_crc": C2, "quadro_perdido": "#b9b8b3",
             "erro_nao_detectado": CERR}
    n, cont, _ = contar(execucoes)
    fig, ax = plt.subplots(figsize=(7.4, 2.3))
    for i, e in enumerate(execucoes):
        ax.add_patch(plt.Rectangle((i + 0.08, 0.1), 0.84, 0.8, color=cores[e["categoria"]],
                                   linewidth=0))
    ax.set_xlim(0, max(n, 1))
    ax.set_ylim(0, 1)
    ax.set_yticks([])
    ax.grid(False)
    ax.set_xticks(np.arange(n) + 0.5)
    ax.set_xticklabels([str(i + 1) for i in range(n)], fontsize=7)
    ax.set_xlabel("execucao")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=cores[c], label="%s (%d)" % (ROTULOS[c], cont[c]))
                       for c in CATEGORIAS if cont[c] or c != "erro_nao_detectado"],
              loc="upper center", bbox_to_anchor=(0.5, -0.45), ncol=4, fontsize=8)
    ax.set_title("%s: %d execucoes" % (meta["montagem"], n), color=INK2, fontsize=9)
    return _save(fig, d, "resultados.png")


# ----------------------------------------------------------------------
# Modos
# ----------------------------------------------------------------------
def _meta(args, montagem, tcfg):
    return dict(cenario="ensaios_" + args.modo.replace("-", "_"),
                data=time.strftime("%Y-%m-%d %H:%M:%S"), montagem=montagem,
                condicoes=args.condicoes, fluxo_a=repr(args.a_texto),
                fluxo_b=repr(args.b_texto), slot=args.slot,
                tx_config=dict(rb=tcfg.rb, fp=tcfg.fp, fa=tcfg.fa))


def _esperados(args):
    return [text_to_bits(args.a_texto), text_to_bits(args.b_texto)]


def run_uma_maquina(args):
    from .audio import play_and_record
    tcfg, rcfg = _args.tx_cfg(args), _args.rx_cfg(args)
    esperados = _esperados(args)
    y_tx = transmit_bits(tdm.mux(esperados[0], esperados[1], args.slot), tcfg)
    d = _args.out_dir(args.evidencias, "ensaios_uma_maquina")
    os.makedirs(d, exist_ok=True)
    write_wav(os.path.join(d, "sinal_tx.wav"), y_tx, tcfg.fa)
    meta = _meta(args, "uma maquina (alto-falante -> microfone do mesmo computador)", tcfg)
    print("Ensaio em uma maquina: %d execucoes de %.2f s. Condicoes: %s"
          % (args.n, len(y_tx) / tcfg.fa, args.condicoes))
    execucoes = []
    for i in range(1, args.n + 1):
        y = play_and_record(y_tx, tcfg.fa, 0.5, 1.0, args.device)
        nome = "execucao_%02d.wav" % i
        write_wav(os.path.join(d, nome), y, tcfg.fa)
        e = analisar(y, esperados, rcfg, y_tx)
        e["arquivo"] = nome
        execucoes.append(e)
        imprimir_execucao(i, e)
        time.sleep(args.intervalo)
    return _fim(d, meta, execucoes)


def run_celular(args):
    from .audio import record
    tcfg, rcfg = _args.tx_cfg(args), _args.rx_cfg(args)
    esperados = _esperados(args)
    d = _args.out_dir(args.evidencias, "ensaios_celular")
    os.makedirs(d, exist_ok=True)
    meta = _meta(args, "dois aparelhos (celular toca o WAV, computador grava)", tcfg)
    print("Ensaio celular -> computador: %d execucoes, janela de %.0f s. Condicoes: %s"
          % (args.n, args.gravar, args.condicoes))
    print("A cada execucao: aperte Enter, espere aparecer 'gravando' e so entao de play.")
    print("Se a gravacao nao pegar o quadro inteiro, a execucao e descartada e repetida.")
    y_tx = transmit_bits(tdm.mux(esperados[0], esperados[1], args.slot), tcfg)
    execucoes, descartadas = [], []
    while len(execucoes) < args.n:
        i = len(execucoes) + 1
        input("Execucao %d/%d: Enter para gravar... " % (i, args.n))
        print("  gravando %.0f s: de play agora" % args.gravar)
        y = record(args.gravar, rcfg.fa, args.device)
        e = analisar(y, esperados, rcfg, y_tx)
        if gravacao_incompleta(e):
            nome = "descartada_%02d.wav" % (len(descartadas) + 1)
            write_wav(os.path.join(d, nome), y, rcfg.fa)
            e["arquivo"] = nome
            descartadas.append(e)
            print("  DESCARTADA: o quadro ficou de %.2f a %.2f s, fora da janela de %.0f s "
                  "(play cedo ou tarde demais). Repita." % (e["inicio_quadro_s"],
                                                           e["fim_quadro_s"], args.gravar))
            continue
        nome = "execucao_%02d.wav" % i
        write_wav(os.path.join(d, nome), y, rcfg.fa)
        e["arquivo"] = nome
        execucoes.append(e)
        imprimir_execucao(i, e)
    return _fim(d, meta, execucoes, descartadas)


def run_arquivos(args):
    tcfg, rcfg = _args.tx_cfg(args), _args.rx_cfg(args)
    esperados = _esperados(args)
    d = _args.out_dir(args.evidencias, "ensaios_arquivos")
    os.makedirs(d, exist_ok=True)
    meta = _meta(args, "reclassificacao de WAVs gravados", tcfg)
    y_tx = transmit_bits(tdm.mux(esperados[0], esperados[1], args.slot), tcfg)
    execucoes, descartadas = [], []
    for path in args.wavs:
        y, _ = read_wav(path, rcfg.fa)
        e = analisar(y, esperados, rcfg, y_tx)
        e["arquivo"] = path
        if gravacao_incompleta(e):
            descartadas.append(e)
            print("  DESCARTADA (quadro fora da gravacao): %s" % path)
            continue
        execucoes.append(e)
        imprimir_execucao(len(execucoes), e)
    return _fim(d, meta, execucoes, descartadas)


def _fim(d, meta, execucoes, descartadas=()):
    meta = dict(meta, descartadas=len(descartadas), detalhes_descartadas=list(descartadas))
    res = salvar_resumo(d, meta, execucoes)
    print()
    if descartadas:
        print("  %d gravacao(oes) descartada(s) por nao conter o quadro inteiro (nao contam)"
              % len(descartadas))
    for c in CATEGORIAS:
        print("  %-23s %2d de %d (%.0f%%)" % (ROTULOS[c], res["contagem"][c],
                                             res["execucoes"], res["percentual"][c]))
    print("Evidencias em %s" % d)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Ensaios acusticos repetidos do sistema integrado")
    sub = p.add_subparsers(dest="modo", required=True)

    def comuns(s):
        s.add_argument("--a-texto", default="OLA", help="fluxo A (padrao OLA)")
        s.add_argument("--b-texto", default="MUNDO", help="fluxo B (padrao MUNDO)")
        s.add_argument("--slot", type=int, default=tdm.SLOT_BITS)
        s.add_argument("--condicoes", default="nao informadas",
                       help="texto livre: volume, distancia, ganho do microfone, ambiente")
        s.add_argument("--evidencias", default="evidencias", metavar="DIR")
        _args.add_link_args(s)
        _args.add_rx_args(s)

    u = sub.add_parser("uma-maquina", help="toca e grava no mesmo computador")
    comuns(u)
    u.add_argument("-n", type=int, default=20, help="numero de execucoes (padrao 20)")
    u.add_argument("--intervalo", type=float, default=1.0, help="pausa entre execucoes (s)")
    u.set_defaults(func=run_uma_maquina)

    c = sub.add_parser("celular", help="grava enquanto outro aparelho toca o WAV")
    comuns(c)
    c.add_argument("-n", type=int, default=20)
    c.add_argument("--gravar", type=float, default=12.0, help="janela de gravacao (s)")
    c.set_defaults(func=run_celular)

    a = sub.add_parser("arquivos", help="reclassifica WAVs ja gravados")
    comuns(a)
    a.add_argument("wavs", nargs="+")
    a.set_defaults(func=run_arquivos)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
