# 巡检机器人 - 微信云托管部署指南

通过本指南，将「巡检机器人」后端（FastAPI + MySQL + 管理后台）部署到**微信云托管**，实现在云端运行、多设备自由访问，不再依赖本机进程。

> 需要你本人在微信云托管控制台操作的部分会明确标注「**手动操作**」。代码与配置本仓库已全部准备完毕。

---

## 0. 部署内容概览

| 组件 | 云端形态 | 说明 |
| --- | --- | --- |
| 后端 FastAPI | 云托管服务（Docker 镜像） | 含全部 API、`/admin` 管理后台、`/static` 图片 |
| 数据库 MySQL | 云 MySQL | 云托管集群内 MySQL，初始化导入 `init.sql` |
| 图片/文档存储 | 云托管持久卷 | 挂载到容器 `/app/backend/uploads` |

---

## 1. 前置准备

- 微信开发者工具（已绑定小程序，需有**企业/组织主体**，个人主体部分云托管功能受限）
- 实名认证的小程序账号
- 云开发 / 云托管能力（在微信开发者工具顶部「云开发」入口开通）

---

## 2. 一键开通云托管

**手动操作**（微信开发者工具内）：
1. 顶部菜单「云开发」→ 首次点击开通，选**按量付费**（有免费额度）
2. 云开发控制台 → 左侧「**云托管**」→ 首次进入按引导开通（选择地域，建议就近）

---

## 3. 创建云数据库 MySQL

**手动操作**：
1. 云托管控制台 → 「环境管理 / 数据库」→ 创建或绑定一个 **MySQL** 实例（云托管标准/基础型、MySQL 8.0）
2. 记下数据库的 **内网连接地址、端口、用户名、密码、库名**
   （云托管服务与外置 MySQL/托管 MySQL 在同一专有网络时可通过内网 IP 直连）

**初始化表结构**（关键步骤）：
2. 将本仓库 `backend/sql/init.sql` 的内容导入到该 MySQL
   - 方式A：云数据库控制台的「SQL 导入」功能直接粘贴执行
   - 方式B：用本机 MySQL 客户端连接云数据库后执行 `source init.sql`
3. 该脚本会创建库 `hazard_inspection` + 全部表 + 种子数据（默认账号 admin/123456 等）

---

## 4. 部署后端服务（Docker 镜像）

Dockerfile 已就绪（`deploy/Dockerfile`）。腾讯云微信云托管通过**源码构建 / 镜像**两种方式上传：

**方式A：源码构建（推荐，最简单）**
1. 云托管控制台 →「新建服务」→ 服务名称 `patrol-backend`
2. 部署来源选择「**本地代码 / Git 仓库**」
3. **构建配置关键项**（务必按下表填）：
   - 运行语言：Dockerfile
   - Dockerfile 路径：`deploy/Dockerfile`
   - **不填构建命令**（Dockerfile 已含 `pip install`）
   - **构建上下文/构建根目录 = 项目根目录**（含 `backend/` 和 `admin/`，二者必须同级）
4. 点击「开始部署」，等待构建完成并启动

**方式B：推镜像**
1. 本地构建并推送：`docker build -f deploy/Dockerfile -t 镜像仓库地址/patrol-backend .`
2. 云托管「新建服务」→ 部署来源「已有镜像」→ 填入镜像地址

---

## 5. 注入环境变量（必须）

**手动操作**（服务「配置 / 高级设置 → 环境变量」），添加：

| 变量名 | 值 | 必填 |
| --- | --- | --- |
| `DATABASE_URL` | `mysql+pymysql://用户名:密码@内网IP:端口/hazard_inspection?charset=utf8mb4` | ✅ |
| `SECRET_KEY` | 一段足够长的随机字符串（用于 JWT 签名） | ✅ |
| `AI_PROVIDER` | `mock`（演示）或 `http`（接真实 AI） | 否 |
| `AI_HTTP_URL` | 外部 AI 识别接口地址 | 否 |
| `AI_HTTP_TOKEN` | 外部 AI 识别鉴权 Token | 否 |
| `WECHAT_APPID` | 小程序 AppID（小程序「微信一键登录」必需） | 用则必填 |
| `WECHAT_SECRET` | 小程序 AppSecret | 用则必填 |
| `WECHAT_MOCK_LOGIN` | 保持 `false`。设为 `true` 会跳过微信校验、用 code 派生模拟 openid，仅限本地联调 | 否 |
| `INIT_DB_ON_STARTUP` | 默认 `true`：启动时自动建表，空库补齐角色/部门/账号/字典。已导入 `init.sql` 的库不受影响 | 否 |

> `DATABASE_URL` 中的用户名密码如有特殊字符需 URL 编码。
> `SECRET_KEY` 至少 32 字节，否则 PyJWT 会告警且签名强度不足；不要沿用代码里的默认值。

---

## 6. 绑定持久卷（存储图片/文档）

**手动操作**：
1. 云托管服务 →「存储」→ 添加持久化存储（绑定额度/文件夹）
2. **挂载路径填写**：`/app/backend/uploads`
3. 保存后，后端 `uploads/` 目录即持久化到云端磁盘，重启不丢失

---

## 7. 配置小程序合法域名

1. 云托管部署完成后，服务会生成一个**对外 HTTPS 域名**（如 `https://xxx.tcloudbaseapp.com`）
2. 小程序后台 →「开发管理 → 开发设置 → 服务器域名」→ 添加：
   - **request 合法域名**：`https://你的域名`
   - **uploadFile 合法域名**：`https://你的域名`
3. 修改小程序 [app.js 的 globalData.baseUrl](/miniprogram/app.js) 为：`https://你的域名`

> 开发/体验阶段也可临时在开发者工具中勾选「不校验合法域名」跳过，但正式发布必须配置。

---

## 8. 访问地址

- 小程序端：发布或体验版后正常使用
- **PC 管理后台**：`https://你的域名/admin`（登录用 admin/123456 等种子账号）

---

## 9. 本地验证（可选，先跑通再上云）

在项目根目录执行：

```bash
docker compose -f deploy/docker-compose.yml up --build
```

- 访问 `http://localhost:8000/` → 健康检查 code:0
- 访问 `http://localhost:8000/admin` → 管理后台
- 访问 `http://localhost:8000/docs` → API 文档
- 测试登录 + 上传一张图片，确认写入持久卷

> 注：本地编排已把 MySQL 映射到宿主机 `3307` 端口，避免与本机 3306 冲突。

---

## 常见问题

- **云服务启动后连不上 MySQL**：确认 `DATABASE_URL` 用的内网 IP/端口、用户名密码、库名 `hazard_inspection` 是否正确，且数据库已导入 `init.sql`。
- **图片上传成功但访问 404**：检查持久卷是否挂载到 `/app/backend/uploads`，且启动前目录已存在（main.py 会自动 `mkdir`）。
- **`/admin` 打不开**：镜像构建时务必把 `admin/` 与 `backend/` 放在同级（构建根目录=项目根）。
