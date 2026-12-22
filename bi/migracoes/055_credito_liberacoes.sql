-- Liberação temporária (página Reavaliação de Crédito, bi/liberacao.py): o limite, o prazo ou os dois são liberados só
-- para uma venda e voltam ao normal um dia útil depois. Cada linha é uma liberação: o valor normal e o temporário de
-- cada campo liberado (vazios nos dois = o campo não foi mexido), a justificativa, quem liberou, quando volta e como
-- terminou. A ida e a volta são pedidos de gravação no ERP como os outros (credito_gravacoes), com a origem
-- "liberacao" e "volta" e, em id_origem, a liberação. Só o site grava; as linhas não são apagadas.
ALTER TABLE credito_gravacoes DROP CONSTRAINT credito_gravacoes_origem_check;
ALTER TABLE credito_gravacoes ADD CONSTRAINT credito_gravacoes_origem_check
  CHECK (origem IN ('reanalise', 'capa', 'liberacao', 'volta'));

CREATE TABLE credito_liberacoes (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  chave uuid NOT NULL UNIQUE,                -- a do formulário: o mesmo envio repetido (clique duplo) grava uma vez só
  id_cliente integer NOT NULL,
  cliente text NOT NULL,                     -- o nome na hora
  regiao text NOT NULL CHECK (regiao IN ('ES', 'BA')),  -- o calendário de dias úteis que valeu para a volta
  -- O limite: o do cadastro na hora (para onde volta) e o temporário. Vazios = o limite não foi liberado.
  limite_normal numeric(14, 2) CHECK (limite_normal >= 0),
  limite_temporario numeric(14, 2) CHECK (limite_temporario >= 0),
  -- O prazo (o número e o nome da opção de pagamento do ERP). Vazios = o prazo não foi liberado.
  id_prazo_normal integer CHECK (id_prazo_normal > 0),
  prazo_normal text,
  id_prazo_temporario integer CHECK (id_prazo_temporario > 0),
  prazo_temporario text,
  justificativa text NOT NULL CHECK (length(justificativa) BETWEEN 1 AND 2000),
  feita_em timestamptz NOT NULL DEFAULT now(),
  feita_por bigint REFERENCES usuarios ON DELETE SET NULL,
  feita_por_nome text,                       -- cópia: continua dizendo quem liberou depois que o usuário é excluído
  volta_em timestamptz NOT NULL,             -- a partir de quando o painel manda o cadastro voltar ao normal
  tentar_em timestamptz,                     -- depois de uma volta que não deu: quando tentar de novo
  -- gravando: a ida foi pedida ao coletor; em_vigor: o cadastro está com o temporário; voltando: a volta foi pedida;
  -- encerrada: acabou (o desfecho diz como); nao_gravada: a ida não deu; problema: a volta não deu e precisa de alguém
  situacao text NOT NULL DEFAULT 'gravando' CHECK (situacao IN ('gravando', 'em_vigor', 'voltando', 'encerrada',
                                                                 'nao_gravada', 'problema')),
  encerrada_em timestamptz,
  desfecho text CHECK (length(desfecho) <= 600),  -- como terminou, ou por que não deu, em palavras
  voltou_limite boolean,                     -- o painel devolveu o limite ao normal? (vazio = não foi liberado, ou ainda não voltou)
  voltou_prazo boolean,
  encerrada_por bigint REFERENCES usuarios ON DELETE SET NULL,  -- quem mandou voltar antes da hora ou deu por resolvida
  encerrada_por_nome text,
  CHECK ((limite_temporario IS NULL) = (limite_normal IS NULL)),
  CHECK ((id_prazo_temporario IS NULL) = (id_prazo_normal IS NULL)),
  CHECK (limite_temporario IS NOT NULL OR id_prazo_temporario IS NOT NULL)
);
-- Uma liberação em aberto por cliente (a que precisa de atenção também segura a vaga: o cadastro pode estar com o
-- valor temporário, e uma liberação nova tomaria esse valor como o normal):
CREATE UNIQUE INDEX credito_liberacoes_aberta ON credito_liberacoes (id_cliente)
  WHERE situacao IN ('gravando', 'em_vigor', 'voltando', 'problema');
CREATE INDEX credito_liberacoes_cliente ON credito_liberacoes (id_cliente, id DESC);
