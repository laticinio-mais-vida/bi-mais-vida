-- Trocas de setor e de aba da planilha (página Custo Pessoal, bi/gravacao_setor.py): cada linha é uma troca pedida na
-- página, com quem pediu, quando, o que havia antes e o novo. Duas espécies:
-- - destino 'bi': fica só no cadastro do BI (rh_cadastro): a aba da planilha de qualquer pessoa, e o setor de quem não é
--   da Laticínio (Transportadora, Fazenda) ou não tem um cadastro ativo único no ERP. Nasce 'feito'.
-- - destino 'erp': o setor de quem é da Laticínio vai para o cadastro do funcionário no ERP (FUNCIONARIOS.ID_SETOR) pelo
--   coletor, como a gravação do limite e do prazo (credito_gravacoes, migração 054): nasce 'aguardando', o site entrega
--   a ordem assinada na resposta do sinal e o resultado volta no sinal seguinte. O rh_cadastro só muda quando o coletor
--   confirma (gravado ou ja_estava): o BI e o ERP não ficam diferentes.
-- O número vem da mesma sequência de credito_gravacoes: o resultado do coletor volta só com o número e a hora do pedido,
-- e assim um resultado nunca cai num pedido do outro tipo. Só o site grava; as linhas não são apagadas.
CREATE TABLE rh_trocas_setor (
  id bigint PRIMARY KEY DEFAULT nextval('credito_gravacoes_id_seq'),
  cpf text NOT NULL CHECK (cpf ~ '^[0-9]{11}$'),
  nome text NOT NULL,                        -- o nome na hora
  campo text NOT NULL CHECK (campo IN ('setor', 'grupo')),  -- grupo = a aba da planilha
  antes text,                                -- o que o cadastro do BI tinha (vazio = sem setor)
  novo text NOT NULL CHECK (length(novo) BETWEEN 1 AND 120),
  destino text NOT NULL CHECK (destino IN ('bi', 'erp')),
  -- Só no destino 'erp': o cadastro do ERP que a pessoa viu ao pedir (o coletor só grava se ele ainda estiver assim)
  id_funcionario integer CHECK (id_funcionario > 0),
  id_setor_antes integer CHECK (id_setor_antes >= 0),  -- 0 = estava sem setor
  id_setor_novo integer CHECK (id_setor_novo > 0),
  situacao text NOT NULL CHECK (situacao IN ('feito', 'aguardando', 'gravado', 'ja_estava', 'recusado', 'falhou',
                                             'expirado')),
  pedido_em timestamptz NOT NULL DEFAULT now(),
  pedido_por bigint REFERENCES usuarios ON DELETE SET NULL,
  pedido_por_nome text,                      -- cópia: continua dizendo quem pediu depois que o usuário é excluído
  tentativas integer NOT NULL DEFAULT 0,     -- vezes em que o coletor achou o cadastro em uso no ERP e desistiu sem gravar
  tentativa_em timestamp,
  resolvido_em timestamptz,                  -- quando o site soube do resultado (ou desistiu de esperar)
  gravado_em timestamp,                      -- a hora (do coletor) em que ele atendeu
  setor_lido integer,                        -- o setor que o coletor achou no cadastro do ERP
  setor_lido_nome text,
  codigo text,                               -- por que foi recusado: mudou, setor, inativo, outro_cpf, sem_funcionario...
  erro text CHECK (length(erro) <= 500),
  CHECK ((destino = 'bi') = (situacao = 'feito')),
  CHECK (destino = 'bi' OR (campo = 'setor' AND id_funcionario IS NOT NULL AND id_setor_antes IS NOT NULL
                            AND id_setor_novo IS NOT NULL))
);
-- Uma troca em andamento no ERP por pessoa:
CREATE UNIQUE INDEX rh_trocas_setor_aberta ON rh_trocas_setor (cpf) WHERE situacao = 'aguardando';
CREATE INDEX rh_trocas_setor_cpf ON rh_trocas_setor (cpf, id DESC);

-- Quem pode gravar o setor no ERP: as pessoas que o administrador marca na página (regras "custo_pessoal").
ALTER TABLE regras DROP CONSTRAINT regras_nome_check;
ALTER TABLE regras ADD CONSTRAINT regras_nome_check
  CHECK (nome IN ('metas', 'projecoes', 'sugestao', 'premiacoes', 'credito', 'manejo', 'crm', 'assistente', 'avalista',
                  'custo_pessoal'));
