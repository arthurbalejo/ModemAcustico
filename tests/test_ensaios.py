"""Testes da classificacao dos ensaios repetidos (modem_py/ensaios.py).

Usam audio simulado; a transmissao acustica e feita com
`python -m modem_py.ensaios uma-maquina` ou `celular`.
"""

import json

import numpy as np

from modem_py import ensaios, tdm
from modem_py.audio import write_wav
from modem_py.channel import ChannelConfig, apply_channel, flip_bits
from modem_py.framing import build_frame, text_to_bits
from modem_py.transmitter import modulate, normalize, transmit_bits

A, B = text_to_bits("OLA"), text_to_bits("MUNDO")


def _audio(payload):
    """Payload -> audio pelo transmissor normal, com silencio antes e depois."""
    y = transmit_bits(payload)
    return np.concatenate([np.zeros(4000), y, np.zeros(4000)])


def _audio_com_erros(posicoes):
    """Inverte bits do payload TDM antes de modular (erro controlado)."""
    payload = flip_bits(tdm.mux(A, B), posicoes)
    passband, _ = modulate(build_frame(payload))
    return np.concatenate([np.zeros(4000), normalize(passband), np.zeros(4000)])


def test_recuperados():
    e = ensaios.analisar(_audio(tdm.mux(A, B)), [A, B])
    assert e["categoria"] == "recuperados"
    assert [f["texto"] for f in e["fluxos"]] == ["OLA", "MUNDO"]


def test_recuperados_com_correcao():
    p = tdm.HEADER_BITS + 3                      # 1 erro na primeira palavra de A
    e = ensaios.analisar(_audio_com_erros([p]), [A, B])
    assert e["categoria"] == "recuperados"
    assert e["fluxos"][0]["correcoes"] == 1


def test_rejeitado_crc_no_fluxo():
    p = tdm.HEADER_BITS                          # 2 erros na mesma palavra de A
    e = ensaios.analisar(_audio_com_erros([p, p + 4]), [A, B])
    assert e["categoria"] == "rejeitado_crc"
    assert "fluxo A" in e["motivo"]
    assert e["fluxos"][1]["crc_ok"] and e["fluxos"][1]["texto"] == "MUNDO"


def test_rejeitado_crc_no_cabecalho():
    e = ensaios.analisar(_audio_com_erros([0, 4]), [A, B])
    assert e["categoria"] == "rejeitado_crc"
    assert "cabecalho" in e["motivo"]
    assert all(f["texto"] is None for f in e["fluxos"])


def test_quadro_perdido():
    rng = np.random.default_rng(0)
    e = ensaios.analisar(rng.normal(0, 0.1, 40000), [A, B])
    assert e["categoria"] == "quadro_perdido"
    assert not e["quadro_ok"]


def test_erro_nao_detectado():
    # Fluxos validos, mas diferentes dos esperados: os CRCs passam.
    e = ensaios.analisar(_audio(tdm.mux(A, text_to_bits("MUNNO"))), [A, B])
    assert e["categoria"] == "erro_nao_detectado"


def test_canal_realista():
    y = apply_channel(transmit_bits(tdm.mux(A, B)), 8000, 100,
                      ChannelConfig(gain=0.3, phase_rad=1.0, freq_offset_hz=0.5,
                                    clock_ppm=100, ebn0_db=12, seed=1))
    assert ensaios.analisar(y, [A, B])["categoria"] == "recuperados"


def test_cli_arquivos_gera_resumo(tmp_path):
    wavs = []
    for i, y in enumerate([_audio(tdm.mux(A, B)), _audio_com_erros([0, 4]),
                           np.random.default_rng(1).normal(0, 0.1, 40000)]):
        path = str(tmp_path / ("e%d.wav" % i))
        write_wav(path, y / max(1.0, np.abs(y).max()), 8000)
        wavs.append(path)
    assert ensaios.main(["arquivos", "--evidencias", str(tmp_path / "ev")] + wavs) == 0
    (d,) = list((tmp_path / "ev").glob("ensaios_arquivos_*"))
    res = json.loads((d / "resumo.json").read_text())
    assert res["execucoes"] == 3
    assert res["contagem"] == dict(recuperados=1, rejeitado_crc=1, quadro_perdido=1,
                                   erro_nao_detectado=0)
    for name in ("resumo.csv", "resumo.md", "resultados.png"):
        assert (d / name).exists()


def test_gravacao_cortada_e_descartada():
    y_tx = transmit_bits(tdm.mux(A, B))
    inteira = _audio(tdm.mux(A, B))
    cortada = inteira[: 4000 + len(y_tx) // 2]       # gravacao parou no meio do quadro
    assert not ensaios.analisar(inteira, [A, B], y_tx=y_tx)["gravacao_incompleta"]
    e = ensaios.analisar(cortada, [A, B], y_tx=y_tx)
    assert e["gravacao_incompleta"] and e["fim_quadro_s"] > len(cortada) / 8000


def test_ruido_nao_e_tomado_por_quadro_cortado():
    y_tx = transmit_bits(tdm.mux(A, B))
    ruido = np.random.default_rng(2).normal(0, 0.1, 40000)
    assert not ensaios.analisar(ruido, [A, B], y_tx=y_tx)["gravacao_incompleta"]
