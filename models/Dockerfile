FROM python:3.12-slim
WORKDIR /srv
# Short timeouts, retries and a cache, because downloads inside Docker can stall.
ENV UV_HTTP_TIMEOUT=15 UV_LINK_MODE=copy HF_HUB_DOWNLOAD_TIMEOUT=15 HF_HOME=/models
RUN pip install --no-cache-dir --retries 10 --timeout 60 uv
RUN --mount=type=cache,target=/root/.cache/uv for i in 1 2 3 4 5 6; do \
    uv pip install --system --index https://download.pytorch.org/whl/cpu torch==2.8.0+cpu && exit 0; echo "retry $i"; sleep 2; done; exit 1
RUN --mount=type=cache,target=/root/.cache/uv for i in 1 2 3 4 5 6; do \
    uv pip install --system gliner onnxruntime fastapi uvicorn && exit 0; echo "retry $i"; sleep 2; done; exit 1
COPY download.py .
RUN for i in 1 2 3 4 5 6 7 8; do python download.py && exit 0; echo "retry $i"; sleep 2; done; exit 1
# From here on the models are local. Nothing is fetched or sent out.
ENV HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
COPY main.py .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
