"""AT-04/AT-05/AT-06/AT-08: provider recall, scope, budget, cache and fail-open."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from _support import (
    APPROVED_MODEL,
    SETTINGS,
    FakeTransport,
    GatewayError,
    Provider,
    envelope,
    make_provider,
    row,
)

TYR = "hermes-memory-tyr"
SHARED = "hermes-memory-shared"


class RecallSuccessTests(unittest.TestCase):
    def test_scoped_recall_returns_context_with_provenance(self):
        transport = FakeTransport(
            envelope([row(TYR, "MARKER-TYR remember this", row_id="d1")]),
            envelope([row(SHARED, "MARKER-SHARED shared fact", row_id="d2")]),
        )
        provider = make_provider(transport)
        context = provider.prefetch("what did we decide about markers", session_id="sess-1")
        self.assertIn("MARKER-TYR", context)
        self.assertIn("MARKER-SHARED", context)
        self.assertIn(TYR, context)
        self.assertIn(SHARED, context)
        status = provider.recall_status()
        self.assertIsNotNone(status)
        self.assertEqual(status.count, 2)
        self.assertEqual(len(transport.calls), 2)
        for _, arguments, _ in transport.calls:
            self.assertEqual(arguments["tool_name"], "mempalace_search")
            self.assertIn(arguments["params"]["wing"], (TYR, SHARED))

    def test_no_results_returns_empty_context(self):
        transport = FakeTransport(envelope([]), envelope([]))
        provider = make_provider(transport)
        self.assertEqual(provider.prefetch("nothing stored about this", session_id="sess-1"), "")
        self.assertIsNone(provider.recall_status())
        self.assertEqual(provider.stats().get("empty"), 1)

    def test_trivial_prompt_skips_gateway(self):
        transport = FakeTransport()
        provider = make_provider(transport)
        self.assertEqual(provider.prefetch("thanks!", session_id="sess-1"), "")
        self.assertEqual(provider.prefetch("", session_id="sess-1"), "")
        self.assertEqual(transport.calls, [])

    def test_unapproved_model_gets_no_recall(self):
        transport = FakeTransport()
        provider = make_provider(transport, model="deepseek-chat")
        self.assertEqual(provider.prefetch("what is my favourite colour", session_id="sess-1"), "")
        self.assertEqual(transport.calls, [])
        self.assertEqual(provider.stats().get("skipped_model"), 1)

    def test_unobserved_model_gets_no_recall(self):
        transport = FakeTransport()
        provider = make_provider(transport, model="")
        self.assertEqual(provider.prefetch("what is my favourite colour", session_id="sess-1"), "")
        self.assertEqual(transport.calls, [])
        self.assertEqual(provider.stats().get("skipped_model"), 1)

    def test_allowed_model_override_pattern(self):
        settings = copy.deepcopy(SETTINGS)
        settings["allowed_models"] = ["claude-opus-5-6[1m]"]
        transport = FakeTransport(
            envelope([row(TYR, "ok")]),
            envelope([]),
        )
        provider = make_provider(transport, settings=settings, model="anthropic/claude-opus-5-6[1m]")
        self.assertIn("ok", provider.prefetch("question about the plan", session_id="sess-1"))
        self.assertEqual(len(transport.calls), 2)


class ScopePolicyTests(unittest.TestCase):
    def test_wrong_wing_rows_are_discarded(self):
        denied_marker = "DENIED-MERCATOR-SENTINEL"
        transport = FakeTransport(
            envelope([
                row(TYR, "allowed row", row_id="ok1"),
                row("wing_hermes-mercator", denied_marker, row_id="bad1"),
                row(SHARED, "wrong wing answer during tyr query", row_id="bad2"),
                {"text": "row with no wing", "source_file": "x.md"},
            ]),
            envelope([row(SHARED, "shared row", row_id="ok2")]),
        )
        provider = make_provider(transport)
        context = provider.prefetch("scoped question", session_id="sess-1")
        self.assertIn("allowed row", context)
        self.assertIn("shared row", context)
        self.assertNotIn(denied_marker, context)
        self.assertNotIn("wrong wing answer", context)
        self.assertNotIn("row with no wing", context)
        self.assertGreaterEqual(provider.stats().get("discarded_wrong_wing", 0), 3)

    def test_all_rows_wrong_wing_returns_empty(self):
        transport = FakeTransport(
            envelope([row("wing_hermes-tyr", "historical transcript marker")]),
            envelope([row("hermes-memory-vida", "vida marker")]),
        )
        provider = make_provider(transport)
        self.assertEqual(provider.prefetch("anything", session_id="sess-1"), "")
        self.assertIsNone(provider.recall_status())

    def test_every_request_is_explicitly_scoped(self):
        transport = FakeTransport(envelope([]), envelope([]))
        provider = make_provider(transport)
        provider.prefetch("scope check question", session_id="sess-1")
        wings = [arguments["params"]["wing"] for _, arguments, _ in transport.calls]
        self.assertEqual(wings, [TYR, SHARED])
        self.assertEqual(len(set(wings)), len(wings))
        for wing in wings:
            self.assertTrue(wing)
            self.assertNotIn("*", wing)
            self.assertFalse(wing.startswith("wing_hermes"))


class BudgetTests(unittest.TestCase):
    def test_result_count_and_character_budget(self):
        long_text = " ".join(f"word{i}" for i in range(2000))
        rows_tyr = [row(TYR, long_text, row_id=f"t{i}") for i in range(3)]
        rows_shared = [row(SHARED, long_text, row_id=f"s{i}") for i in range(3)]
        transport = FakeTransport(envelope(rows_tyr), envelope(rows_shared))
        provider = make_provider(transport)
        context = provider.prefetch("large result set question", session_id="sess-1")
        self.assertLessEqual(len(context), 1500)
        self.assertLessEqual(provider.recall_status().count, 3)
        self.assertEqual(context.count("\n- ["), provider.recall_status().count)
        self.assertGreater(provider.stats().get("truncated", 0), 0)

    def test_small_budget_is_respected(self):
        settings = copy.deepcopy(SETTINGS)
        settings["prefetch"] = {"max_results": 2, "max_chars": 200, "timeout_ms": 1000}
        transport = FakeTransport(
            envelope([row(TYR, "a" * 500, row_id="a"), row(TYR, "b" * 500, row_id="b")]),
            envelope([row(SHARED, "c" * 500, row_id="c")]),
        )
        provider = make_provider(transport, settings=settings)
        context = provider.prefetch("budget question", session_id="sess-1")
        self.assertLessEqual(len(context), 200)
        self.assertLessEqual(provider.recall_status().count, 2)
        for _, arguments, _ in transport.calls:
            self.assertLessEqual(arguments["params"]["limit"], 2)

    def test_truncation_is_deterministic(self):
        text = "alpha beta gamma delta epsilon " * 50
        outputs = []
        for _ in range(2):
            transport = FakeTransport(
                envelope([row(TYR, text, row_id="d1")]),
                envelope([row(SHARED, "", row_id="d2")]),
            )
            provider = make_provider(transport)
            outputs.append(provider.prefetch("deterministic budget question", session_id="sess-1"))
        self.assertEqual(outputs[0], outputs[1])
        self.assertLessEqual(len(outputs[0]), 1500)


class CacheIsolationTests(unittest.TestCase):
    def test_duplicate_query_within_session_uses_cache(self):
        transport = FakeTransport(
            envelope([row(TYR, "cached answer", row_id="d1")]),
            envelope([]),
        )
        provider = make_provider(transport)
        first = provider.prefetch("repeat this question", session_id="sess-1")
        calls_after_first = len(transport.calls)
        second = provider.prefetch("repeat this question", session_id="sess-1")
        self.assertEqual(first, second)
        self.assertEqual(len(transport.calls), calls_after_first)
        self.assertEqual(provider.stats().get("cache_hits"), 1)

    def test_new_session_does_not_reuse_cache(self):
        transport = FakeTransport(
            envelope([row(TYR, "session one answer", row_id="d1")]),
            envelope([]),
            envelope([row(TYR, "session two answer", row_id="d1")]),
            envelope([]),
        )
        provider = make_provider(transport)
        first = provider.prefetch("same question text", session_id="sess-1")
        second = provider.prefetch("same question text", session_id="sess-2")
        self.assertIn("session one answer", first)
        self.assertIn("session two answer", second)
        self.assertEqual(len(transport.calls), 4)

    def test_session_switch_reset_clears_cache(self):
        transport = FakeTransport(
            envelope([row(TYR, "first answer", row_id="d1")]),
            envelope([]),
            envelope([row(TYR, "second answer", row_id="d1")]),
            envelope([]),
        )
        provider = make_provider(transport)
        provider.prefetch("switch question", session_id="sess-1")
        provider.on_session_switch("sess-1", reset=True)
        context = provider.prefetch("switch question", session_id="sess-1")
        self.assertIn("second answer", context)
        self.assertEqual(len(transport.calls), 4)

    def test_provider_instances_do_not_share_cache(self):
        transport_a = FakeTransport(
            envelope([row(TYR, "profile A answer", row_id="d1")]),
            envelope([]),
        )
        transport_b = FakeTransport(
            envelope([row(TYR, "profile B answer", row_id="d1")]),
            envelope([]),
        )
        settings_b = copy.deepcopy(SETTINGS)
        settings_b["profile"] = "erotes-wolf"
        provider_a = make_provider(transport_a)
        provider_b = Provider(settings=settings_b, transport=transport_b)
        provider_b.initialize("sess-1", hermes_home="/nonexistent")
        provider_b.on_turn_start(1, "turn", model=APPROVED_MODEL)
        first = provider_a.prefetch("isolation question", session_id="sess-1")
        second = provider_b.prefetch("isolation question", session_id="sess-1")
        self.assertIn("profile A answer", first)
        self.assertIn("profile B answer", second)
        self.assertNotIn("profile B answer", first)
        self.assertEqual(len(transport_a.calls), 2)
        self.assertEqual(len(transport_b.calls), 2)


class FailOpenTests(unittest.TestCase):
    def test_auth_failure_returns_empty_and_is_counted(self):
        transport = FakeTransport(GatewayError("auth", "HTTP 401"))
        provider = make_provider(transport)
        self.assertEqual(provider.prefetch("auth failure question", session_id="sess-1"), "")
        self.assertEqual(len(transport.calls), 1)  # no retry loop
        self.assertEqual(provider.stats().get("error_auth"), 1)
        self.assertIsNone(provider.recall_status())

    def test_timeout_returns_empty_and_is_counted(self):
        transport = FakeTransport(GatewayError("timeout"))
        provider = make_provider(transport)
        self.assertEqual(provider.prefetch("timeout question", session_id="sess-1"), "")
        self.assertEqual(provider.stats().get("error_timeout"), 1)

    def test_malformed_envelope_returns_empty(self):
        transport = FakeTransport({"success": True, "server": "wrong", "result": {}})
        provider = make_provider(transport)
        self.assertEqual(provider.prefetch("malformed question", session_id="sess-1"), "")
        self.assertEqual(provider.stats().get("error_server_mismatch"), 1)

    def test_unexpected_exception_does_not_escape(self):
        class Boom:
            def call(self, *args, **kwargs):
                raise RuntimeError("SENTINEL-SECRET boom")

        provider = make_provider(Boom())
        self.assertEqual(provider.prefetch("boom question", session_id="sess-1"), "")
        self.assertEqual(provider.stats().get("errors"), 1)

    def test_failure_log_contains_no_query_or_content(self):
        transport = FakeTransport(GatewayError("timeout"))
        provider = make_provider(transport)
        sentinel = "SENSITIVE-QUERY-SENTINEL"
        with self.assertLogs("apexsigma_mempalace", level="WARNING") as captured:
            provider.prefetch(f"question with {sentinel}", session_id="sess-1")
        joined = "\n".join(captured.output)
        self.assertIn("timeout", joined)
        self.assertNotIn(sentinel, joined)

    def test_invalid_settings_disable_provider(self):
        for bad in (
            {"allowed_read_wings": [], "write_mode": "off"},
            {"allowed_read_wings": [TYR], "write_mode": "on"},
            {"allowed_read_wings": ["hermes-memory-vida"], "write_mode": "off"},
            {"allowed_read_wings": ["*"], "write_mode": "off"},
        ):
            with self.subTest(settings=bad):
                transport = FakeTransport()
                provider = Provider(settings=bad, transport=transport)
                self.assertFalse(provider.is_available())
                self.assertEqual(provider.prefetch("should not recall", session_id="s"), "")
                self.assertEqual(transport.calls, [])

    def test_handle_tool_call_refuses_without_transport(self):
        transport = FakeTransport()
        provider = make_provider(transport)
        result = json.loads(provider.handle_tool_call("mempalace_add_drawer", {"content": "x"}))
        self.assertIn("error", result)
        self.assertEqual(transport.calls, [])


class ConfigIntegrationTests(unittest.TestCase):
    CONFIG = """\
