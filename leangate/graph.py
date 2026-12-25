"""The path of every request, as a LangGraph. Read the edges at the bottom first.

    START -> hide_private -> check_cache -> check_question -> route -> ask_ai -> check_answer -> restore -> END
                                  |               |                                  |
                              found -> END    blocked -> END                     blocked -> END
"""
from functools import wraps
from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

import cache
import guardrails
import local
import privacy
import providers
import routing

BLOCKED = "Sorry, I can't help with that request."
TAG_HELP = "Tags such as <PERSON_1> or <PHONE_1> stand for hidden private values. Copy a tag exactly when you need it."


class State(TypedDict):
    """What the nodes pass along. It lives in memory for one request only."""
    app: str
    job: str
    messages: list[dict]
    guardrails: bool  # the switches each app sends
    routing: bool
    privacy: bool
    cache: bool
    private: privacy.Session  # the real private values
    hidden: dict
    vector: list[float]  # the meaning of the question, for the cache and routing
    size: str
    route: str
    model: str
    answer: str
    status: str
    path: Annotated[list[str], add]  # the nodes that ran
    used: Annotated[list[dict], add]  # tokens and cost of each AI call


def node(switch=None):
    """Skips the node if the app turned its switch off. Otherwise runs it and adds it to the path."""
    def wrap(fn):
        @wraps(fn)
        async def run(state: State):
            if switch and not state[switch]:
                return {"path": []}
            return {**await fn(state), "path": [fn.__name__]}
        return run
    return wrap


def asked(state):
    return "\n".join(m["content"] for m in state["messages"] if m["role"] == "user")


async def meaning(state):
    if state["vector"]:
        return state["vector"]
    try:
        return (await local.embed([state["messages"][-1]["content"]]))[0]
    except Exception as error:  # only saves money, so the request may go on without it
        print(f"embedding failed: {error!r}", flush=True)
        return []


def place(state):
    """Where answers are saved: per app and its exact instructions. None if the question must not be saved."""
    *instructions, question = state["messages"]
    if privacy.TAG.search(question["content"]) or any(m["role"] != "system" for m in instructions):
        return None
    return state["app"], "\n".join(m["content"] for m in instructions)


# ---------- nodes ----------

@node("privacy")
async def hide_private(state: State):
    messages = [{**m, "content": await state["private"].hide(m["content"], m["role"] == "system")} for m in state["messages"]]
    return {"messages": messages, "hidden": state["private"].counts()}


@node("cache")
async def check_cache(state: State):
    vector = await meaning(state)
    where = place(state)
    found = cache.find(where, asked(state), vector) if where and vector else None
    return {"vector": vector} | ({"answer": found, "status": "from cache", "model": "none"} if found else {})


@node("guardrails")
async def check_question(state: State):
    safe, used = await guardrails.is_safe(state["job"], asked(state))
    return {"used": used} | ({} if safe else {"status": "question blocked", "answer": BLOCKED})


@node("routing")
async def route(state: State):
    vector = await meaning(state)
    size, why = await routing.pick(vector) if vector else ("big", "could not compare")
    return {"size": size, "route": f"{size}: {why}"}


@node()
async def ask_ai(state: State):
    tag_help = [{"role": "system", "content": TAG_HELP}] if state["private"].tags else []
    text, model, used = await providers.answer(tag_help + state["messages"], state["size"])
    if state["privacy"]:  # the AI may write new private data, so hide it from the check too
        text = await state["private"].hide(text)
    return {"answer": text, "model": model, "used": [used]}


@node("guardrails")
async def check_answer(state: State):
    safe, used = await guardrails.is_safe(state["job"], asked(state), state["answer"])
    if not safe:
        return {"used": used, "status": "answer blocked", "answer": BLOCKED}
    if state["cache"] and state["privacy"] and state["vector"] and not privacy.TAG.search(state["answer"]) \
            and (where := place(state)):
        cache.save(where, asked(state), state["vector"], state["answer"])
    return {"used": used, "status": "passed"}


@node("privacy")
async def restore(state: State):
    return {"answer": state["private"].restore(state["answer"])}


# ---------- edges ----------

def finished_or(next_node):
    return lambda state: END if state["status"].endswith(("blocked", "cache")) else next_node


builder = StateGraph(State)
for step in (hide_private, check_cache, check_question, route, ask_ai, check_answer, restore):
    builder.add_node(step.__name__, step)

builder.add_edge(START, "hide_private")
builder.add_edge("hide_private", "check_cache")
builder.add_conditional_edges("check_cache", finished_or("check_question"), ["check_question", END])
builder.add_conditional_edges("check_question", finished_or("route"), ["route", END])
builder.add_edge("route", "ask_ai")
builder.add_edge("ask_ai", "check_answer")
builder.add_conditional_edges("check_answer", finished_or("restore"), ["restore", END])
builder.add_edge("restore", END)
graph = builder.compile()


async def run(app, job, messages, switches, seen):
    """Runs the graph. `seen` always holds the latest state, even if a node fails."""
    start = {"app": app, "job": job, "messages": messages, **switches, "private": privacy.Session(), "hidden": {},
             "vector": [], "size": "small", "route": "", "model": "", "answer": "", "status": "not checked",
             "path": [], "used": []}
    async for state in graph.astream(start, stream_mode="values"):
        seen.update(state)
