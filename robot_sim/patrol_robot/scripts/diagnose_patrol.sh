#!/usr/bin/env bash
# 巡检机器人运行诊断：服务状态、端口、接口、进程、负载与日志
set -u
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

echo "== 主机与网络 =="
echo "主机: $(hostname)  IP: $(hostname -I | xargs)  运行: $(uptime -p 2>/dev/null || uptime)"
echo
echo "== 系统服务 =="
for svc in patrol-sim patrol-raas patrol-web patrol-watchdog.timer; do
  printf "  %-24s %s\n" "$svc" "$(systemctl --user is-active "$svc" 2>/dev/null || true)"
done
echo
echo "== 监听端口 =="
ss -ltn 2>/dev/null | grep -E ':(8080|8090|8000)\b' || echo "  未发现 8080/8090/8000 监听"
echo
echo "== 监控接口 =="
curl -fsS -m 4 http://127.0.0.1:8080/api/state 2>/dev/null | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    print("  接口无响应或格式异常")
    sys.exit(0)
m = d.get("mission", {})
stats = m.get("stats") or {}
print("  ROS=%s 相机=%s(%.1f fps) 热像=%s(%.1f fps)" % (
    d.get("ros_ready"), d.get("camera_ok"), d.get("camera_fps", 0.0),
    d.get("thermal_ok"), d.get("thermal_fps", 0.0)))
print("  任务=%s 点位=%s 统计=%s" % (m.get("state"), m.get("points_status"), stats))
' || echo "  8080 /api/state 无响应"
echo
echo "== 关键进程 =="
pgrep -af 'console/app.py|virtual_camera_node|vision_node|mission_node|bt_navigator|controller_server|gz sim' \
  | sed 's/ --ros-args.*//' | cut -c1-110 | head -12
echo
echo "== 系统负载 =="
uptime
free -h | head -2
echo
echo "== 最近任务日志 =="
tail -n 8 "$HOME/patrol_robot/logs/patrol_mission.log" 2>/dev/null || echo "  无任务日志"
