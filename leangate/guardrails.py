"""Layer 1: NeMo Guardrails. Checks each question and each answer."""
import asyncio
from functools import cache
from pathlib import Path

import yaml
from nemoguardrails import LLMRails, RailsConfig
from nemoguardrails.context import explain_info_var
from nemoguardrails.logging.explain import ExplainInfo
from nemoguardrails.rails.llm.options import RailStatus, RailType

from providers import ALL, Unavailable, ready, use

RULES = Path("rails/rules.yml").read_text(encoding="utf-8")


@cache
def rails_for(job: str, provider: str, model: str) -> LLMRails:
    p = ALL[provider]
    config = yaml.safe_load(RULES.replace("__JOB__", job))
    config["models"] = [{"type": "main", "engine": "openai", "model": model,
                         "api_key_env_var": p["key"], "parameters": {"base_url": p["url"], "max_retries": 0}}]
    return LLMRails(RailsConfig.from_content(config=config))


async def is_safe(job: str, question: str, reply: str | None = None) -> tuple[bool, list]:
    """Checks the reply if there is one, otherwise the question. Returns (safe, AI use)."""
    messages = [{"role": "user", "content": question}]
    if reply is not None:
        messages.append({"role": "assistant", "content": reply})
    rail = RailType.INPUT if reply is None else RailType.OUTPUT
    models = [(name, model) for name, p in ready("groq", "nvidia") for model in dict.fromkeys((p["safety"], p["small"]))]
    for name, model in models:  # a busy model is skipped at once, never waited for
        try:
            explain_info_var.set(mine := ExplainInfo())  # this request only, as many run at once
            result = await asyncio.wait_for(rails_for(job, name, model).check_async(messages, rail_types=[rail]), 45)
            used = [use(model, c.prompt_tokens or 0, c.completion_tokens or 0) for c in mine.llm_calls]
            return result.status == RailStatus.PASSED, used
        except Exception as error:  # any failure: try the next provider, never let it through
            print(f"{name} {model} guardrail failed: {error!r}", flush=True)
    raise Unavailable("The guardrails check could not run. Check the keys in .env.")
