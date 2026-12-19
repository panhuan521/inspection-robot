#!/usr/bin/env bash
# 巡检机器人服务体检与一键修复（支持参数 --force 强制重启仿真栈）
set -u
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
FORCE="${1:-}"

api_ok() {
  curl -fsS -m 4 http://127.0.0.1:8080/api/state 2>/dev/null | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(1)
sys.exit(0 if (d.get("ros_ready") and d.get("camera_ok") and d.get("thermal_ok")) else 1)
'
}

echo "== 巡检机器人 服务体检与修复 =="

for svc in patrol-raas patrol-web; do
  st=$(systemctl --user is-active "$svc" 2>/dev/null || true)
  if [ "$st" != "active" ]; then
    echo "[修复] $svc 状态异常(${st:-unknown})，正在重启…"
    systemctl --user restart "$svc" || echo "[警告] $svc 重启命令返回失败"
  else
    echo "[正常] $svc 运行中"
  fi
done

need_sim=0
if [ "$FORCE" = "--force" ]; then
  echo "[修复] 强制重启 patrol-sim 仿真栈（约需 50 秒）…"
  need_sim=1
else
  sim_st=$(systemctl --user is-active patrol-sim 2>/dev/null || true)
  if [ "$sim_st" != "active" ]; then
    echo "[修复] patrol-sim 状态异常(${sim_st:-unknown})，正在启动…"
    need_sim=1
  elif api_ok; then
    echo "[正常] patrol-sim 运行中，监控接口与双路画面正常"
  else
    echo "[修复] patrol-sim 在运行但监控接口/画面无响应，正在重启…"
    need_sim=1
  fi
fi

if [ "$need_sim" = "1" ]; then
  systemctl --user restart patrol-sim
  echo "[等待] 正在引导仿真与导航栈（约 50~70 秒）…"
  ok=0
  for i in $(seq 1 40); do
    sleep 3
    if api_ok; then
      echo "[完成] 监控接口与双路画面已恢复（等待约 $((i * 3)) 秒）"
      ok=1
      break
    fi
    if [ $((i % 5)) -eq 0 ]; then
      echo "  …已等待 $((i * 3)) 秒"
    fi
  done
  if [ "$ok" != "1" ]; then
    echo "[警告] 等待超时，请运行「备用刷新-运行诊断.bat」或查看日志："
    echo "       journalctl --user -u patrol-sim -n 40 --no-pager"
    exit 1
  fi
fi

curl -fsS -m 4 http://127.0.0.1:8080/api/state 2>/dev/null | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    print("[状态] 无法读取 /api/state")
    sys.exit(0)
m = d.get("mission", {})
stats = m.get("stats") or {}
print("[状态] ROS=%s 相机=%s(%.1f fps) 热像=%s(%.1f fps) 任务=%s 进度=%s/%s" % (
    "在线" if d.get("ros_ready") else "离线",
    "正常" if d.get("camera_ok") else "无信号", d.get("camera_fps", 0.0),
    "正常" if d.get("thermal_ok") else "无信号", d.get("thermal_fps", 0.0),
    m.get("state", "--"), stats.get("done", 0), m.get("total", 5)))
' || true
echo "== 修复流程结束 =="
