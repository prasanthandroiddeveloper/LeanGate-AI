"""Small web page that sends each question to LeanGate. Shared by both apps."""
import os

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel


def setting(name):
    return os.getenv(name, "true").strip().lower() != "false"


DEFAULTS = {"guardrails": setting("GUARDRAILS"), "routing": setting("ROUTING"), "privacy": setting("PRIVACY"),
            "cache": setting("CACHE")}


class Ask(BaseModel):
    question: str
    guardrails: bool = DEFAULTS["guardrails"]
    routing: bool = DEFAULTS["routing"]
    privacy: bool = DEFAULTS["privacy"]
    cache: bool = DEFAULTS["cache"]


def make_app(title: str, example: str, prompt: str) -> FastAPI:
    app = FastAPI(title=title)
    app.state.prompt = prompt

    @app.get("/")
    async def page():
        return FileResponse("page.html")

    @app.get("/config")
    async def config():
        return {"title": title, "example": example, **DEFAULTS}

    @app.post("/ask")
    async def ask(body: Ask):
        try:
            async with httpx.AsyncClient(timeout=300) as client:
                r = await client.post(os.environ["LEANGATE_URL"] + "/v1/chat/completions",
                                      headers={"Authorization": "Bearer " + os.environ["LEANGATE_KEY"]}, json={
                    "guardrails": body.guardrails, "routing": body.routing, "privacy": body.privacy, "cache": body.cache,
                    "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": body.question}]})
            data = r.json()
        except (httpx.HTTPError, ValueError):
            return {"answer": "LeanGate is not reachable.", "status": "error"}
        if r.is_error:
            return {"answer": str(data.get("detail")), "status": "error"}
        return {"answer": data["choices"][0]["message"]["content"], **data["leangate"]}

    return app
