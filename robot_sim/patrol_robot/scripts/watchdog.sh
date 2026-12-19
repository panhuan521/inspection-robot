#!/usr/bin/env bash
# 巡检机器人看门狗：每 30 秒检查一次，连续 2 次异常自动重启 patrol-sim
set -u
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
LOG="$HOME/patrol_robot/logs/watchdog.log"
FAIL_FILE="/tmp/patrol_watchdog_fail"
LOCK_FILE="/tmp/patrol_watchdog.lock"
mkdir -p "$(dirname "$LOG")"

exec 9>"$LOCK_FILE"
flock -n 9 || exit 0

log() { echo "$(date '+%F %T') $*" >> "$LOG"; }

for svc in patrol-raas patrol-web; do
  st=$(systemctl --user is-active "$svc" 2>/dev/null || true)
  if [ "$st" != "active" ]; then
    log "[watch] $svc 状态 $st，尝试启动"
    systemctl --user start "$svc" >> "$LOG" 2>&1 || true
  fi
done

st=$(systemctl --user is-active patrol-sim 2>/dev/null || true)
if [ "$st" != "active" ]; then
  log "[watch] patrol-sim 状态 $st，等待 systemd 自动拉起"
  exit 0
fi

enter_us=$(systemctl --user show -p ActiveEnterTimestampMonotonic --value patrol-sim 2>/dev/null || echo 0)
up_s=$(awk '{print int($1)}' /proc/uptime)
if [ "${enter_us:-0}" -gt 0 ]; then
  enter_s=$((enter_us / 1000000))
  if [ $((up_s - enter_s)) -lt 120 ]; then
    exit 0
  fi
fi

healthy=1
if ! curl -fsS -m 5 http://127.0.0.1:8080/api/state 2>/dev/null | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(1)
sys.exit(0 if (d.get("ros_ready") and d.get("camera_ok") and d.get("thermal_ok")) else 1)
'; then
  healthy=0
fi
for pat in "console/app.py" "virtual_camera_node" "vision_node" "mission_node" "bt_navigator" "controller_server"; do
  if ! pgrep -f "$pat" > /dev/null 2>&1; then
    healthy=0
    log "[watch] 进程缺失: $pat"
  fi
done

if [ "$healthy" = "1" ]; then
  rm -f "$FAIL_FILE"
  exit 0
fi

fails=$(cat "$FAIL_FILE" 2>/dev/null || echo 0)
fails=$((fails + 1))
echo "$fails" > "$FAIL_FILE"
log "[watch] 健康检查失败 ($fails/2)"
if [ "$fails" -ge 2 ]; then
  rm -f "$FAIL_FILE"
  log "[watch] 连续两次异常，重启 patrol-sim"
  systemctl --user restart patrol-sim >> "$LOG" 2>&1 || true
fi
