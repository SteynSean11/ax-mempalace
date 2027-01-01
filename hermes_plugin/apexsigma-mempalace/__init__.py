"""Hermes memory-provider registration for apexsigma-mempalace (read-only pilot)."""

from __future__ import annotations

from .provider import Provider


def register(ctx) -> None:
    """Register a fresh provider instance; the loader creates one per agent profile."""
    ctx.register_memory_provider(Provider())


__all__ = ["Provider", "register"]