memory:
  provider: apexsigma-mempalace
plugins:
  entries:
    apexsigma-mempalace:
      settings:
        profile: tyr
        wing: hermes-memory-tyr
        allowed_read_wings:
          - hermes-memory-tyr
          - hermes-memory-shared
        write_mode: off
        prefetch:
          max_results: 3
          max_chars: 1500
          timeout_ms: 2000
mcp_servers:
  apexsigma-gateway:
    url: http://127.0.0.1:8787/mcp
    headers:
      Authorization: Bearer SENTINEL-GATEWAY-SECRET
"""

    def test_settings_and_gateway_route_load_from_profile_config(self):
        with tempfile.TemporaryDirectory() as home:
            Path(home, "config.yaml").write_text(self.CONFIG, encoding="utf-8")
            transport = FakeTransport(
                envelope([row(TYR, "config-driven recall", row_id="d1")]),
                envelope([]),
            )
            provider = Provider(transport=transport)
            provider.initialize("sess-1", hermes_home=home, agent_context="primary")
            self.assertTrue(provider.is_available(), provider.unavailable_reason())
            provider.on_turn_start(1, "turn", model=APPROVED_MODEL)
            context = provider.prefetch("config question", session_id="sess-1")
            self.assertIn("config-driven recall", context)
            self.assertEqual([a["params"]["wing"] for _, a, _ in transport.calls], [TYR, SHARED])
            self.assertNotIn("SENTINEL-GATEWAY-SECRET", context)
            self.assertNotIn("SENTINEL-GATEWAY-SECRET", provider.unavailable_reason())

    def test_gateway_header_placeholder_is_resolved_from_profile_env(self):
        with tempfile.TemporaryDirectory() as home:
            Path(home, "config.yaml").write_text(
                self.CONFIG.replace("Bearer SENTINEL-GATEWAY-SECRET", "Bearer ${TEST_GATEWAY_TOKEN}"),
                encoding="utf-8",
            )
            Path(home, ".env").write_text("TEST_GATEWAY_TOKEN=test-resolved-token\n", encoding="utf-8")
            provider = Provider(settings=copy.deepcopy(SETTINGS))
            provider.initialize("sess-1", hermes_home=home, agent_context="primary")
            self.assertTrue(provider.is_available(), provider.unavailable_reason())
            headers = provider._client._transport._headers
            self.assertEqual(headers.get("Authorization"), "Bearer test-resolved-token")
            self.assertNotIn("${", headers.get("Authorization", ""))

    def test_missing_config_fails_closed(self):
        with tempfile.TemporaryDirectory() as home:
            Path(home, "config.yaml").write_text("memory:\n  provider: builtin\n", encoding="utf-8")
            provider = Provider(transport=FakeTransport())
            provider.initialize("sess-1", hermes_home=home)
            self.assertFalse(provider.is_available())
            self.assertTrue(provider.unavailable_reason())
            self.assertEqual(provider.prefetch("missing config question", session_id="sess-1"), "")


if __name__ == "__main__":
    unittest.main()
