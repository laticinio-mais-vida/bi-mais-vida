# Coletor do BI Mais Vida: lê o banco do ERP (Firebird 2.1) e manda o cache ao site; com [gravacao] ligada = sim no config.ini,
# também grava o limite e o prazo de um cliente quando pedem no site, e só isso. Veja docs/publicacao_vps.md.
# O código vai dentro da imagem (a pasta que o montar_pacote.ps1 junta): na máquina ficam só o config.ini, dados/ e logs/.
# Python 3.11: o mesmo do PC, onde o fdb 2.0.4 lê o Firebird 2.1 todo dia.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8
# libfbclient2: a biblioteca cliente do Firebird, que o fdb carrega. Sem ela o fdb instala, o programa sobe e a leitura
# do banco falha só na hora (foi o que faltou no cliente do Força de Vendas).
RUN apt-get update && apt-get install -y --no-install-recommends libfbclient2 tzdata \
    && rm -rf /var/lib/apt/lists/*
# As mesmas versões do painel (requirements.txt). O coletor não usa PostgreSQL, Assistente nem PDF.
RUN pip install --no-cache-dir fdb==2.0.4 duckdb==1.5.5 pandas==3.0.5 numpy==2.4.4
WORKDIR /app
COPY coletor.py ./
COPY bi/__init__.py bi/cache.py bi/carteira.py bi/coletor.py bi/fb.py bi/fb_gravacao.py bi/ordem_gravacao.py bi/publicacao.py ./bi/
# Confere na montagem que o driver e a biblioteca carregam: uma imagem sem eles nem chega a existir.
RUN python -c "import fdb; fdb.load_api(); import duckdb, pandas; from bi import coletor, cache, fb, fb_gravacao, ordem_gravacao, publicacao, carteira"
CMD ["python", "coletor.py"]
