#!/usr/bin/env bash
# Start or stop the development bridge link between Titan and the Windows host.
#
# Prerequisites:
#   * Windows bridge running on 127.0.0.1:18765 (see real_bridge.py).
#   * A Windows-authorized private key available locally at WIN_KEY.
#   * Titan reachable with `ssh titan` and its 127.0.0.1:2222 reverse tunnel live.
#
# The forward is a LOCAL forward: Titan listens on 127.0.0.1:18765 and sends
# traffic through the existing tunnel to the Windows bridge. No reverse
# forwarding permission is needed, and no public port is published.
set -euo pipefail

ACTION=${1:-start}
WIN_KEY=${WIN_KEY:-/data/OpenBot/Agents/agent-2a57b0ed-e35d-4330-a6c9-6303624f0391/tmp/mapgis-openbot-to-windows-phase0}
REMOTE_USER=${WINDOWS_USER:-AugustLies}
REMOTE_HOST=${WINDOWS_TUNNEL_HOST:-127.0.0.1}
REMOTE_PORT=${WINDOWS_TUNNEL_PORT:-2222}
LOCAL_PORT=${BRIDGE_PORT:-18765}
PIDFILE=/tmp/mapgis67-mcp-bridge-forward.pid

start() {
  if [[ -f $PIDFILE ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "bridge forward already running (pid $(cat "$PIDFILE"))"
    return 0
  fi
  scp -q -i "$WIN_KEY" "$WIN_KEY" titan:/root/.ssh/_mapgis_bridge_tmp
  ssh titan "chmod 600 /root/.ssh/_mapgis_bridge_tmp
    nohup ssh -i /root/.ssh/_mapgis_bridge_tmp -o StrictHostKeyChecking=no \
      -o ExitOnForwardFailure=yes -N \
      -L 127.0.0.1:${LOCAL_PORT}:127.0.0.1:${LOCAL_PORT} \
      ${REMOTE_USER}@${REMOTE_HOST} -p ${REMOTE_PORT} \
      >/root/.ssh/_mapgis_bridge.log 2>&1 & echo \$! > ${PIDFILE}"
  sleep 2
  ssh titan "ss -lntp | grep '127.0.0.1:${LOCAL_PORT}' || { cat /root/.ssh/_mapgis_bridge.log; exit 1; }"
  echo "bridge forward listening on titan 127.0.0.1:${LOCAL_PORT}"
}

stop() {
  ssh titan "if [[ -f ${PIDFILE} ]]; then kill \$(cat ${PIDFILE}) 2>/dev/null || true; rm -f ${PIDFILE}; fi
    rm -f /root/.ssh/_mapgis_bridge_tmp /root/.ssh/_mapgis_bridge.log"
  echo "bridge forward stopped and temporary key removed"
}

case "$ACTION" in
  start) start ;;
  stop) stop ;;
  *) echo "usage: $0 {start|stop}" >&2; exit 2 ;;
esac
