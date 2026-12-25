"""Two small models that run on this computer, so private data is found before anything is sent out.

/v1/extract  GLiNER finds private data. The format is the one NeMo Guardrails expects.
/v1/embed    Turns sentences into numbers, so similar questions can be compared.
"""
import torch
from fastapi import FastAPI
from gliner import GLiNER
from pydantic import BaseModel
from transformers import AutoModel, AutoTokenizer

from download import PII, SENTENCES, snapshot_download


def local(model):
    return snapshot_download(**model, local_files_only=True)


pii = GLiNER.from_pretrained(local(PII), load_onnx_model=True, onnx_model_file="onnx/model_quint8.onnx")
words = AutoTokenizer.from_pretrained(local(SENTENCES))
sentences = AutoModel.from_pretrained(local(SENTENCES)).eval()
app = FastAPI(title="Local models")


class Extract(BaseModel):
    text: str
    labels: list[str]
    threshold: float = 0.5


class Embed(BaseModel):
    texts: list[str]


@app.post("/v1/extract")
def extract(body: Extract):
    found = pii.predict_entities(body.text, body.labels, threshold=body.threshold)
    entities = [{"value": e["text"], "suggested_label": e["label"], "start_position": e["start"],
                 "end_position": e["end"], "score": float(e["score"])} for e in found]
    return {"entities": entities, "total_entities": len(entities), "tagged_text": body.text}


@app.post("/v1/embed")
def embed(body: Embed):
    batch = words(body.texts, padding=True, truncation=True, return_tensors="pt")
    with torch.inference_mode():
        first = sentences(**batch).last_hidden_state[:, 0]
    return {"vectors": torch.nn.functional.normalize(first, dim=1).tolist()}
