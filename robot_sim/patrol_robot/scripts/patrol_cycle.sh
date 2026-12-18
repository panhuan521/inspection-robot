#!/bin/bash
# 导航鲁棒性回归：连续 N 轮完整巡检，每轮清库重启，等待 COMPLETED 并记录结果
# 用法：bash scripts/patrol_cycle.sh [轮数，默认 3]
set +u
DIR="$(cd "$(dirname "$0")" && pwd)"
source "$DIR/env.sh"
N=${1:-3}
OUT="$PATROL_HOME/logs/regression_$(date +%Y%m%d_%H%M%S).txt"
echo "== 导航鲁棒性回归 $(date '+%F %T') 共 $N 轮 ==" | tee "$OUT"

for i in $(seq 1 "$N"); do
  echo "---- 第 $i/$N 轮 $(date '+%T') ----" | tee -a "$OUT"
  bash "$DIR/stop_all.sh" > /dev/null 2>&1
  rm -f "$PATROL_HOME/console/data/patrol.db" "$PATROL_HOME/data/snapshots/"*.jpg 2>/dev/null
  nohup bash "$DIR/run_patrol.sh" > "$PATROL_HOME/logs/run_patrol.log" 2>&1 < /dev/null &
  # 最多等待 12.5 分钟
  state=""; ok=0
  for t in $(seq 1 150); do
    sleep 5
    st=$(curl -s --max-time 2 http://127.0.0.1:8080/api/state 2>/dev/null | python3 -c "
import json,sys
try:
    d=json.load(sys.stdin); m=d.get('mission') or {}
    print(m.get('state',''), m.get('stats',{}).get('normal',0), m.get('stats',{}).get('alarm',0), m.get('stats',{}).get('done',0), m.get('alerts',0))
except Exception:
    print('')
" 2>/dev/null)
    state=$(echo "$st" | awk '{print $1}')
    if [ "$state" = "COMPLETED" ]; then ok=1; break; fi
  done
  if [ "$ok" = "1" ]; then
    echo "结果: COMPLETED  stats(normal/alarm/done/alerts)=$(echo "$st" | awk '{print $2"/"$3"/"$4"/"$5}')  用时约 $((t*5))s" | tee -a "$OUT"
  else
    echo "结果: 未在 12.5 分钟内完成（最后状态: ${state:-unknown}）" | tee -a "$OUT"
  fi
  echo "识别结果:" | tee -a "$OUT"
  grep -E "mission_node\]: P[0-9]" "$PATROL_HOME/logs/patrol_mission.log" 2>/dev/null | sed 's/.*mission_node\]: /  /' | tee -a "$OUT"
  echo "导航失败重试次数: $(grep -c '导航失败' "$PATROL_HOME/logs/patrol_mission.log" 2>/dev/null)" | tee -a "$OUT"
  echo "事件条数: $(curl -s --max-time 2 http://127.0.0.1:8080/api/events 2>/dev/null | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["items"]))' 2>/dev/null)" | tee -a "$OUT"
done
echo "== 回归结束 $(date '+%F %T')，报告: $OUT ==" | tee -a "$OUT"
