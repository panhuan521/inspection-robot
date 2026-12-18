#!/bin/bash
# 一键健康检查：进程 / ROS 节点 / 平台接口 / 地图 / 相机 / 任务状态
# 用法：bash scripts/health_check.sh
DIR="$(cd "$(dirname "$0")" && pwd)"
source "$DIR/env.sh"
URL="http://127.0.0.1:8080"
pass=0; fail=0
ok()   { echo "  [ OK ] $1"; pass=$((pass+1)); }
bad()  { echo "  [FAIL] $1"; fail=$((fail+1)); }

echo "== 1. 关键进程 =="
for pat in "gz sim" "virtual_camera_node" "vision_node" "mission_node" "console/app.py" "controller_server|bt_navigator" "amcl|map_server"; do
  if pgrep -f "$pat" > /dev/null 2>&1; then ok "进程存在: $pat"; else bad "进程缺失: $pat"; fi
done

echo "== 2. 平台接口 =="
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 "$URL/")
[ "$code" = "200" ] && ok "大屏首页 HTTP 200" || bad "大屏首页 HTTP $code"
st=$(curl -s --max-time 3 "$URL/api/state")
echo "$st" | python3 -c "
import json,sys
d=json.load(sys.stdin)
print('  [ OK ] ros_ready=%s camera_ok=%s thermal_ok=%s camera_fps=%s' % (d.get('ros_ready'), d.get('camera_ok'), d.get('thermal_ok'), d.get('camera_fps'))) if d.get('ros_ready') else print('  [FAIL] ros_ready=False')
" 2>/dev/null || bad "无法解析 /api/state"
echo "$st" | python3 -c "
import json,sys
d=json.load(sys.stdin)
m=d.get('mission') or {}
print('  [ OK ] mission state=%s battery=%s index=%s/%s' % (m.get('state'), m.get('battery'), m.get('index'), m.get('total')))
" 2>/dev/null
meta=$(curl -s --max-time 3 "$URL/api/map/meta")
echo "$meta" | python3 -c "
import json,sys
d=json.load(sys.stdin)
print('  [ OK ] 地图 %dx%d @%.3fm' % (d['width'], d['height'], d['resolution'])) if d.get('ready') else print('  [FAIL] 地图未加载')
" 2>/dev/null || bad "地图接口异常"

echo "== 3. 话题（若 ros2 可用）=="
for t in /odom /scan /camera/image_compressed /mission/status; do
  if timeout 3 ros2 topic list 2>/dev/null | grep -qx "$t"; then ok "话题存在: $t"; else bad "话题缺失: $t"; fi
done

echo "== 4. 最新日志错误 =="
err=$(grep -ciE "Traceback|Error|Exception" "$PATROL_HOME/logs/patrol_mission.log" 2>/dev/null || true)
[ "${err:-0}" = "0" ] && ok "mission 日志无异常" || echo "  [WARN] mission 日志中有 $err 处 Error/Traceback（请查看 logs/patrol_mission.log）"

echo "== 结果: 通过 $pass 项，失败 $fail 项 =="
[ "$fail" = "0" ]
