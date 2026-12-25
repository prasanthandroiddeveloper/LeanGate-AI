FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt .
ENV PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=10
RUN pip install --no-cache-dir -r requirements.txt
# Short timeouts, retries and a cache, because downloads inside Docker can stall.
ENV UV_HTTP_TIMEOUT=10 UV_LINK_MODE=copy LANGSMITH_TRACING=false
RUN pip install --no-cache-dir uv
RUN --mount=type=cache,target=/root/.cache/uv for i in 1 2 3 4 5 6; do \
    uv pip install --system langgraph==1.3.6 && exit 0; echo "retry $i"; sleep 2; done; exit 1
COPY . .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
