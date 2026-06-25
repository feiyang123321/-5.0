FROM python:3.11-slim

LABEL maintainer="xqfx@school"
LABEL version="5.0"

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libsqlite3-dev \
    && rm -rf /var/lib/apt/lists/*

# Playwright 依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgtk-3-0 libnotify4 libnss3 libxss1 libasound2 libgbm1 \
    xvfb \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN python -m playwright install chromium --with-deps 2>/dev/null || true

COPY . .

RUN mkdir -p data/exports data/logs data/browser_states

EXPOSE 8501

ENV APP_BASE_DIR=/app
ENV APP_DATA_DIR=/app/data
ENV STREAMLIT_SERVER_HEADLESS=true
ENV STREAMLIT_SERVER_ENABLE_CORS=false

CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
