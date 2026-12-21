-- Gravação no ERP (página Reavaliação de Crédito, bi/gravacao.py): cada linha é um pedido para o coletor pôr no cadastro
-- do ERP o limite e o prazo da decisão de crédito mais recente de um cliente (uma reanálise pelo parecer ou uma capa de
-- análise). O pedido nasce "aguardando"; o site o entrega ao coletor na resposta do sinal, como uma ordem assinada
-- (bi/ordem_gravacao.py), e o resultado volta no sinal seguinte. O ERP não guarda quem mudou um limite: o registro de
-- quem pediu, quando, o que havia antes e o que foi gravado fica aqui. Só o site grava; as linhas não são apagadas.
CREATE TABLE credito_gravacoes (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  id_cliente integer NOT NULL,
  cliente text NOT NULL,                     -- o nome na hora
  origem text NOT NULL CHECK (origem IN ('reanalise', 'capa')),
  id_origem bigint NOT NULL,                 -- a decisão gravada: credito_reanalises.id ou credito_capas.id
  -- O cadastro do ERP que a pessoa viu ao pedir (o coletor só grava se ele ainda estiver assim):
  limite_antes numeric(14, 2) NOT NULL CHECK (limite_antes >= 0),
  id_prazo_antes integer NOT NULL CHECK (id_prazo_antes >= 0),  -- o número do prazo no ERP; 0 = estava sem prazo
  prazo_antes text,
  -- O que vai para o cadastro:
  limite_novo numeric(14, 2) NOT NULL CHECK (limite_novo >= 0),  -- 0 = cortou o crédito
  id_prazo_novo integer NOT NULL CHECK (id_prazo_novo > 0),
  prazo_novo text NOT NULL CHECK (prazo_novo <> ''),
  situacao text NOT NULL DEFAULT 'aguardando' CHECK (situacao IN ('aguardando', 'gravado', 'ja_estava', 'recusado',
                                                                  'falhou', 'expirado')),
  pedido_em timestamptz NOT NULL DEFAULT now(),
  pedido_por bigint REFERENCES usuarios ON DELETE SET NULL,
  pedido_por_nome text,                      -- cópia: continua dizendo quem pediu depois que o usuário é excluído
  tentativas integer NOT NULL DEFAULT 0,     -- vezes em que o coletor achou o cadastro em uso no ERP e desistiu sem gravar
  tentativa_em timestamp,                    -- a hora (do coletor) da última dessas tentativas
  resolvido_em timestamptz,                  -- quando o site soube do resultado (ou desistiu de esperar)
  gravado_em timestamp,                      -- a hora (do coletor) em que ele atendeu: gravou, achou já gravado ou recusou
  -- O que o coletor achou no cadastro antes de gravar ou ao recusar:
  limite_lido numeric(14, 2),
  id_prazo_lido integer,
  prazo_lido text,
  codigo text,                               -- por que foi recusado: mudou, prazo, sem_cliente, desligada ou invalida
  erro text CHECK (length(erro) <= 500)      -- o motivo, em palavras
);
-- Uma gravação em andamento por cliente:
CREATE UNIQUE INDEX credito_gravacoes_aberta ON credito_gravacoes (id_cliente) WHERE situacao = 'aguardando';
CREATE INDEX credito_gravacoes_cliente ON credito_gravacoes (id_cliente, id DESC);
