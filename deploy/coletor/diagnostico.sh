#!/bin/sh
# Diagnóstico da máquina onde o coletor do BI Mais Vida vai rodar.
# SÓ LÊ: não instala, não grava e não muda nada na máquina, no banco nem nos outros contêineres.
#
# Uso:   sh diagnostico.sh IP_DO_SERVIDOR_DO_BANCO        (ex.: sh diagnostico.sh 192.168.0.10)
# Depois, copie tudo o que aparecer na tela e mande para quem está instalando o coletor.

BANCO="$1"
SITE="https://bi.maisvida.cloud"

titulo() { printf '\n=== %s ===\n' "$1"; }

titulo "Máquina"
date '+agora: %d/%m/%Y %H:%M:%S (%Z, UTC%z)'
uname -srm
[ -r /etc/os-release ] && . /etc/os-release && echo "sistema: $PRETTY_NAME"
echo "processadores: $(nproc 2>/dev/null || echo '?')"
echo "usuário: $(id -un) (grupos: $(id -Gn))"

titulo "Memória (MB)"
free -m 2>/dev/null || grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo 2>/dev/null \
    || echo "não deu para ler a memória"

titulo "Disco"
df -h / 2>/dev/null
[ -d /var/lib/docker ] && df -h /var/lib/docker 2>/dev/null | tail -n 1

titulo "Docker"
if command -v docker >/dev/null 2>&1; then
    docker version --format 'docker {{.Server.Version}}' 2>&1 | head -n 2
    docker compose version 2>&1 | head -n 1
    echo "--- contêineres no ar ---"
    docker ps --format '{{.Names}}  |  {{.Image}}  |  {{.Status}}' 2>&1
    echo "--- memória de cada um agora ---"
    docker stats --no-stream --format '{{.Name}}  |  {{.MemUsage}}  |  CPU {{.CPUPerc}}' 2>&1
else
    echo "docker não encontrado neste usuário"
fi

titulo "Servidor do banco (porta 3050 do Firebird)"
if [ -z "$BANCO" ]; then
    echo "faltou o IP do servidor do banco: rode de novo como  sh diagnostico.sh 192.168.0.10"
elif command -v nc >/dev/null 2>&1; then
    if nc -z -w 5 "$BANCO" 3050 2>/dev/null; then echo "$BANCO:3050 respondeu"; else echo "$BANCO:3050 NÃO respondeu"; fi
elif command -v bash >/dev/null 2>&1 && command -v timeout >/dev/null 2>&1; then
    if timeout 5 bash -c "exec 3<>/dev/tcp/$BANCO/3050" 2>/dev/null; then
        echo "$BANCO:3050 respondeu"
    else
        echo "$BANCO:3050 NÃO respondeu"
    fi
else
    echo "sem nc nem bash para testar a porta"
fi
echo "(a porta responder não basta: o teste de verdade é  python coletor.py --testar, depois de instalar)"

titulo "Saída para o site ($SITE)"
if command -v curl >/dev/null 2>&1; then
    curl -sS -m 20 -o /dev/null -D - "$SITE/login" 2>&1 | grep -i -E '^(HTTP|date:)' || echo "sem resposta de $SITE"
elif command -v wget >/dev/null 2>&1; then
    wget -q -T 20 -S -O /dev/null "$SITE/login" 2>&1 | grep -i -E 'HTTP/|date:' || echo "sem resposta de $SITE"
elif command -v python3 >/dev/null 2>&1; then
    python3 -c "
import sys, urllib.request
try:
    r = urllib.request.urlopen(sys.argv[1] + '/login', timeout=20)
    print('HTTP', r.status); print('date:', r.headers.get('Date'))
except Exception as e:
    print('sem resposta de', sys.argv[1], '-', e)
" "$SITE"
else
    echo "sem curl, wget nem python3 para testar"
fi
echo "(compare a linha date: do site, em UTC, com o 'agora' lá de cima: o site recusa mais de 15 min de diferença)"

titulo "Fim"
echo "Nada foi alterado."
