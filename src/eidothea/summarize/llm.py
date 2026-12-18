"""One model call per paper: the whole full text in, a fixed set of quoted answers out.

Works with any server that speaks the OpenAI chat-completions protocol, which local servers do:

* **vLLM** (GPU, fastest for many papers: batches concurrent requests):
  ``vllm serve <model>`` then ``EIDOTHEA_LLM_URL=http://localhost:8000/v1``
* **Ollama** (laptop): ``ollama serve`` then ``EIDOTHEA_LLM_URL=http://localhost:11434/v1``
* **llama.cpp server**, LM Studio, or a hosted OpenAI-compatible API (``EIDOTHEA_LLM_KEY``).

``EIDOTHEA_LLM_MODEL`` names the model. Not an agent: no tools, no loop, no follow-up questions, so
the same paper and model give the same kind of answer every time (temperature 0).
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from eidothea import config as settings

FIELDS = {
    "one_line": "the paper's main finding in one sentence",
    "problem": "the problem or question the paper addresses",
    "contributions": "what the authors say is new",
    "method": "how the method works, in its essential steps",
    "data": "datasets, environments, hardware or participants used",
    "baselines": "what the method is compared against",
    "results": "the main quantitative results, with the numbers exactly as reported",
    "limitations": "limitations, failure cases or open problems the paper states",
}

SYSTEM = """You summarise one scientific paper for researchers who will make decisions from your summary.
Rules:
- Use only the paper text you are given. Never use outside knowledge.
- Every item has a "claim" (your words, short) and a "quote": a passage copied VERBATIM from the paper
  (up to 40 words) that supports the claim. Do not change a word of the quote.
- Numbers in a claim must be written exactly as the paper writes them.
- If the paper does not state something, leave that list empty. Do not guess.
- Answer with one JSON object and nothing else."""


def prompt(title: str, text: str, truncated: bool) -> str:
    schema = {k: [{"claim": "...", "quote": "..."}] for k in FIELDS}
    fields = "\n".join(f'- "{k}": {v}' for k, v in FIELDS.items())
    note = "\n(The paper was cut to fit the context window; summarise what is shown.)" if truncated else ""
    return (f"Fields (each a list of items, 0 to 5 items; one_line exactly 1):\n{fields}\n\n"
            f"JSON shape: {json.dumps(schema)}\n\nPaper: {title}{note}\n\n<paper>\n{text}\n</paper>")


def config() -> dict:
    return {"url": settings.get("EIDOTHEA_LLM_URL").rstrip("/"),
            "model": settings.get("EIDOTHEA_LLM_MODEL"),
            "key": settings.get("EIDOTHEA_LLM_KEY")}


def available() -> tuple[bool, str]:
    c = config()
    if not c["url"] or not c["model"]:
        return False, "set EIDOTHEA_LLM_URL and EIDOTHEA_LLM_MODEL (a vLLM, Ollama or other OpenAI-compatible server)"
    return True, ""


def _opener(url: str) -> urllib.request.OpenerDirector:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))   # local servers: no proxy
    return urllib.request.build_opener()


def _post(url: str, payload: dict, key: str, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {key}"} if key else {})})
    with _opener(url).open(req, timeout=timeout) as r:
        return json.loads(r.read())


def parse_json(text: str) -> dict:
    """The first JSON object in ``text`` (models sometimes wrap it in prose or code fences)."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M)
    start = text.find("{")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)) if start >= 0 else []:
        ch = text[i]
        if in_str:
            esc = ch == "\\" and not esc
            if ch == '"' and not esc:
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start:i + 1])
    raise ValueError("no JSON object in the model's answer")


def chat_json(system: str, user: str, *, timeout: float = 600, max_tokens: int = 2000) -> tuple[dict, str]:
    """One JSON answer from the configured model server: ``(parsed object, model name)``. Raises on failure."""
    c = config()
    payload = {"model": c["model"], "messages": [{"role": "system", "content": system},
                                                 {"role": "user", "content": user}],
               "temperature": 0, "max_tokens": max_tokens, "response_format": {"type": "json_object"}}
    url = f"{c['url']}/chat/completions"
    try:
        resp = _post(url, payload, c["key"], timeout)
    except urllib.error.HTTPError as exc:
        if exc.code != 400:
            raise
        payload.pop("response_format")            # servers without JSON mode
        resp = _post(url, payload, c["key"], timeout)
    return parse_json(resp["choices"][0]["message"]["content"]), resp.get("model", c["model"])


def summarize(title: str, text: str, *, max_chars: int = 60000, timeout: float = 600,
              max_tokens: int = 2500) -> dict:
    """``{"fields": {name: [{"claim", "quote"}]}, "model", "truncated", "usage"}``. Raises on failure."""
    c = config()
    truncated = len(text) > max_chars
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt(title, text[:max_chars], truncated)}]
    payload = {"model": c["model"], "messages": messages, "temperature": 0, "max_tokens": max_tokens,
               "response_format": {"type": "json_object"}}
    url = f"{c['url']}/chat/completions"
    try:
        resp = _post(url, payload, c["key"], timeout)
    except urllib.error.HTTPError as exc:
        if exc.code != 400:
            raise
        payload.pop("response_format")            # servers without JSON mode
        resp = _post(url, payload, c["key"], timeout)
    answer = parse_json(resp["choices"][0]["message"]["content"])
    fields = {}
    for k in FIELDS:
        items = answer.get(k) or []
        if isinstance(items, dict):
            items = [items]
        fields[k] = [{"claim": str(i.get("claim", "")).strip(), "quote": str(i.get("quote", "")).strip()}
                     for i in items if isinstance(i, dict) and (i.get("claim") or i.get("quote"))]
    return {"fields": fields, "model": resp.get("model", c["model"]), "truncated": truncated,
            "usage": resp.get("usage", {})}
