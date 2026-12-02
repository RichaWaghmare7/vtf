import asyncio
import base64
import os
import random
from dataclasses import dataclass

import httpx

from .tasks import Task


@dataclass
class Request:
    task: Task
    condition: str
    prompt: str
    image: bytes | None


class ModelError(Exception):
    pass


class Client:
    name = "client"

    async def ask(self, req: Request) -> str:
        raise NotImplementedError

    async def close(self):
        return None


async def post_json(http, url, headers, body, tries=5):
    wait = 2.0
    for attempt in range(tries):
        last = attempt == tries - 1
        try:
            reply = await http.post(url, headers=headers, json=body, timeout=float(os.environ.get("VTF_TIMEOUT", 240)))
        except (httpx.TimeoutException, httpx.TransportError) as err:
            if last:
                raise ModelError(f"network: {err}") from err
            await asyncio.sleep(wait)
            wait *= 2
            continue
        if reply.status_code < 400:
            return reply.json()
        retryable = reply.status_code in (408, 409, 429) or reply.status_code >= 500
        if last or not retryable:
            raise ModelError(f"{reply.status_code}: {reply.text[:300]}")
        try:
            pause = float(reply.headers.get("retry-after", wait))
        except ValueError:
            pause = wait
        await asyncio.sleep(min(pause, 60))
        wait *= 2


class HttpClient(Client):
    key_env = ""

    def __init__(self, model, max_tokens=2048, temperature=None, key=None, transport=None):
        self.model, self.max_tokens, self.temperature = model, max_tokens, temperature
        self.key = key or os.environ.get(self.key_env, "")
        if not self.key and transport is None:
            raise ModelError(f"set {self.key_env} to use {self.name}")
        self.key = self.key or "test-key"
        self.http = httpx.AsyncClient(transport=transport)

    async def close(self):
        await self.http.aclose()


def b64(image):
    return base64.b64encode(image).decode()


class AnthropicClient(HttpClient):
    key_env = "ANTHROPIC_API_KEY"
    url = "https://api.anthropic.com/v1/messages"

    @property
    def name(self):
        return f"anthropic:{self.model}"

    async def ask(self, req):
        parts = []
        if req.image:
            parts.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64(req.image)}})
        parts.append({"type": "text", "text": req.prompt})
        body = {"model": self.model, "max_tokens": self.max_tokens, "messages": [{"role": "user", "content": parts}]}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        data = await post_json(self.http, self.url, headers, body)
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")


class OpenAIClient(HttpClient):
    key_env = "OPENAI_API_KEY"
    url = "https://api.openai.com/v1/chat/completions"

    @property
    def name(self):
        return f"openai:{self.model}"

    async def ask(self, req):
        parts = [{"type": "text", "text": req.prompt}]
        if req.image:
            parts.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64(req.image)}"}})
        body = {"model": self.model, "max_completion_tokens": self.max_tokens, "messages": [{"role": "user", "content": parts}]}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        data = await post_json(self.http, self.url, {"Authorization": f"Bearer {self.key}"}, body)
        return data["choices"][0]["message"].get("content") or ""


class GoogleClient(HttpClient):
    key_env = "GOOGLE_API_KEY"

    @property
    def name(self):
        return f"google:{self.model}"

    async def ask(self, req):
        parts = [{"text": req.prompt}]
        if req.image:
            parts.append({"inline_data": {"mime_type": "image/png", "data": b64(req.image)}})
        config = {"maxOutputTokens": self.max_tokens}
        if self.temperature is not None:
            config["temperature"] = self.temperature
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        data = await post_json(self.http, url, {"x-goog-api-key": self.key}, {"contents": [{"parts": parts}], "generationConfig": config})
        candidate = (data.get("candidates") or [{}])[0]
        return "".join(p.get("text", "") for p in candidate.get("content", {}).get("parts", []))


class OpenRouterClient(HttpClient):
    key_env = "OPENROUTER_API_KEY"
    url = "https://openrouter.ai/api/v1/chat/completions"

    @property
    def name(self):
        return f"openrouter:{self.model}"

    async def ask(self, req):
        parts = [{"type": "text", "text": req.prompt}]
        if req.image:
            parts.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64(req.image)}"}})
        body = {"model": self.model, "max_tokens": self.max_tokens, "messages": [{"role": "user", "content": parts}]}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        headers = {"Authorization": f"Bearer {self.key}", "X-Title": "Visual Task Factory"}
        data = await post_json(self.http, self.url, headers, body)
        if not data.get("choices"):
            raise ModelError(f"openrouter returned no answer: {str(data.get('error', data))[:250]}")
        content = data["choices"][0].get("message", {}).get("content") or ""
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return content


class LocalClient(OpenRouterClient):
    key_env = "LOCAL_API_KEY"

    def __init__(self, model, max_tokens=2048, temperature=None, key=None, transport=None, base_url=None):
        super().__init__(model, max_tokens, temperature, key or "local", transport)
        root = (base_url or os.environ.get("LOCAL_BASE_URL") or "http://localhost:11434/v1").rstrip("/")
        self.url = f"{root}/chat/completions"

    @property
    def name(self):
        return f"local:{self.model}"


def wrong_answer(task, rng):
    if task.answer_type == "yes_no":
        return "no" if task.answer == "yes" else "yes"
    if task.answer_type == "count":
        return str(max(1, int(task.answer) + rng.choice([-1, 1])))
    labels = sorted({d.label for d in task.spec.doors if d.is_exit} - {task.answer})
    return rng.choice(labels) if labels else task.answer


def blind_guess(task, rng):
    if task.answer_type == "yes_no":
        return rng.choice(["yes", "no"])
    if task.answer_type == "count":
        return str(rng.choice([2, 2, 3, 3, 4]))
    return rng.choice(sorted({d.label for d in task.spec.doors if d.is_exit}))


class MockClient(Client):
    def __init__(self, policy="ideal", seed=0):
        self.policy, self.seed = policy, seed
        self.name = f"mock:{policy}"

    async def ask(self, req):
        task, rng = req.task, random.Random(f"{self.seed}-{req.task.id}-{req.condition}")
        sees_plan = req.condition == "image"
        kind, _, arg = self.policy.partition(":")
        if kind == "ideal":
            answer = task.answer if sees_plan else "unknown"
        elif kind == "prior":
            answer = {"yes_no": "yes", "exit": "Exit A", "count": "2"}[task.answer_type]
        elif kind == "guesser":
            answer = blind_guess(task, rng)
        elif kind == "noisy":
            chance = float(arg or 0.8) - 0.3 * task.meta.get("difficulty", 0)
            answer = task.answer if sees_plan and rng.random() < chance else (
                wrong_answer(task, rng) if sees_plan else blind_guess(task, rng))
        else:
            raise ModelError(f"unknown mock policy {self.policy}")
        return f"Working it out step by step.\nAnswer: {answer}"


def make_client(spec, **kw):
    provider, _, model = spec.partition(":")
    if provider == "mock":
        return MockClient(model or "ideal")
    classes = {"anthropic": AnthropicClient, "openai": OpenAIClient, "google": GoogleClient,
               "openrouter": OpenRouterClient, "local": LocalClient}
    if provider not in classes:
        raise ModelError(f"unknown provider {provider!r}; use anthropic:, openai:, google:, openrouter:, local: or mock:")
    return classes[provider](model, **kw)
