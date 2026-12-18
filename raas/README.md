# 巡检机器人 · RaaS 交易平台（巡检即服务）

面向第十七届三创赛选题 2.3「面向中小企业的巡检机器人（RaaS 化）」的商业层原型。
不卖机器人，卖按次计费的巡检能力：租户在线下单 → 模拟支付 → 派单触发真实仿真巡检 →
报告自动回传 → 按次结算账单。

## 商业闭环

租户注册 → 选套餐下单(pending_pay) → 支付(paid) → 派单(dispatched)
→ 驱动仿真巡检(running, 绑定 mission_id) → 报告交付(delivered) → 月度账单(settled)

派单后网关调用仿真监控 console（:8080）的 /api/mission/start 触发一次真实自主巡检
（建图定位 + Nav2 导航 + 四类识别 + 告警工单 + 低电量回充），轮询 /api/missions
等待新 mission 完成，再按 mission_id 取回记录与告警，生成租户报告并计费。

## 部署

| 组件 | 位置 | 端口 |
|---|---|---|
| RaaS 网关 | 服务器 ~/patrol_robot/raas/gateway/app.py（systemd 用户服务 patrol-raas） | 8090 |
| 仿真监控 console | ~/patrol_robot/console/app.py（systemd 用户服务 patrol-sim 内含） | 8080 |

两个服务均已 loginctl enable-linger + systemctl --user enable，ssh 断开不退出、开机自启。

## 接口

- GET /api/plans 、GET|POST /api/tenants：套餐与租户
- POST /api/orders：下单（按 次数 × 单价 计费）
- POST /api/orders/{id}/pay：模拟支付
- POST /api/orders/{id}/dispatch：派单（异步触发仿真巡检）
- GET /api/orders/{id}/report：租户巡检报告（交付物）
- GET /api/bills、GET /api/stats：账单与平台经营数据（租户数/订单/GMV/交付/巡检次数）

## 种子数据

- 套餐：配电房月度套餐 ￥800/次×4、管廊周度套餐 ￥1200/次×8、按次单买 ￥1500/次
- 租户：星辉精密制造（配电房）、绿洲物流园区（管廊）
