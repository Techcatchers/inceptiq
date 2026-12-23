"""Agent runtime facade (PRD 06 §1.1, 14 §3): the only package that imports ``google.adk``.

Note: only the model bridge so far, which the eval harness's user simulator needs. The
AgentSpec-to-ADK builder lands with the first agent.
"""

import re
from typing import Any, override

from google.adk.models.lite_llm import LiteLlm, LiteLLMClient
from google.adk.models.registry import LLMRegistry

from core import llm


class _RouterClient(LiteLLMClient):
    """ADK's LiteLLM client, sent through ``core.llm`` so our Router resolves the alias."""

    @override
    async def acompletion(  # Any: ADK's own signature, passed through unchanged
        self, model: Any, messages: Any, tools: Any, **kwargs: Any
    ) -> Any:
        return await llm.acompletion(model, messages=messages, tools=tools, **kwargs)


class AliasLlm(LiteLlm):
    """An ADK model named by a ``config/models.yaml`` alias and served by ``core.llm``."""

    def __init__(self, model: str, **kwargs: Any) -> None:  # Any: ADK's LiteLLM options
        super().__init__(model=model, llm_client=_RouterClient(), **kwargs)

    @classmethod
    @override
    def supported_models(cls) -> list[str]:
        return [re.escape(alias) for alias in llm.aliases()]


def register_model_aliases() -> None:
    """Let ADK resolve alias names (such as the eval simulator's ``fast``) to AliasLlm."""
    LLMRegistry.register(AliasLlm)
