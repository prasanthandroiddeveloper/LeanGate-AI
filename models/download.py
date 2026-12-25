"""The two local models, fixed to exact versions. Run once, while the image is built."""
from huggingface_hub import snapshot_download

PII = dict(repo_id="knowledgator/gliner-pii-small-v1.0", revision="d21aad5b4a7ec82b3d0970fd1ac74a12c087d85e",
           allow_patterns=["*.json", "*.model", "onnx/model_quint8.onnx"])
SENTENCES = dict(repo_id="BAAI/bge-small-en-v1.5", revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
                 allow_patterns=["*.json", "vocab.txt", "model.safetensors"])

if __name__ == "__main__":
    for model in (PII, SENTENCES):
        snapshot_download(**model)
