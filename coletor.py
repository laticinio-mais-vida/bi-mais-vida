"""Coletor do BI Mais Vida: lê o banco do ERP de produção (só leitura) e manda o cache ao site, sem o painel.

Uso (na máquina da rede do servidor do ERP; em Docker, veja deploy/coletor e docs/publicacao_vps.md):
    python coletor.py               # fica no ar e lê o ERP nos horários de [coletor] no config.ini
    python coletor.py --testar      # confere o banco (um SELECT em cada tabela), as permissões, o histórico e o site
    python coletor.py --agora       # lê o ERP e envia agora, fora da agenda
    python coletor.py --medir       # uma extração medida, sem enviar (com --enviar, manda no fim)
    python coletor.py --permissoes  # o SQL das permissões de leitura no Firebird, para rodar com o SYSDBA

O config.ini é o do coletor (modelo em deploy/coletor/config.modelo.ini), com [publicacao] modo = coletor. O que ele faz
e como está em bi/coletor.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

from bi.coletor import main

if __name__ == "__main__":
    sys.exit(main(Path(__file__).resolve().parent))
