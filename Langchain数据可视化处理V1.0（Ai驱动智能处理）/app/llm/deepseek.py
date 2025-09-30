from __future__ import annotations

from langchain_openai import ChatOpenAI

from app.utils.environment import AppSettings


def create_deepseek_chat(settings: AppSettings) -> ChatOpenAI:
    """Return a DeepSeek-backed chat model via the OpenAI-compatible endpoint."""

    if not settings.deepseek_api_key:
        raise ValueError("DeepSeek API key not configured. Set DEEPSEEK_API_KEY in .env.")

    return ChatOpenAI(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=0.2,
    )
