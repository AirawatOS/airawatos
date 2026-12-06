#!/bin/bash
# AirawatOS host baseline (ADR-0166 layer 1) — run once on each Docker host, as root; idempotent; prints what it did.
#   1. the system journal is capped (it held 1.8 GB uncapped on staging): SystemMaxUse=500M, SystemKeepFree=2G,
#      MaxRetentionSec=1month.
#   2. if the host's iptables.service is enabled, Docker starts AFTER it. That service loads a saved rule file over
#      the filter table; loaded after Docker it wipes Docker's chains (DOCKER, DOCKER-USER, DOCKER-ISOLATION-*), which
#      removes network isolation, makes `docker network create --internal` fail, and lets published ports bypass the
#      host's INPUT rules (found on staging 2026-12-06, PQ-250). NEVER `systemctl stop iptables` to fix it — its stop
#      script flushes every rule, Docker's NAT included.
#   3. reports (does not change) container log rotation in /etc/docker/daemon.json.
# Usage: sudo bash deploy/host/baseline.sh [--check]     (--check: report only, change nothing; exit 1 if not baselined)
set -euo pipefail
CHECK=false; [ "${1:-}" = "--check" ] && CHECK=true
[ "$(id -u)" = 0 ] || { echo "run as root (sudo)"; exit 1; }
bad=0

J=/etc/systemd/journald.conf.d/10-airawat-cap.conf
if grep -qs '^SystemMaxUse=500M' "$J"; then echo "ok    journal capped ($J)"
elif $CHECK; then echo "MISS  journal not capped"; bad=1
else
  mkdir -p "$(dirname "$J")"
  printf '%s\n' "# AirawatOS host baseline (ADR-0166): the system journal is capped — oldest entries are dropped." \
    "[Journal]" "SystemMaxUse=500M" "SystemKeepFree=2G" "MaxRetentionSec=1month" > "$J"
  systemctl restart systemd-journald && echo "done  journal capped ($J); now $(journalctl --disk-usage 2>/dev/null | grep -oE '[0-9.]+[KMG]' | head -1)"
fi

D=/etc/systemd/system/docker.service.d/10-after-iptables.conf
if [ "$(systemctl is-active iptables 2>/dev/null || true)" = "active" ]; then
  echo "WARN  iptables.service is running: (re)starting it by hand reloads its saved rules and wipes Docker's chains" \
       "again — if it must be reloaded, restart Docker right after (a maintenance window)"
fi
if [ "$(systemctl is-enabled iptables 2>/dev/null || true)" != "enabled" ]; then
  echo "ok    iptables.service not enabled at boot — no start ordering needed"
elif grep -qs '^After=iptables.service' "$D"; then echo "ok    Docker starts after iptables.service ($D)"
elif $CHECK; then echo "MISS  iptables.service is enabled but Docker may start before it"; bad=1
else
  mkdir -p "$(dirname "$D")"
  printf '%s\n' "# AirawatOS host baseline (ADR-0166): start Docker after the host firewall loads its saved rules," \
    "# so Docker's chains are added on top instead of being wiped." "[Unit]" "After=iptables.service" > "$D"
  systemctl daemon-reload && echo "done  Docker ordered after iptables.service ($D) — takes effect at the next Docker (re)start"
fi
# captured first: `iptables -S | grep -q` under pipefail reports a false failure when grep exits early (SIGPIPE)
RULES=$(iptables -S 2>/dev/null || true)
if printf '%s\n' "$RULES" | grep -q '^-N DOCKER-ISOLATION-STAGE-1'; then echo "ok    Docker's filter chains are present"
else echo "WARN  Docker's filter chains are MISSING — restart Docker in a maintenance window (every container restarts)"; bad=1; fi

if grep -qs '"max-size"' /etc/docker/daemon.json; then echo "ok    container log rotation configured (/etc/docker/daemon.json)"
else echo "WARN  no container log rotation in /etc/docker/daemon.json (set log-opts max-size/max-file)"; bad=1; fi
exit $bad
