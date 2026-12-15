#!/usr/bin/env bash
# EZARIA - audit non destructif d'un hote Linux (VM cloud, lot 10).
# Lecture seule : n'installe rien, ne modifie ni firewall ni DNS, ne demarre aucun service.
# A executer UNIQUEMENT sur un hote dont l'acces a ete autorise par le proprietaire.
# Usage : bash scripts/audit.sh [OUT_DIR]
set -u

OUT_DIR="${1:-$(cd "$(dirname "$0")/.." && pwd)/artifacts/audit}"
mkdir -p "$OUT_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$OUT_DIR/env-linux-$STAMP.txt"

section() { printf '\n==== %s\n' "$1"; }
run() { if command -v "$1" >/dev/null 2>&1; then "$@" 2>&1 | head -n 40; else echo "ABSENT: $1"; fi; }

{
  echo "schema: ezaria.audit.linux/v1"
  echo "generated_at_utc: $STAMP"
  echo "note: audit en lecture seule, aucune installation ni modification"
  section "kernel";  uname -srmo
  section "os";      cat /etc/os-release 2>/dev/null | grep -E '^(NAME|VERSION|ID)='
  section "cpu";     nproc; grep -m1 'model name' /proc/cpuinfo 2>/dev/null
  section "memory";  run free -h
  section "disk";    run df -h -x tmpfs -x devtmpfs
  section "docker";  run docker version --format '{{.Server.Version}}'; run docker compose version --short
  section "gpu";     run nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
  section "tools";   for t in git python3 uv node java curl caddy nginx; do printf '%s: ' "$t"; command -v "$t" >/dev/null 2>&1 && echo present || echo ABSENT; done
  section "listening ports"; run ss -ltn
} | sed -e "s/$(hostname)/<HOST>/g" > "$OUT"

echo "Rapport ecrit : $OUT"
