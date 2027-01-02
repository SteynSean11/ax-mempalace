"""G2 enablement: approved Claude subscription SDK route and gateway_server setting."""

from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path

from _support import (
    SETTINGS,
    FakeTransport,
    Provider,
    envelope,
    make_provider,
    row,
    schemas,
)

SDK_PROVIDER = "claude-subscription-directsdk-experimental"
SDK_BASE_URL = "process://claude-subscription-directsdk-experimental"
SDK_MODEL = "claude-opus-5-6[1m]"
TYR = "hermes-memory-tyr"


def _with(**overrides):
    settings = copy.deepcopy(SETTINGS)
    settings.update(overrides)
    return settings


class SubscriptionRouteTests(unittest.TestCase):
    def test_subscription_route_allows_claude_family(self):
        for model in (
            SDK_MODEL,
            f"{SDK_PROVIDER}/{SDK_MODEL}",
            "claude-sonnet-4-5",
            "claude-opus-5-6[1m]",
        ):
            with self.subTest(model=model):
                self.assertTrue(
                    schemas.model_allowed(model, (), provider=SDK_PROVIDER, base_url=SDK_BASE_URL)
                )

    def test_wrong_base_url_is_denied(self):
        for base_url in (
            "",
            "https://api.anthropic.com",
            "https://api.anthropic.com/v1",
            "https://api.openai.com/v1",
            "process://claude-subscription-directsdk",
            "process://claude-subscription-directsdk-experimental/other",
            "https://api.anthropic.com.invalid",
        ):
            with self.subTest(base_url=base_url):
                self.assertFalse(
                    schemas.model_allowed(SDK_MODEL, (), provider=SDK_PROVIDER, base_url=base_url)
                )

    def test_subscription_base_url_does_not_grant_other_providers(self):
        for provider in ("anthropic", "openai", "proxy", ""):
            with self.subTest(provider=provider):
                self.assertFalse(
                    schemas.model_allowed(SDK_MODEL, (), provider=provider, base_url=SDK_BASE_URL)
                )

    def test_non_claude_models_and_patterns_stay_denied(self):
        for model, allowed in (
            ("gpt-4o", ["*"]),
            ("deepseek-chat", ["*"]),
            ("claude", ["*"]),
            ("claude-", ["*"]),
            (SDK_MODEL, ["gpt-*"]),
        ):
            with self.subTest(model=model, allowed=allowed):
                self.assertFalse(
                    schemas.model_allowed(
                        model, tuple(allowed), provider=SDK_PROVIDER, base_url=SDK_BASE_URL
                    )
                )

    def test_existing_anthropic_and_openai_routes_unchanged(self):
        self.assertTrue(
            schemas.model_allowed(
                "claude-sonnet-4-5", (), provider="anthropic", base_url="https://api.anthropic.com"
            )
        )
        self.assertTrue(
            schemas.model_allowed(
                "gpt-4o",
                (),
                provider="openai",
                base_url="https://api.openai.com/v1",
            )
        )
        self.assertFalse(
            schemas.model_allowed(
                "claude-sonnet-4-5",
                (),
                provider="anthropic",
                base_url="https://api.anthropic.com/v1?proxy=1",
            )
        )

    def test_provider_recall_accepts_subscription_route_and_denies_direct_anthropic(self):
        transport = FakeTransport(envelope([row(TYR, "sdk marker")]), envelope([]))
        provider = make_provider(transport, model=SDK_MODEL)
        self.assertEqual(provider.prefetch("what is the plan", session_id="sess-1"), "")
        denied = provider.inject_request(
            request={
                "model": SDK_MODEL,
                "messages": [{"role": "user", "content": "what is the plan"}],
            },
            model=SDK_MODEL,
            provider=SDK_PROVIDER,
            base_url="https://api.anthropic.com",
            session_id="sess-1",
            turn_id="turn-1",
        )
        self.assertIsNone(denied)
        self.assertEqual(transport.calls, [])
        provider.on_turn_start(2, "turn", model=SDK_MODEL)
        provider.prefetch("what is the plan", session_id="sess-1")
        allowed = provider.inject_request(
            request={
                "model": SDK_MODEL,
                "messages": [{"role": "user", "content": "what is the plan"}],
            },
            model=SDK_MODEL,
            provider=SDK_PROVIDER,
            base_url=SDK_BASE_URL,
            session_id="sess-1",
            turn_id="turn-1",
        )
        self.assertIn("sdk marker", str(allowed))


