# 红果短剧爬虫运行环境（连接外部 Appium/模拟器）
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    adb \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config/ config/
COPY src/ src/
COPY scripts/ scripts/

ENV PYTHONPATH=/app
ENV APPIUM_SERVER_URL=http://android:4723

# 默认执行爬虫（可被 compose 覆盖为 wait + run）
CMD ["python", "scripts/run_crawler.py"]
