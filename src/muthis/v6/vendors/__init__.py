"""One module per vendor, one small table in each. `brain(name)` builds the chosen one."""

from __future__ import annotations

from .base import Brain, BrainTurn, Finished, Setting, TextDelta, ToolCall, ToolResult

DEFAULT = "gpt-6-luna/none"          # provisional winner of the race of 29 December 2026; no Claude row has run


def settings() -> dict[str, Setting]:
    from . import anthropic_models, openai_models
    return {**openai_models.SETTINGS, **anthropic_models.SETTINGS}


def brain(name: str, keys: dict[str, str]) -> Brain:
    """`keys` maps the vendor to its key. An unknown name is an error, never a silent default."""
    from . import anthropic_models, openai_models
    if name in openai_models.SETTINGS:
        return openai_models.OpenAIBrain(openai_models.SETTINGS[name], keys["openai"])
    if name in anthropic_models.SETTINGS:
        return anthropic_models.AnthropicBrain(anthropic_models.SETTINGS[name], keys["anthropic"])
    raise KeyError(f"unknown model setting {name!r}; known: {', '.join(settings())}")


__all__ = ["Brain", "BrainTurn", "DEFAULT", "Finished", "Setting", "TextDelta", "ToolCall", "ToolResult", "brain",
           "settings"]
