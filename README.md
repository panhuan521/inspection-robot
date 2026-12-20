# 巡检机器人 - 安全生产隐患排查管理系统

微信小程序用户端 + PC 管理后台 + Python FastAPI 后端 + MySQL 8.0，全功能真实可运行。

## 服务器连接配置

公开仓库不包含真实服务器地址和密码。双击 `服务器连接配置.bat` 可打开本机配置页面，填写自己的 SSH 地址、端口、用户名、密码与远程目录，保存后可直接打开监控大屏、全屏查看 SLAM/可见光/热成像、开始巡检、运行诊断或修复服务。详细用法见 [服务器连接说明.md](服务器连接说明.md)。

## 一、系统架构

```
隐患巡检/
├── backend/                 # Python FastAPI 后端
│   ├── app/
│   │   ├── main.py          # 应用入口（含 /admin 管理后台挂载）
│   │   ├── config.py        # 配置（读取 .env）
│   │   ├── database.py      # SQLAlchemy 数据库连接
│   │   ├── core/            # JWT鉴权 / 微信登录 / AI识别 / 种子数据 / 依赖
│   │   ├── models/          # ORM 模型（用户/隐患/风险点/巡检/AI/系统）
│   │   ├── schemas/         # Pydantic 校验模型
│   │   ├── api/             # 业务接口
│   │   └── utils/           # 统一响应
│   ├── sql/init.sql         # MySQL 建表 SQL + 完整演示数据
│   ├── integration_test.py  # 50 项集成测试（SQLite）
│   └── requirements.txt
├── miniprogram/             # 微信小程序端（原生框架）
├── admin/                   # PC 管理后台（纯静态 HTML/JS）
│   ├── login.html           # 登录页
│   ├── index.html           # 主框架（侧边栏导航 + iframe）
│   └── pages/               # 看板/隐患/风险点/巡检/AI/用户/系统
└── README.md
```

## 二、快速启动

### 1. 后端

```bash
cd backend
pip install -r requirements.txt

# 复制 .env.example 为 .env 后按需修改；数据库二选一：
#   MySQL（默认值，生产用）：DATABASE_URL=mysql+pymysql://root:123456@127.0.0.1:3306/hazard_inspection?charset=utf8mb4
#                            建议先执行 backend/sql/init.sql，含完整演示数据
#   SQLite（零配置试用）  ：DATABASE_URL=sqlite:///./dev.db

# 两种方式启动时都会自动建表；库为空时还会补齐基础数据
# （角色/部门/演示账号/数据字典），已有数据的表不会被覆盖。
# 若要完全自己掌控建表与初始化，设 INIT_DB_ON_STARTUP=false。

python run.py            # 或 uvicorn app.main:app --reload --port 8000
```

启动后：
- API 文档（Swagger）：http://localhost:8000/docs
- PC 管理后台：http://localhost:8000/admin
- 静态文件：http://localhost:8000/static/...

### 2. 演示账号

| 账号 | 密码 | 角色 | 权限 |
| --- | --- | --- | --- |
| admin | 123456 | admin 系统管理员 | 全部权限 |
| wangwu | 123456 | manager 安全管理员 | 隐患审核/分配/验收、风险点、巡检、AI、用户 |
| zhangsan | 123456 | worker 员工 | 隐患上报、巡检打卡 |

### 3. 微信小程序

用微信开发者工具导入 `miniprogram/` 目录，后端地址在 `miniprogram/app.js` 的 `globalData.baseUrl` 中修改（默认 `http://127.0.0.1:8000`）。本地调试需在开发者工具勾选「不校验合法域名」，真机/发布要求 HTTPS + 已备案域名。

「微信一键登录」需在后端 `.env` 配置小程序密钥：

```bash
WECHAT_APPID=wx开头的AppID
WECHAT_SECRET=对应的AppSecret
```

openid 一律由服务端向微信换取，接口不接受前端传 openid。未配置密钥时该接口直接拒绝；本地无密钥想联调可临时设 `WECHAT_MOCK_LOGIN=true`（由 code 派生模拟 openid），**生产环境必须为 false**。首次微信登录自动注册为员工账号，该账号不能用于账号密码登录。

## 三、功能清单

### 小程序端（3 个 Tab：首页 / 随手拍 / 我的）
- 首页：风险点/危险源/待办隐患/随手拍四项统计、快捷功能区（随手拍、隐患排查、巡检扫码、风险管控）、更多服务（风险巡检、AI隐患识别、标化建设）
- 随手拍：拍照上报（支持 AI 识别预填）、本人历史上报记录
- 我的：个人信息、我的上报/巡检/待办、设置（修改密码）、意见反馈、退出登录

### PC 管理后台
- 数据看板：全局统计卡片、近 7 日趋势、风险点/隐患类型/状态分布
- 隐患管理：列表筛选、详情、审核、分配整改、验收销号、删除、Excel 导出
- 风险点管理：增删改查、二维码查看/下载、危险源配置
- 巡检管理：巡检任务制定、巡检记录按日期查询
- AI 识别管理：识别统计、记录查询、忽略/删除
- 用户与权限：用户 CRUD、启用/禁用、部门管理、角色展示
- 系统管理：数据字典、标化文档上传/下载、意见反馈、操作日志

## 四、核心业务规则

- 隐患状态流转：`待审核 → 待整改 → 整改中 → 待验收 → 已完成`（或 `已驳回`）
  - 上报（员工）→ 审核（admin/manager）→ 分配整改（admin/manager）→ 开始整改（负责人）→ 提交整改（负责人）→ 验收销号（admin/manager）
- 风险点等级：红 / 橙 / 黄 / 蓝；隐患风险等级：重大 / 较大 / 一般 / 低
- 巡检结果：正常 / 异常 / 存在隐患
- 注册：账号由管理员统一创建，无开放自助注册（小程序微信登录除外）
- AI 识别：上传图片 → 输出隐患类型/风险等级/描述/整改建议，记录可一键转为隐患上报

## 五、接口规范

- 统一响应：`{code: 0, message, data}`；错误 `code: 1`
- 分页：`data = {total, page, page_size, items}`
- 鉴权：`Authorization: Bearer <token>`，JWT
- 主要接口（前缀 `/api`）：auth、users、departments、roles、hazards、risk-points、danger-sources、inspections、ai、dashboard、files、system
