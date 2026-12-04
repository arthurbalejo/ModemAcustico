# Ensaio: ensaios_uma_maquina

- Data: 2026-12-02 19:10:38
- Montagem: uma maquina (alto-falante -> microfone do mesmo computador)
- Condicoes: Acer Nitro AN515-51 (Ubuntu), alto-falante e microfone internos; volume de reproducao 15% e de captura 30% (pactl); ambiente silencioso
- Fluxos: A = 'OLA', B = 'MUNDO' (slot 7, CRC-8 + Hamming (7,4))

| Resultado | Execucoes | % |
|---|---|---|
| dois fluxos recuperados | 17 | 85% |
| rejeitada pelo CRC | 0 | 0% |
| quadro perdido | 3 | 15% |
| erro nao detectado | 0 | 0% |
| **total** | **20** | |
