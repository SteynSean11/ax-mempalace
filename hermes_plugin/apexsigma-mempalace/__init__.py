"""Hermes memory-provider registration for apexsigma-mempalace (read-only pilot)."""

from __future__ import annotations

from .provider import Provider


def register(ctx) -> None:
    """Register a fresh provider instance; the loader creates one per agent profile."""
    provider = Provider()
    ctx.register_memory_provider(provider)
    provider._registration = ctx.register_middleware("llm_request", provider.inject_request)


__all__ = ["Provider", "register"]
