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
# Usage: sudo bash deploy/host/baseline.sh [--check]     (--check: report only, change nothing)
# Exit: 0 all ok · 1 a check failed or a change could not be applied · 2 only warnings (things this script never changes)
set -euo pipefail
CHECK=false; [ "${1:-}" = "--check" ] && CHECK=true
[ "$(id -u)" = 0 ] || { echo "run as root (sudo)"; exit 1; }
fail=0; warn=0
have_systemd=false; command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ] && have_systemd=true

# 1. journal cap
J=/etc/systemd/journald.conf.d/10-airawat-cap.conf
if ! $have_systemd; then echo "skip  no systemd: the journal cap does not apply"
elif grep -qs '^SystemMaxUse=500M' "$J"; then echo "ok    journal capped ($J)"
elif $CHECK; then echo "MISS  journal not capped"; fail=1
else
  mkdir -p "$(dirname "$J")"
  printf '%s\n' "# AirawatOS host baseline (ADR-0166): the system journal is capped — oldest entries are dropped." \
    "[Journal]" "SystemMaxUse=500M" "SystemKeepFree=2G" "MaxRetentionSec=1month" > "$J"
  if systemctl restart systemd-journald; then
    echo "done  journal capped ($J); now $(journalctl --disk-usage 2>/dev/null | grep -oE '[0-9.]+[KMG]' | head -1 || true)"
  else echo "FAIL  wrote $J but could not restart systemd-journald"; fail=1; fi
fi

# 2. Docker starts after the host firewall service that loads saved rules (RHEL/Amazon: iptables, Debian/Ubuntu:
#    netfilter-persistent). Loaded after Docker, such a service wipes Docker's chains.
if $have_systemd; then
  for fw in iptables netfilter-persistent; do
    if [ "$(systemctl is-active "$fw" 2>/dev/null || true)" = "active" ]; then
      echo "note  $fw.service is active: (re)starting it by hand reloads its saved rules and wipes Docker's chains —" \
           "if it must be reloaded, restart Docker right after (a maintenance window)"
    fi
    D=/etc/systemd/system/docker.service.d/10-after-$fw.conf
    if [ "$(systemctl is-enabled "$fw" 2>/dev/null || true)" != "enabled" ]; then
      echo "ok    $fw.service not enabled at boot — no start ordering needed"
    elif grep -qs "^After=$fw.service" "$D"; then echo "ok    Docker starts after $fw.service ($D)"
    elif $CHECK; then echo "MISS  $fw.service is enabled but Docker may start before it"; fail=1
    else
      mkdir -p "$(dirname "$D")"
      printf '%s\n' "# AirawatOS host baseline (ADR-0166): start Docker after the host firewall loads its saved rules," \
        "# so Docker's chains are added on top instead of being wiped." "[Unit]" "After=$fw.service" > "$D"
      if systemctl daemon-reload; then
        echo "done  Docker ordered after $fw.service ($D) — takes effect at the next Docker (re)start"
      else echo "FAIL  wrote $D but systemctl daemon-reload failed"; fail=1; fi
    fi
  done
else
  echo "skip  no systemd: firewall/Docker start ordering does not apply"
fi

# 3. Docker's filter chains, read from whichever iptables backend holds them (legacy or nftables). No pipe: a
#    here-string, so grep exiting early cannot turn a pipe error into a false "missing".
RULES="$( { iptables -S 2>/dev/null; iptables-legacy -S 2>/dev/null; iptables-nft -S 2>/dev/null; nft list ruleset 2>/dev/null; } || true)"
if grep -qs '"iptables"[[:space:]]*:[[:space:]]*false' /etc/docker/daemon.json; then
  echo "skip  Docker's firewall management is off (\"iptables\": false in daemon.json) — no chains to check"
elif grep -qE -- '-N DOCKER-ISOLATION-STAGE-1|chain DOCKER(-ISOLATION|-USER|-FORWARD)?' <<<"$RULES"; then echo "ok    Docker's firewall chains are present"
else echo "WARN  Docker's firewall chains are MISSING — restart Docker in a maintenance window (every container restarts)"; warn=1; fi

# 4. container log rotation (reported only; never changed here)
if grep -qs '"max-size"' /etc/docker/daemon.json; then echo "ok    container log rotation configured (/etc/docker/daemon.json)"
else echo "WARN  no container log rotation in /etc/docker/daemon.json (set log-opts max-size/max-file)"; warn=1; fi

[ "$fail" = 1 ] && exit 1
[ "$warn" = 1 ] && exit 2
exit 0
