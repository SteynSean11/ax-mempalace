"""AT-04: default-deny wing scope validation."""

from __future__ import annotations

import copy
import unittest

from _support import (
    SETTINGS,
    FakeTransport,
    Provider,
    envelope,
    make_provider,
    recall,
    row,
    schemas,
)


def _with(**overrides):
    settings = copy.deepcopy(SETTINGS)
    settings.update(overrides)
    return settings


class SettingsValidationTests(unittest.TestCase):
    def test_approved_settings_parse(self):
        parsed = schemas.parse_settings(SETTINGS)
        self.assertEqual(parsed.allowed_read_wings, ("hermes-memory-tyr", "hermes-memory-shared"))
        self.assertEqual(parsed.write_mode, "off")
        self.assertEqual(parsed.max_results, 3)
        self.assertEqual(parsed.max_chars, 1500)
        self.assertEqual(parsed.timeout_ms, 2000)

    def test_all_four_approved_wings_are_allowed(self):
        settings = _with(allowed_read_wings=list(schemas.APPROVED_WINGS))
        self.assertEqual(len(schemas.parse_settings(settings).allowed_read_wings), 4)

    def test_defaults_are_applied(self):
        settings = _with()
        del settings["prefetch"]
        parsed = schemas.parse_settings(settings)
        self.assertEqual((parsed.max_results, parsed.max_chars, parsed.timeout_ms), (3, 1500, 2000))

    def test_yaml_bare_off_boolean_is_accepted_as_off(self):
        parsed = schemas.parse_settings(_with(write_mode=False))
        self.assertEqual(parsed.write_mode, "off")
        with self.assertRaises(schemas.SettingsError):
            schemas.parse_settings(_with(write_mode=True))

    def test_invalid_scope_values_fail_closed(self):
        cases = [
            _with(allowed_read_wings=[]),
            _with(allowed_read_wings="hermes-memory-tyr"),
            _with(allowed_read_wings=["*"]),
            _with(allowed_read_wings=["hermes-memory-*"]),
            _with(allowed_read_wings=["hermes-memory-tyr", "hermes-memory-tyr"]),
            _with(allowed_read_wings=["wing_hermes-tyr"]),
            _with(allowed_read_wings=["wing_hermes-erotes-wolf"]),
            _with(allowed_read_wings=["hermes-memory-vida"]),
            _with(allowed_read_wings=["hermes-memory-mercator"]),
            _with(allowed_read_wings=["hermes-memory-tyr\nhermes-memory-shared"]),
            _with(allowed_read_wings=[" " + "hermes-memory-tyr"]),
            _with(allowed_read_wings=["x" * 100]),
            _with(allowed_read_wings=[42]),
            _with(wing="wing_hermes-tyr"),
            _with(write_mode="on"),
            _with(write_mode="read_only"),
            _with(prefetch={"max_results": 4}),
            _with(prefetch={"max_results": 0}),
            _with(prefetch={"max_results": "3"}),
            _with(prefetch={"max_chars": 1501}),
            _with(prefetch={"timeout_ms": 8001}),
            _with(prefetch={"max_results": True}),
            _with(allowed_models=[""]),
            _with(allowed_models="claude-*"),
            _with(profile=123),
        ]
        for settings in cases:
            with self.subTest(settings=settings):
                with self.assertRaises(schemas.SettingsError):
                    schemas.parse_settings(settings)

    def test_non_mapping_settings_fail(self):
        for raw in (None, [], "x"):
            with self.subTest(raw=raw):
                with self.assertRaises(schemas.SettingsError):
                    schemas.parse_settings(raw)


class RequestScopeTests(unittest.TestCase):
    def test_provider_only_queries_allowlisted_wings(self):
        settings = _with(allowed_read_wings=["hermes-memory-tyr"])
        transport = FakeTransport(
            envelope([row("hermes-memory-tyr", "own wing only", row_id="d1")])
        )
        provider = make_provider(transport, settings=settings)
        context = recall(provider, "what is in scope", session_id="sess-1")
        self.assertIn("own wing only", context)
        self.assertEqual(len(transport.calls), 1)
        self.assertEqual(transport.calls[0][1]["params"]["wing"], "hermes-memory-tyr")

    def test_denied_row_never_surfaced_even_from_allowed_wing(self):
        marker = "WRONG-SCOPE-SENTINEL"
        transport = FakeTransport(
            envelope([row("hermes-memory-erotes-wolf", marker, row_id="bad")]),
            envelope([row("hermes-memory-erotes-wolf", marker, row_id="bad2")]),
        )
        provider = make_provider(transport)
        self.assertEqual(recall(provider, "leak attempt question", session_id="sess-1"), "")
        self.assertEqual(provider.stats().get("discarded_wrong_wing"), 2)

    def test_unavailable_when_scope_denied(self):
        transport = FakeTransport()
        provider = Provider(
            settings=_with(allowed_read_wings=["hermes-memory-vida"]), transport=transport
        )
        self.assertFalse(provider.is_available())
        self.assertTrue(provider.unavailable_reason())
        self.assertEqual(recall(provider, "should not recall", session_id="sess-1"), "")
        self.assertEqual(transport.calls, [])


if __name__ == "__main__":
    unittest.main()