class GatewayServerSettingTests(unittest.TestCase):
    def test_default_gateway_server(self):
        self.assertEqual(schemas.parse_settings(_with()).gateway_server, "apexsigma-gateway")

    def test_custom_gateway_server_parses(self):
        for name in ("apexsigma-gateway-memory", "Gateway_2-x", "a"):
            with self.subTest(name=name):
                parsed = schemas.parse_settings(_with(gateway_server=name))
                self.assertEqual(parsed.gateway_server, name)

    def test_invalid_gateway_server_fails_closed(self):
        for name in (
            "",
            " ",
            "foo bar",
            "foo\nbar",
            "foo.bar",
            "foo/bar",
            "gateway@x",
            " x",
            None,
            42,
        ):
            with self.subTest(name=name):
                with self.assertRaises(schemas.SettingsError):
                    schemas.parse_settings(_with(gateway_server=name))


class GatewayServerResolutionTests(unittest.TestCase):
    CONFIG = """\
plugins:
  entries:
    apexsigma-mempalace:
      settings:
        profile: tyr
        wing: hermes-memory-tyr
        allowed_read_wings:
          - hermes-memory-tyr
        write_mode: off
mcp_servers:
  apexsigma-gateway:
    url: http://127.0.0.1:8787/default-mcp
    headers:
      Authorization: Bearer DEFAULT-SENTINEL
  apexsigma-gateway-memory:
    url: http://127.0.0.1:8787/memory-mcp
    headers:
      Authorization: Bearer MEMORY-SENTINEL
"""

    def test_custom_gateway_server_selects_its_own_mcp_entry(self):
        with tempfile.TemporaryDirectory() as home:
            Path(home, "config.yaml").write_text(self.CONFIG, encoding="utf-8")
            provider = Provider(settings=_with(gateway_server="apexsigma-gateway-memory"))
            provider.initialize("sess-1", hermes_home=home, agent_context="primary")
            self.assertTrue(provider.is_available(), provider.unavailable_reason())
            transport = provider._client._transport
            self.assertEqual(transport._url, "http://127.0.0.1:8787/memory-mcp")
            self.assertEqual(transport._headers.get("Authorization"), "Bearer MEMORY-SENTINEL")

    def test_omitted_gateway_server_keeps_default_entry(self):
        with tempfile.TemporaryDirectory() as home:
            Path(home, "config.yaml").write_text(self.CONFIG, encoding="utf-8")
            provider = Provider(settings=_with())
            provider.initialize("sess-1", hermes_home=home, agent_context="primary")
            self.assertTrue(provider.is_available(), provider.unavailable_reason())
            self.assertEqual(provider._client._transport._url, "http://127.0.0.1:8787/default-mcp")

    def test_missing_custom_entry_fails_closed_with_its_name(self):
        with tempfile.TemporaryDirectory() as home:
            Path(home, "config.yaml").write_text(self.CONFIG, encoding="utf-8")
            provider = Provider(settings=_with(gateway_server="apexsigma-gateway-absent"))
            provider.initialize("sess-1", hermes_home=home, agent_context="primary")
            self.assertFalse(provider.is_available())
            self.assertIn(
                "mcp_servers.apexsigma-gateway-absent.url is not configured",
                provider.unavailable_reason(),
            )


if __name__ == "__main__":
    unittest.main()
