# 巡检机器人 - 后端镜像（根目录版，供云托管自动识别）
# 构建上下文 = 项目根目录，保持 backend/ 与 admin/ 同级
FROM python:3.11-slim

ENV TZ=Asia/Shanghai \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY backend /app/backend
COPY admin /app/admin

WORKDIR /app/backend
RUN pip install --no-cache-dir -r requirements.txt -i https://mirrors.tencent.com/pypi/simple --trusted-host mirrors.tencent.com

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]