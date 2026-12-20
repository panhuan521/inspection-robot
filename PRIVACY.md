# 隐私隔离与安全上传规范

## 1. 基本原则

- 公开仓库只保存：项目代码、仿真场景、匿名演示数据、说明文档和脱敏后的截图。
- 以下内容只保存在本机，不进入 Git：真实服务器地址、主机名、SSH 用户名和密码、虚拟机与本地目录、个人邮箱、QQ、手机号、微信 AppID/AppSecret、体验二维码与令牌、云服务密钥、`.env`、数据库、日志和运行快照。
- 本地私有文件统一由 `.gitignore` 忽略，并由上传前检查脚本再次拦截。

## 2. 本地私有文件

以下文件可以保留在本机工作目录，但不会被 Git 跟踪：

- `本地私有配置.bat`
- `local_private/server_profiles.json`
- `.privacy-denylist`
- `deploy/run_seed_debug2.py`
- `deploy/upload_admin.py`
- `二维码.png`
- `miniprogram/project.config.local.json`
- `miniprogram/project.private.config.json`
- `backend/.env`
- 本地数据库、日志、快照、密钥、证书及其他 `*.local.*` 文件

## 3. 代码配置隔离

- 服务器地址、SSH 端口、用户名、密码和远程目录在本地配置页面 `服务器连接配置.bat` 中填写，只写入被忽略的 `local_private/server_profiles.json`。
- `本地私有配置.bat` 由配置页面生成，供原有刷新批处理读取地址、端口和虚拟机路径，不写入密码。
- 密码登录通过本机纯英文目录 `%LOCALAPPDATA%\InspectionRobot\ssh_askpass.exe` 中的辅助程序传递给系统 OpenSSH，不经过命令行参数，也不在仓库目录内，更不会上传。
- 后端、网关通过环境变量或 `.env` 读取密钥，仓库只保留 `.env.example`。
- 监控大屏与 RaaS 页面使用同源接口，不写死任何服务器地址。
- 小程序 `project.config.json` 使用 `touristappid`；本地调试时可将 `project.config.local.json` 临时复制回 `project.config.json`，但不要提交这一步修改。

## 4. 自动防线

- `.githooks/pre-commit`：检查暂存文件里的地址、路径、邮箱、口令、AppID 和本地隐私词。
- `.githooks/commit-msg`：检查提交说明。
- `.githooks/pre-push`：检查待推送提交、标签和所有新增对象，防止历史内容泄漏。
- 首次克隆后执行一次：`git config core.hooksPath .githooks`
- 手动全量自检：`python scripts/privacy_guard.py --all`，或双击 `隐私自检.bat`。
- 需要阻止新的本机专属关键词时，把关键词逐行写入 `.privacy-denylist`；该文件已被忽略，不会上传。

## 5. Git 身份

- 本仓库使用 GitHub noreply 邮箱作为提交与标签身份，避免暴露个人邮箱。
- 可通过 `git config user.email` 检查当前仓库的提交邮箱。
- 不要使用 `git add -f` 强制添加被忽略的私有文件。

## 6. 泄漏处置

1. 先轮换已暴露的密码、密钥和体验令牌。
2. 再清理所有分支、标签和历史；如需清除 GitHub 旧提交缓存，应删除并重建仓库。
3. 通知其他克隆或协作者重新拉取干净历史，避免旧提交继续扩散。
