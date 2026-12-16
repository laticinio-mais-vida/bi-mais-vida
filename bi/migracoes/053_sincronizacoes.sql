-- Página Sincronização (bi/sincronizacao.py): o histórico de quando os dados do ERP chegaram ao site e os pedidos de
-- "Sincronizar agora". Cada linha é uma sincronização: uma leitura do ERP feita pelo coletor (pela agenda, a pedido de
-- alguém no site ou rodada à mão no servidor) ou um pacote que chegou do computador da empresa (a reserva).
-- O pedido nasce "aguardando"; o coletor o pega no sinal seguinte e a linha segue por "lendo" e "enviando" até "feito".
-- Só o site grava; as linhas com mais de 90 dias são apagadas.
CREATE TABLE sincronizacoes (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  origem text NOT NULL CHECK (origem IN ('agenda', 'pedido', 'manual', 'pc')),
  situacao text NOT NULL CHECK (situacao IN ('aguardando', 'lendo', 'enviando', 'feito', 'falhou', 'expirado',
                                             'recusado')),
  pedido_em timestamptz,                     -- só no pedido feito no site
  pedido_por bigint REFERENCES usuarios ON DELETE SET NULL,
  pedido_por_nome text,                      -- cópia: continua dizendo quem pediu depois que o usuário é excluído
  inicio timestamptz,                        -- quando o coletor começou a ler o ERP (ou a hora da cópia, no pacote do PC)
  fim timestamptz,                           -- quando ele terminou (leitura e envio)
  extraido_em text,                          -- a hora da leitura gravada no cache: liga a linha ao pacote que chegou
  data_ref date,                             -- até que dia vão os dados
  duracao real,                              -- segundos da leitura do ERP
  tamanho bigint,                            -- bytes do pacote
  recebido_em timestamptz,                   -- quando o site trocou os dados
  erro text CHECK (length(erro) <= 500),     -- por que falhou, expirou ou foi recusada
  criado_em timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX sincronizacoes_abertas ON sincronizacoes (id) WHERE situacao IN ('aguardando', 'lendo', 'enviando');
CREATE INDEX sincronizacoes_extraido ON sincronizacoes (extraido_em) WHERE extraido_em IS NOT NULL;
