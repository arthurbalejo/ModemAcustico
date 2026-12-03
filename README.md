# Modem acústico com CRC-8, Hamming (7,4) e TDM

UFSM00050 Comunicação de Dados, turma 10_312, 2026/2. Prof. Carlos Henrique Barriquello.
Equipe: Arthur Balejo (202121423), Claus Lorenzo Braccini da Silva (202020817) e Renato Ramos Machado (2023510230).

Modem acústico BPSK (100 bit/s, portadora de 2 kHz, amostragem de 8 kHz) portado para Python a partir do
código-base `modem_acustico.zip` (MATLAB/Octave). Sobre o enlace foram acrescentados detecção de erros (CRC-8),
correção de erros (Hamming (7,4)) e multiplexação por divisão de tempo (TDM) de dois fluxos.

Repositório: https://github.com/arthurbalejo/ModemAcustico

## Autorização para uso de Python

O trabalho pede código executável em MATLAB/Octave. A equipe propôs Python no Marco 1, e **o uso de Python foi
autorizado pelo professor em 06/11/2026**, como registrado no relatório do Marco 2. Cada arquivo do código-base
tem um correspondente direto em `modem_py/` (tabela em [Estrutura do código](#estrutura-do-código)).

## Dependências

| Dependência | Versão | Para quê |
|---|---|---|
| Python | 3.10 ou mais nova (testado com 3.12.3) | |
| numpy | ≥ 1.26 (testado com 2.5.5) | vetores e sinais |
| scipy | ≥ 1.11 (testado com 1.18.1) | filtros, reamostragem, WAV |
| matplotlib | ≥ 3.8 (testado com 3.11.2) | figuras das evidências |
| sounddevice | ≥ 0.4 (testado com 0.5.6) | tocar e gravar na placa de som |
| pytest | ≥ 8 (testado com 9.2.0) | testes automáticos |
| **PortAudio** (biblioteca do sistema) | qualquer | usada pelo sounddevice; **no Linux precisa ser instalada à parte** |

Os pacotes Python estão em `requirements.txt`. A PortAudio só é necessária para tocar e gravar áudio; a simulação e
os testes automáticos funcionam sem ela. Sem a PortAudio, os modos acústicos param com
`OSError: PortAudio library not found`.

```bash
sudo apt install libportaudio2        # Ubuntu/Debian
sudo dnf install portaudio            # Fedora
# Windows e macOS: a PortAudio já vem com o pacote sounddevice
```

## Instalação

```bash
git clone https://github.com/arthurbalejo/ModemAcustico.git
cd ModemAcustico
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q        # 85 testes passam; 4 são pulados sem as gravações do código-base
```

No Windows, troque `.venv/bin/python` por `.venv\Scripts\python`. Os comandos abaixo usam `python`, que é o
`.venv/bin/python` depois da instalação.

## Pontos de entrada

| Programa | Comando | Função |
|---|---|---|
| **Sistema integrado** | `python -m modem_py.sistema {simular,tx,rx,acustico}` | dois fluxos → CRC-8 → Hamming → TDM → BPSK e o inverso |
| Ensaios repetidos | `python -m modem_py.ensaios {uma-maquina,celular,arquivos}` | N transmissões nas mesmas condições e contagem dos resultados |
| Transmissor do enlace | `python -m modem_py.tx` | equivale ao `tx.m` (só o enlace, sem CRC/Hamming/TDM) |
| Receptor do enlace | `python -m modem_py.rx` | equivale ao `rx.m` |
| Simulação do enlace | `python -m modem_py.simular` | cenários simulados e curva de BER (T2–T6, T10) |
| Enlace em uma máquina | `python -m modem_py.acustico` | alto-falante → microfone do mesmo computador (T7) |
| Testes de CRC e Hamming | `python -m modem_py.testes_fec` | T11–T14, evidências em `evidencias/fec/` |

Funções para outras camadas: `transmitter.transmit_bits(bits) -> audio`,
`receiver.receive_bits(audio) -> (bits, info)`, `fec.protect(bits)` / `fec.recover(bits, n)`,
`tdm.mux(a, b)` / `tdm.demux(bits) -> (a, b, info)`.

## Como executar o sistema integrado (`sistema.py`)

Ordem dos blocos:

```
TX: fluxo A, fluxo B -> CRC-8 -> Hamming (7,4) -> MUX TDM (+ cabeçalho protegido) -> quadro -> BPSK -> alto-falante
RX: microfone -> passa-faixa, AGC, Costas, cedo-tarde, decisão -> SFD -> DEMUX TDM -> Hamming (7,4) -> CRC-8 -> A', B'
```

O programa tem quatro modos.

### 1. Simulação (sem placa de som)

```bash
python -m modem_py.sistema simular --a-texto OLA --b-texto MUNDO
python -m modem_py.sistema simular --a-texto OLA --b-texto MUNDO --erros 6 --evidencias evidencias
```

Passa os dois fluxos pela cadeia completa com o canal simulado de `channel.py` (ganho 0,3, fase 1 rad, desvio de
0,5 Hz, relógio de 100 ppm, Eb/N0 = 12 dB). `--erros N` inverte N bits sorteados entre o enlace e o DEMUX, para
mostrar a correção e a detecção. `--ideal` liga o TX direto no RX.

### 2. Uma máquina (alto-falante → microfone)

```bash
python -m modem_py.sistema acustico --a-texto OLA --b-texto MUNDO
```

Toca e grava ao mesmo tempo. As evidências vão para `evidencias/sistema_acustico_1maquina_<data>/`.

### 3. Dois aparelhos (por exemplo, celular → computador)

No computador, gere o áudio do transmissor:

```bash
python -m modem_py.sistema tx --a-texto OLA --b-texto MUNDO --wav tdm.wav
```

Passe o `tdm.wav` para o celular, por exemplo servindo-o na rede local com `python3 -m http.server 8000` e
abrindo `http://<ip-do-computador>:8000/tdm.wav` no navegador do celular. Desligue efeitos de áudio do celular
(Dolby Atmos e equalizadores). Depois, inicie o receptor e dê play no celular logo em seguida:

```bash
python -m modem_py.sistema rx --gravar 15 --nivel 0.02 --esperado-a-texto OLA --esperado-b-texto MUNDO --evidencias evidencias --cenario sistema_celular_pc
```

Para tocar direto da placa de som de outro computador: `python -m modem_py.sistema tx --a-texto OLA --b-texto MUNDO --tocar`.

### 4. Decodificar um WAV gravado

```bash
python -m modem_py.sistema rx --wav captura.wav --esperado-a-texto OLA --esperado-b-texto MUNDO
```

WAVs em outra taxa (por exemplo, 44,1 kHz) são reamostrados para 8 kHz.

### O que a saída mostra

```
Enlace: SFD ok (pico 32/32), 27 bytes
Cabecalho TDM: n_A=24, n_B=40, slot=7, FEC=sim, CRC ok, 0 bloco(s) corrigido(s)
Fluxo A: 24 bits, CRC ok, 2 correcao(oes), 0 erros (BER = 0)
  texto: 'OLA'
Fluxo B: 40 bits, CRC ok, 0 correcao(oes), 0 erros (BER = 0)
  texto: 'MUNDO'
```

- `SFD NAO encontrado`: o quadro foi perdido.
- `correcao(oes)`: palavras corrigidas pelo Hamming.
- `CRC FALHOU`: o erro foi detectado e o fluxo não deve ser usado.

### Opções principais

| Opção | Modos | Efeito |
|---|---|---|
| `--a-texto`, `--a-prbs N`, `--a-bits` (idem `--b-…`) | simular, tx, acustico | conteúdo de cada fluxo |
| `--esperado-a-texto`, `--esperado-b-texto`… | rx | sequência enviada, para comparar bit a bit |
| `--slot N` | simular, tx, acustico | bits por slot TDM, de 1 a 16 (padrão 7 = uma palavra Hamming) |
| `--sem-fec` | simular, tx, acustico | multiplexa sem CRC/Hamming |
| `--erros N`, `--ebn0 dB`, `--ideal`, `--semente` | simular | erros injetados e canal simulado |
| `--wav ARQ`, `--tocar`, `--repetir N`, `--pausa S` | tx | salvar ou tocar o sinal, várias cópias |
| `--wav ARQ` ou `--gravar S`, `--nivel X` | rx | origem do sinal e limiar de detecção |
| `--evidencias DIR`, `--cenario NOME` | todos | onde salvar figuras, WAV e JSON |
| `--professor` | simular, rx, acustico | receptor idêntico ao `receptor_2.m` (sem passa-faixa, AGC e passa-baixas) |
| `--device N` | tx, rx, acustico | dispositivo de áudio (índice de `python -m sounddevice`) |

## Ensaios repetidos (`ensaios.py`)

Repete a transmissão N vezes nas mesmas condições e classifica cada execução em:

| Resultado | Critério |
|---|---|
| dois fluxos recuperados | quadro encontrado, cabeçalho e os dois fluxos com CRC válido e iguais aos enviados |
| rejeitada pelo CRC | quadro encontrado, mas o CRC do cabeçalho ou de algum fluxo falhou |
| quadro perdido | correlação com o SFD abaixo do limiar (28,8 de 32) |
| erro não detectado | todos os CRCs válidos, mas algum fluxo diferente do enviado |

```bash
# uma máquina: 20 execuções automáticas
python -m modem_py.ensaios uma-maquina -n 20 --condicoes "volume 50%, microfone 50%, sala silenciosa"

# celular -> computador: gere o WAV com `sistema tx` (acima); a cada execução, Enter e play no celular
python -m modem_py.ensaios celular -n 20 --condicoes "30 cm, volume do celular 50%, microfone 50%"

# reclassificar WAVs já gravados (reproduz a contagem sem placa de som)
python -m modem_py.ensaios arquivos evidencias/ensaios_celular_*/execucao_*.wav
```

No modo `celular`, aperte Enter, espere aparecer `gravando` e só então dê play. O script localiza o quadro na
gravação (correlação com o sinal transmitido) e, se a gravação começou depois ou terminou antes do quadro, descarta a
execução como erro de procedimento e a repete; as descartadas ficam registradas no resumo, fora da contagem.

Cada ensaio gera `evidencias/ensaios_<modo>_<data>/` com o WAV de cada execução, `resumo.md` (tabela),
`resumo.csv`, `resumo.json` e `resultados.png`.

## Testes

| Testes | Tipo | Onde |
|---|---|---|
| T1–T5, T10: filtro, quadro, laço ideal, canal realista, fase de 180°, limiar do SFD, BER | software | `tests/test_modem.py`, `python -m modem_py.simular` |
| T6: gravações do código-base | acústico (professor) | `tests/test_modem.py` (precisa de `../modem_acustico/sinal/`) |
| T7–T9: enlace em uma máquina e entre aparelhos | acústico | `modem_py.acustico`, `modem_py.tx` / `modem_py.rx` |
| T11–T14: CRC-8 e Hamming (7,4) | software | `tests/test_fec.py`, `python -m modem_py.testes_fec` |
| T15–T17: TDM (dois fluxos, erro no cabeçalho, erro em um só fluxo) | software | `tests/test_tdm.py` |
| Sistema integrado | software | `tests/test_tdm.py`, `sistema simular` |
| T18: sistema integrado acústico | acústico | `sistema acustico`, `sistema rx`, `ensaios` |
| Classificação dos ensaios | software | `tests/test_ensaios.py` |

Nos testes em software, os erros são introduzidos de forma controlada com `channel.flip_bits(bits, posições)`,
diretamente nos bits, sem passar pelo canal acústico.

## Evidências

Cada execução salva uma pasta em `evidencias/` com o WAV gravado, as figuras (bits enviados × recebidos, correlação
com o SFD, olho, constelação, espectro, sincronização e ocupação dos slots TDM) e `relatorio.json` / `tdm.json`.

| Pastas | Conteúdo |
|---|---|
| `simulacao/`, `wav_professor/` | simulação do enlace e gravações do código-base (Marco 2) |
| `acustico_1maquina_*`, `acustico_2aparelhos_*` | enlace básico acústico, 06/11 |
| `fec/` | T11–T14 |
| `sistema_celular_pc*_20261124_*` | sistema integrado, celular → computador, 24/11 |
| `sistema_acustico_1maquina_20261127_*`, `sistema_celular_pc_20261127_*` | sistema integrado, 27/11 |
| `ensaios_*` | ensaios repetidos nas mesmas condições |

A pasta `sistema_celular_pc_2_fluxos_erroB_20261124_200237` é um **erro de procedimento**: o celular tocou o
arquivo com "OLA" + PRBS-7 enquanto o receptor esperava "OLA" + "MUNDO". O fluxo B recebido tem CRC válido e é
idêntico à PRBS da execução das 19:51; os erros apontados vêm da comparação com a referência errada.

## Estrutura do código

| Código-base (Octave) | Python (`modem_py/`) | Função |
|---|---|---|
| `tx.m` | `tx.py` | ponto de entrada do transmissor do enlace |
| `transmissor.m` | `transmitter.py`, `framing.py` | quadro, codificação polar, filtro RC, modulação |
| `rcosine.m`, `rcosflt.m` | `rcos.py` | filtro cosseno levantado |
| `rx.m` | `rx.py` | captura e ponto de entrada do receptor do enlace |
| `receptor_2.m` | `receiver.py`, `framing.py` | Costas, cedo-tarde, decisão, SFD |
| `teste.m` | `simular.py`, `tests/` | laço TX → RX em software |
| `teste_play.m`, `teste_rec.m` | `audio.py`, `acustico.py` | reprodução e captura |
| – | `channel.py` | canal simulado e `flip_bits` |
| – | `fec.py`, `testes_fec.py` | CRC-8 e Hamming (7,4) |
| – | `tdm.py` | MUX/DEMUX TDM com cabeçalho protegido |
| – | `sistema.py` | sistema integrado |
| – | `ensaios.py` | ensaios repetidos e contagem dos resultados |
| – | `evidence.py`, `config.py`, `seq.py`, `_args.py` | figuras e relatórios, parâmetros, PRBS, linha de comando |

A documentação do enlace está em `docs/` (vault do Obsidian; comece por `docs/00 - Índice.md`).
