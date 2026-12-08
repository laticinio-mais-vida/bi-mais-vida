-- Dia de faturamento de cada área comercial (Gestão › Configurar, ao lado dos dias de atendimento): em que dias da
-- semana a área fatura. É daqui que sai o ritmo das Metas da Bahia (bi/faturamentos.py): em vez dos dias úteis, cada
-- vendedor é comparado com os faturamentos das áreas dele que já aconteceram.
-- Fica numa tabela à parte dos dias de atendimento: uma área pode ter o dia de faturamento com o atendimento ainda
-- pendente, e voltar o atendimento para pendente não apaga o faturamento. Área sem linha aqui = sem dia de faturamento
-- (no ritmo, ela conta pelos dias úteis).

CREATE TABLE areas_faturamento (
  id_area integer PRIMARY KEY,  -- código da área no ERP (AREASCOMERCIAIS)
  nome text NOT NULL DEFAULT '',  -- cópia, para a tela de configuração mostrar áreas sem clientes
  dias smallint[] NOT NULL CHECK (cardinality(dias) > 0 AND dias <@ ARRAY[1, 2, 3, 4, 5, 6]::smallint[]),  -- 1 = segunda ... 6 = sábado
  quinzenal date,  -- NULL = fatura toda semana; uma data em que faturou = fatura a cada 14 dias a partir da semana dela
  atualizada_em timestamptz NOT NULL DEFAULT now(),
  atualizada_por_nome text
);
