# Execucao descartada: erro de procedimento

Nesta gravacao o celular tocou o arquivo com fluxo A = "OLA" e fluxo B = PRBS-7 (40 bits),
mas o receptor foi executado esperando fluxo B = "MUNDO".

O fluxo B recebido tem CRC valido (1 palavra corrigida) e e identico a PRBS-7 recebida na
execucao sistema_celular_pc_20261124_195108. Os "20 erros" do fluxo B em tdm.json vem da
comparacao com a referencia errada, nao de erros do canal. A execucao nao entra nas contagens.
