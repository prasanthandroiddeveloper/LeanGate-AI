"""LeanGate: the API and the screen. The path of each request is in graph.py."""
import hmac
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import yaml
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import graph
import privacy
import providers
import store

APPS = yaml.safe_load(Path("apps.yml").read_text(encoding="utf-8"))
app = FastAPI(title="LeanGate")


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class Chat(BaseModel):
    messages: list[Message] = Field(min_length=1)
    guardrails: bool = True  # each app decides. On if the app says nothing.
    routing: bool = True
    privacy: bool = True
    cache: bool = True


def who(authorization: str) -> str:
    """Finds the app from its secret key."""
    given = authorization.removeprefix("Bearer ").encode()
    for app_id, a in APPS.items():
        key = os.getenv(a["key"], "")
        if key and hmac.compare_digest(given, key.encode()):
            return app_id
    raise HTTPException(401, "Unknown app key")


@app.post("/v1/chat/completions")
async def chat(body: Chat, authorization: str = Header("")):
    app_id = who(authorization)
    if body.messages[-1].role != "user":
        raise HTTPException(400, "The last message must be from the user")
    started, state = time.perf_counter(), {}
    switches = {k: getattr(body, k) for k in ("guardrails", "routing", "privacy", "cache")}
    failed = True
    try:
        await graph.run(app_id, APPS[app_id]["job"], [m.model_dump() for m in body.messages], switches, state)
        failed = False
    except providers.Unavailable as error:
        raise HTTPException(503, str(error)) from error
    finally:
        info = {k: state.get(k) for k in ("status", "hidden", "route", "model", "path")} | switches
        if failed:
            info["status"] = "error"
        # Keep the question only if private data was hidden in it, because the record is permanent
        ready = "hide_private" in state.get("path", [])
        info["question"] = state["messages"][-1]["content"] if ready else ""
        used = state.get("used", [])
        info["tokens"] = sum(u["tokens"] for u in used)
        info["cost"] = sum(u["cost"] or 0 for u in used)
        info["no_price"] = sum(u["cost"] is None for u in used)  # AI calls the cost leaves out
        info["ms"] = round((time.perf_counter() - started) * 1000)
        info |= {"app": app_id, "time": datetime.now(timezone.utc).isoformat()}
        store.add(info)
    return {"object": "chat.completion", "leangate": info, "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": state["answer"]}}]}


@app.get("/api/status")
async def status():
    ready = providers.ready("groq", "nvidia")
    return {"providers": [name for name, _ in ready],
            "models": {s: ready[0][1][s] for s in ("small", "big", "safety")} if ready else {},
            "hides": list(privacy.KINDS), "apps": {k: v["name"] for k, v in APPS.items()},
            "usage": store.usage(), "recent": store.recent()}


@app.get("/")
async def screen():
    return FileResponse("index.html")
