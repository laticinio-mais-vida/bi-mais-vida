-- Custo pessoal (página Custo Pessoal do RH, bi/custo_pessoal.py): os extratos mensais da folha que o RH envia em PDF
-- e o cadastro que diz o setor de cada pessoa, que o extrato não traz.
--
-- rh_extratos: um extrato por competência e empregador (CNPJ ou CPF, só os dígitos) e estabelecimento (a linha
-- "Filiais: 1" ou "Serviços: 2" do cabeçalho, que separa a matriz da filial com o mesmo CNPJ). Enviar de novo o extrato
-- do mesmo mês e empregador troca o anterior. Em dados fica o que foi lido do PDF: as pessoas com os eventos e o resumo
-- do INSS da empresa.
CREATE TABLE rh_extratos (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  competencia date NOT NULL CHECK (extract(day FROM competencia) = 1),  -- o primeiro dia do mês
  documento text NOT NULL CHECK (documento ~ '^[0-9]{11}([0-9]{3})?$'),
  estabelecimento text NOT NULL DEFAULT '',
  empresa text NOT NULL,
  arquivo_sha256 text NOT NULL,
  dados jsonb NOT NULL,
  enviado_em timestamptz NOT NULL DEFAULT now(),
  enviado_por bigint REFERENCES usuarios ON DELETE SET NULL,
  enviado_por_nome text,                     -- cópia: continua dizendo quem enviou depois que o usuário é excluído
  UNIQUE (competencia, documento, estabelecimento)
);

-- rh_cadastro: o setor de cada pessoa, pelo CPF (só os dígitos). setor: o da tela "por setor" (o do relatório de
-- funcionários do Magis ou o escolhido na página); grupo: o da tela "como a planilha" (a aba da planilha de custo
-- pessoal em que a pessoa entrava). Vazio = ainda não definido: a pessoa aparece em "Sem setor" até alguém escolher.
CREATE TABLE rh_cadastro (
  cpf text PRIMARY KEY CHECK (cpf ~ '^[0-9]{11}$'),
  nome text NOT NULL,
  setor text CHECK (length(setor) BETWEEN 1 AND 120),
  grupo text CHECK (length(grupo) BETWEEN 1 AND 120),
  atualizado_em timestamptz NOT NULL DEFAULT now(),
  atualizado_por_nome text
);

-- rh_empregadores: as empresas (empregador e estabelecimento) que já mandaram extrato, com o primeiro mês. Não sai
-- quando o extrato é excluído: é por ela que a página avisa "Extrato de <empresa> faltando" num mês sem o dela.
CREATE TABLE rh_empregadores (
  documento text NOT NULL,
  estabelecimento text NOT NULL DEFAULT '',
  empresa text NOT NULL,
  primeira_competencia date NOT NULL,
  PRIMARY KEY (documento, estabelecimento)
);
