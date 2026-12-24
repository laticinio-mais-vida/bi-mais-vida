-- O setor de cada pessoa (bi/acesso.py SETORES): decide o que a Gestão mostra a ela. No Comercial, a equipe de
-- vendedores, as campanhas e o desempenho; no RH, a agenda e os prazos das entregas da folha. Todos os que já existem
-- são do Comercial, o único setor até aqui. O administrador vê todos os setores (a coluna fica, mas não vale para ele).
ALTER TABLE usuarios ADD COLUMN setor text NOT NULL DEFAULT 'comercial';
ALTER TABLE usuarios ADD CONSTRAINT usuarios_setor_check CHECK (setor IN ('comercial', 'rh'));
