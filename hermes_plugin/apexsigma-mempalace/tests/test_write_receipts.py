"""AT-07: no write tools, no write lifecycle actions, no direct storage route."""

from __future__ import annotations

import json
import re
import unittest

from _support import (
    PLUGIN_DIR,
    FakeTransport,
    Provider,
    envelope,
    make_provider,
    recall,
    package,
    row,
)

SOURCE_FILES = ("__init__.py", "provider.py", "gateway.py", "schemas.py")
FORBIDDEN_TOKENS = (
    "mempalace_add_drawer",
    "mempalace_checkpoint",
    "mempalace_diary_write",
    "mempalace_diary_read",
    "mempalace_forget",
    "mempalace_delete",
    "8771",  # Hub endpoint
    "chromadb",
    "psycopg",
    "pgvector",
    "subprocess",
    "sqlite",
)


class WriteFreeProofTests(unittest.TestCase):
    def test_no_tool_schemas_are_exposed(self):
        provider = make_provider(FakeTransport())
        self.assertEqual(provider.get_tool_schemas(), [])

    def test_tool_call_dispatch_refuses_and_never_touches_gateway(self):
        transport = FakeTransport()
        provider = make_provider(transport)
        for name in ("mempalace_add_drawer", "mempalace_checkpoint", "mempalace_diary_write"):
            with self.subTest(tool=name):
                result = json.loads(provider.handle_tool_call(name, {"content": "x"}))
                self.assertIn("error", result)
        self.assertEqual(transport.calls, [])

    def test_lifecycle_write_hooks_are_noops(self):
        transport = FakeTransport()
        provider = make_provider(transport)
        provider.queue_prefetch("prewarm question", session_id="sess-1")
        provider.sync_turn("user text", "assistant text", session_id="sess-1")
        provider.on_memory_write("add", "memory", "some native memory")
        provider.on_session_end([{"role": "user", "content": "bye"}])
        self.assertEqual(provider.on_pre_compress([{"role": "user", "content": "x"}]), "")
        self.assertEqual(provider.system_prompt_block(), "")
        self.assertEqual(provider.backup_paths(), [])
        self.assertEqual(transport.calls, [])

    def test_only_serve_search_reaches_gateway_over_full_lifecycle(self):
        transport = FakeTransport(
            envelope([row("hermes-memory-tyr", "recalled fact", row_id="d1")]),
            envelope([]),
        )
        provider = make_provider(transport)
        provider.queue_prefetch("prewarm question", session_id="sess-1")
        provider.sync_turn("user text", "assistant text", session_id="sess-1")
        provider.on_memory_write("add", "memory", "native note")
        recall(provider, "full lifecycle question", session_id="sess-1")
        provider.on_session_end([{"role": "user", "content": "end"}])
        provider.shutdown()
        self.assertEqual(len(transport.calls), 2)
        for tool_name, arguments, _ in transport.calls:
            self.assertEqual(tool_name, "serve")
            self.assertEqual(arguments["tool_name"], "mempalace_search")

    def test_source_has_no_write_tools_or_direct_storage_route(self):
        for name in SOURCE_FILES:
            text = (PLUGIN_DIR / name).read_text(encoding="utf-8")
            lowered = text.lower()
            for token in FORBIDDEN_TOKENS:
                with self.subTest(file=name, token=token):
                    self.assertNotIn(token, lowered)

    def test_source_has_no_write_mode_or_mutation_tool_branch(self):
        provider_text = (PLUGIN_DIR / "provider.py").read_text(encoding="utf-8")
        self.assertIsNone(
            re.search(r"mempalace_[a-z_]*write|add_drawer|checkpoint\(", provider_text)
        )
        gateway_text = (PLUGIN_DIR / "gateway.py").read_text(encoding="utf-8")
        self.assertIn('SERVE_TOOL = "serve"', gateway_text)
        self.assertIn('SEARCH_TOOL = "mempalace_search"', gateway_text)

    def test_register_returns_read_only_provider_instances(self):
        captured = []

        class Ctx:
            def register_memory_provider(self, provider):
                captured.append(provider)

            def register_middleware(self, kind, callback):
                assert kind == "llm_request" and callback == captured[-1].inject_request

        package.register(Ctx())
        package.register(Ctx())
        self.assertEqual(len(captured), 2)
        self.assertIsNot(captured[0], captured[1])
        for provider in captured:
            self.assertIsInstance(provider, Provider)
            self.assertEqual(provider.name, "apexsigma-mempalace")
            self.assertEqual(provider.get_tool_schemas(), [])

    def test_shared_state_is_not_module_level(self):
        first = make_provider(
            FakeTransport(envelope([row("hermes-memory-tyr", "one", row_id="d1")]), envelope([]))
        )
        second = make_provider(
            FakeTransport(envelope([row("hermes-memory-tyr", "two", row_id="d1")]), envelope([]))
        )
        self.assertIn("one", recall(first, "shared state question", session_id="sess-1"))
        self.assertIn("two", recall(second, "shared state question", session_id="sess-1"))
        first.shutdown()
        self.assertIn("two", recall(second, "shared state question", session_id="sess-1"))


if __name__ == "__main__":
    unittest.main()
