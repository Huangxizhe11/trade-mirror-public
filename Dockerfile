FROM python:3.11-slim

LABEL maintainer="TradeMirror Team <trademirror@outlook.com>"
LABEL description="TradeMirror — AI 个人交易教练 Agent"
LABEL version="2.4.0"

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Create user data directories
RUN mkdir -p /root/TradeMirror/{profiles,reports,raw,market_data,master_backtest/accounts,master_backtest/relativity,cache/ohlc,strategies}

# Make scripts executable
RUN chmod +x scripts/*.py

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python3 -c "import sys; sys.path.insert(0,'scripts'); import config; print('ok')" || exit 1

# Default: run demo pipeline
CMD ["python3", "scripts/run_pipeline.py", "--mode", "demo"]
