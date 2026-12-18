# -*- coding: utf-8 -*-
"""开发自检脚本：验证密码哈希与后端模块导入"""
import os
import sys

os.environ["DATABASE_URL"] = "mysql+pymysql://root:123456@127.0.0.1:3306/hazard_inspection?charset=utf8mb4"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bcrypt

# 1. 校验 init.sql 中种子用户哈希
HASH = "$2b$12$rhqCmqVD0oJON.kzJHK4T.8z7YjI4VJFUR.xBc7ob1O5FH9ZSKaZ6"
assert bcrypt.checkpw(b"123456", HASH.encode()), "种子密码哈希校验失败"
print("[OK] 种子用户密码哈希(123456)校验通过")

# 2. 导入全部后端模块（验证语法与依赖）
from app.main import app  # noqa: E402

print("[OK] FastAPI 应用导入成功，路由数量:", len(app.routes))

# 3. 验证 JWT 签发/解析
from app.core import security  # noqa: E402

token = security.create_access_token(1, "admin", "admin")
payload = security.decode_token(token)
assert payload["sub"] == "1"
print("[OK] JWT 签发/解析通过, sub =", payload["sub"])

# 4. 验证 AI 识别服务
from app.core.ai_service import ai_service  # noqa: E402

from PIL import Image

from app.config import settings

# 生成一张测试图片
test_img = settings.UPLOAD_DIR / "ai" / "test.png"
test_img.parent.mkdir(parents=True, exist_ok=True)
Image.new("RGB", (200, 150), (60, 60, 60)).save(test_img)
result = ai_service.recognize(str(test_img))
print("[OK] AI 识别服务返回:", result)
assert result["hazard_type"] and result["risk_level"]
print("全部自检通过！")
