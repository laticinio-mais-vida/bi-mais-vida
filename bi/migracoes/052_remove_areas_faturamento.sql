-- O dia de faturamento das áreas (a migração 051, de 08/12/2026) foi desfeito a pedido em 14/12/2026: o ritmo das Metas
-- da Bahia pelos faturamentos não vai ser feito por agora, e o código e a própria 051 saíram do repositório.
-- Esta migração tira a tabela dos bancos em que a 051 chegou a ser aplicada (o do site e o do PC), junto com o registro
-- dela; nos outros não faz nada. Os dias de atendimento (areas_atendimento) não são tocados.

DO $$
BEGIN
  IF to_regclass('areas_faturamento') IS NOT NULL THEN
    DROP TABLE areas_faturamento;
  END IF;
END $$;
DELETE FROM migracoes WHERE versao = '051_areas_faturamento';
