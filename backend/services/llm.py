"""Provider-independent LLM inference adapter (Ollama default + OpenAI-compatible option)."""

import os
import requests


def get_llm_config() -> dict:
    provider = os.getenv("CAMPUSPILOT_LLM_PROVIDER", "ollama").strip().lower()
    base_url = (
        os.getenv("CAMPUSPILOT_LLM_BASE_URL")
        or os.getenv("OLLAMA_BASE_URL")
        or "http://localhost:11434"
    ).strip().rstrip("/")
    model = os.getenv("CAMPUSPILOT_LLM_MODEL", "qwen2.5:3b-instruct").strip()
    api_key = os.getenv("CAMPUSPILOT_LLM_API_KEY", "").strip()
    timeout = int(os.getenv("CAMPUSPILOT_LLM_TIMEOUT_SECONDS", "120"))
    return {
        "provider": provider,
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "timeout": timeout,
    }


def chat_completion(prompt: str, timeout: int | None = None) -> str:
    cfg = get_llm_config()
    effective_timeout = timeout if timeout is not None else cfg["timeout"]
    headers = {"Content-Type": "application/json"}
    if cfg["api_key"]:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"

    if cfg["provider"] == "openai_compatible":
        endpoint = (
            f"{cfg['base_url']}/chat/completions"
            if cfg["base_url"].endswith("/v1")
            else f"{cfg['base_url']}/v1/chat/completions"
        )
        payload = {
            "model": cfg["model"],
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        }
        response = requests.post(
            endpoint,
            headers=headers,
            json=payload,
            timeout=effective_timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()

    if cfg["provider"] == "ollama":
        endpoint = f"{cfg['base_url']}/api/chat"
        payload = {
            "model": cfg["model"],
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
        response = requests.post(
            endpoint,
            headers=headers,
            json=payload,
            timeout=effective_timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data["message"]["content"].strip()

    raise ValueError(f"Unsupported LLM provider: {cfg['provider']}")
