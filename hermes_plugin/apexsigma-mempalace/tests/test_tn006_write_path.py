"""AT-09..AT-11: approved-event write receipts, scope-safe dedup, retry and queue."""

from __future__ import annotations

import copy
import hashlib
import json
import unittest

from _support import CANONICAL_HUB_SERVER_ID, make_provider, schemas

TYR = "hermes-memory-tyr"
WOLF = "hermes-memory-erotes-wolf"


def write_settings(wing=TYR, *, max_pending=32):
    return {
        "profile": "tyr",
        "wing": wing,
        "allowed_read_wings": [wing, "hermes-memory-shared"],
        "write_mode": "approved_events",
        "prefetch": {"max_results": 3, "max_chars": 1500, "timeout_ms": 2000},
        "write_queue": {"max_pending": max_pending},
    }


def event(event_id, content, source="owner-approved", **extra):
    return {"event_id": event_id, "content": content, "source": source, **extra}


class FakeHubTransport:
    """Stateful fake of the Hub tools called through Gateway serve."""

    def __init__(self):
        self.drawers = {}
        self.calls = []
        self.fail_content = set()
        self.timeout_before_commit = set()
        self.timeout_after_commit = set()
        self.wrong_wing_get = set()

    @staticmethod
    def _drawer_id(wing, room, content):
        digest = hashlib.sha256(f"{wing}|{room}|{content}".encode()).hexdigest()[:16]
        return f"drawer_{wing}_{room}_{digest}"

    def call(self, tool_name, arguments, timeout_s):
        self.calls.append((tool_name, copy.deepcopy(arguments), timeout_s))
        if tool_name != "serve":
            raise AssertionError(f"non-serve gateway tool: {tool_name}")
        target = arguments["tool_name"]
        payload = self._handle(target, arguments["params"])
        return {
            "success": True,
            "tool_name": target,
            "server": CANONICAL_HUB_SERVER_ID,
            "result": {
                "is_error": False,
                "content": [{"type": "text", "text": json.dumps(payload)}],
            },
        }

    def tools_called(self):
        return [arguments["tool_name"] for _, arguments, _ in self.calls]

    def add_calls(self):
        return [a for _, a, _ in self.calls if a["tool_name"] == "mempalace_add_drawer"]

    def _handle(self, target, params):
        if target == "mempalace_add_drawer":
            wing, room = params["wing"], params["room"]
            content = params["content"]
            if content in self.fail_content:
                return {"success": False, "error": "injected item failure"}
            if content in self.timeout_before_commit:
                self.timeout_before_commit.discard(content)
                raise TimeoutError("injected timeout before commit")
            drawer_id = self._drawer_id(wing, room, content)
            if drawer_id in self.drawers:
                return {"success": True, "reason": "already_exists", "drawer_id": drawer_id}
            self.drawers[drawer_id] = {
                "wing": wing,
                "room": room,
                "content": content,
                "source_file": params.get("source_file", ""),
            }
            if content in self.timeout_after_commit:
                self.timeout_after_commit.discard(content)
                raise TimeoutError("injected timeout after commit")
            return {"success": True, "drawer_id": drawer_id, "wing": wing, "room": room}
        if target == "mempalace_get_drawer":
            drawer_id = params["drawer_id"]
            record = self.drawers.get(drawer_id)
            if not record:
                return {"error": f"Drawer not found: {drawer_id}"}
            wing = WOLF if drawer_id in self.wrong_wing_get else record["wing"]
            return {
                "drawer_id": drawer_id,
                "content": record["content"],
                "wing": wing,
                "room": record["room"],
                "metadata": {"wing": wing, "source_file": record["source_file"]},
            }
        if target == "mempalace_search":
            wing = params.get("wing")
            source = params.get("source_file")
            rows = []
            for drawer_id, record in self.drawers.items():
                if wing and record["wing"] != wing:
                    continue
                if source and record["source_file"] != source:
                    continue
                rows.append(
                    {
                        "id": drawer_id,
                        "wing": record["wing"],
                        "room": record["room"],
                        "text": record["content"],
                        "source_file": record["source_file"],
                    }
                )
            return {"results": rows[: params.get("limit", 5)]}
        if target == "mempalace_delete_drawer":
            drawer_id = params["drawer_id"]
            if drawer_id not in self.drawers:
                return {"success": False, "error": f"Drawer not found: {drawer_id}"}
            del self.drawers[drawer_id]
            return {"success": True, "drawer_id": drawer_id}
        raise AssertionError(f"unexpected Hub tool {target}")


class SettingsWriteModeTests(unittest.TestCase):
    def test_approved_events_requires_own_wing(self):
        parsed = schemas.parse_settings(write_settings())
        self.assertEqual(parsed.write_mode, "approved_events")
        self.assertEqual(parsed.write_queue_max, 32)
        with self.assertRaises(schemas.SettingsError):
            schemas.parse_settings(write_settings(wing=""))
        with self.assertRaises(schemas.SettingsError):
            schemas.parse_settings(write_settings(wing="hermes-memory-shared"))


class AT09WriteReceiptTests(unittest.TestCase):
    def test_added_only_after_readback_and_failed_item_stays_error(self):
        hub = FakeHubTransport()
        hub.fail_content.add("SECOND item that the Hub rejects")
        provider = make_provider(hub, settings=write_settings())
        receipt = provider.submit_approved_events(
            [
                event("e1", "FIRST approved memory"),
                event("e2", "SECOND item that the Hub rejects"),
                event("e3", "THIRD approved memory"),
            ]
        )
        self.assertEqual([r["event_id"] for r in receipt["added"]], ["e1", "e3"])
        self.assertEqual([r["event_id"] for r in receipt["errors"]], ["e2"])
        self.assertEqual(receipt["errors"][0]["status"], "failed")
        self.assertEqual(receipt["duplicates"], [])
        self.assertEqual(receipt["pending"], [])
        self.assertEqual(len(hub.drawers), 2)
        self.assertTrue(all(r.get("drawer_id") for r in receipt["added"]))
        tools = hub.tools_called()
        self.assertEqual(tools.count("mempalace_add_drawer"), 3)
        self.assertEqual(tools.count("mempalace_get_drawer"), 2)
        self.assertNotIn("mempalace_checkpoint", tools)

    def test_readback_under_wrong_wing_is_not_reported_stored(self):
        hub = FakeHubTransport()
        provider = make_provider(hub, settings=write_settings())
        hub.wrong_wing_get.add(FakeHubTransport._drawer_id(TYR, "approved-events", "SCOPED fact"))
        receipt = provider.submit_approved_events([event("e1", "SCOPED fact")])
        self.assertEqual(receipt["added"], [])
        self.assertEqual(receipt["errors"][0]["event_id"], "e1")
        self.assertEqual(receipt["errors"][0]["error"], "readback_mismatch")

    def test_credential_like_content_is_rejected_without_leaving_provider(self):
        hub = FakeHubTransport()
        provider = make_provider(hub, settings=write_settings())
        receipt = provider.submit_approved_events([event("e1", "password=supersecretvalue")])
        self.assertEqual(receipt["added"], [])
        self.assertEqual(receipt["errors"][0]["error"], "content rejected: credential-like value")
        self.assertNotIn("supersecretvalue", json.dumps(receipt))
        self.assertEqual(hub.calls, [])


class AT10DuplicateScopeTests(unittest.TestCase):
    def test_same_content_in_two_scopes_is_added_in_both(self):
        hub = FakeHubTransport()
        tyr = make_provider(hub, settings=write_settings(TYR))
        wolf_settings = write_settings(WOLF)
        wolf_settings["profile"] = "erotes-wolf"
        wolf = make_provider(hub, settings=wolf_settings)
        content = "SHARED-CONTENT legitimate in each wing"
        first = tyr.submit_approved_events([event("tyr-e1", content)])
        second = wolf.submit_approved_events([event("wolf-e1", content)])
        self.assertEqual([r["event_id"] for r in first["added"]], ["tyr-e1"])
        self.assertEqual([r["event_id"] for r in second["added"]], ["wolf-e1"])
        self.assertEqual(len(hub.drawers), 2)
        self.assertEqual({d["wing"] for d in hub.drawers.values()}, {TYR, WOLF})
        self.assertNotIn("mempalace_checkpoint", hub.tools_called())

    def test_duplicate_within_scope_is_idempotent(self):
        hub = FakeHubTransport()
        provider = make_provider(hub, settings=write_settings())
        provider.submit_approved_events([event("e1", "SAME SCOPED fact")])
        receipt = provider.submit_approved_events([event("e2", "SAME SCOPED fact")])
        self.assertEqual([r["event_id"] for r in receipt["duplicates"]], ["e2"])
        self.assertEqual(receipt["duplicates"][0]["reason"], "already_exists")
        self.assertEqual(len(hub.drawers), 1)

    def test_same_event_id_is_idempotent_and_conflicting_content_fails(self):
        hub = FakeHubTransport()
        provider = make_provider(hub, settings=write_settings())
        provider.submit_approved_events([event("e1", "ORIGINAL fact")])
        adds_before = len(hub.add_calls())
        receipt = provider.submit_approved_events([event("e1", "ORIGINAL fact")])
        self.assertEqual(receipt["duplicates"][0]["event_id"], "e1")
        self.assertEqual(receipt["duplicates"][0]["reason"], "event_id_already_stored")
        self.assertEqual(len(hub.add_calls()), adds_before)
        conflict = provider.submit_approved_events([event("e1", "DIFFERENT fact")])
        self.assertTrue(
            any(
                e["event_id"] == "e1" and e["error"] == "event_id_content_conflict"
                for e in conflict["errors"]
            )
        )
        self.assertEqual(len(hub.drawers), 1)


class AT11RetryQueueTests(unittest.TestCase):
    def test_timeout_after_possible_commit_reconciles_without_duplicate(self):
        hub = FakeHubTransport()
        hub.timeout_after_commit.add("COMMITTED before timeout")
        provider = make_provider(hub, settings=write_settings())
        receipt = provider.submit_approved_events([event("e1", "COMMITTED before timeout")])
        self.assertEqual(receipt["added"], [])
        self.assertEqual(receipt["pending"][0]["event_id"], "e1")
        self.assertEqual(receipt["pending"][0]["reason"], "timeout_unknown")
        self.assertEqual(len(hub.drawers), 1)
        reconciled = provider.process_pending_writes()
        self.assertEqual([r["event_id"] for r in reconciled["added"]], ["e1"])
        self.assertEqual(reconciled["added"][0]["reconciled"], "readback_after_timeout")
        self.assertEqual(reconciled["pending"], [])
        self.assertEqual(len(hub.drawers), 1)
        self.assertEqual(len(hub.add_calls()), 1)
        self.assertEqual(provider.stats().get("write_reconciled"), 1)

    def test_timeout_before_commit_retries_same_idempotent_item(self):
        hub = FakeHubTransport()
        hub.timeout_before_commit.add("NOT committed before timeout")
        provider = make_provider(hub, settings=write_settings())
        first = provider.submit_approved_events([event("e1", "NOT committed before timeout")])
        self.assertEqual(first["pending"][0]["reason"], "timeout_unknown")
        self.assertEqual(len(hub.drawers), 0)
        second = provider.process_pending_writes()
        self.assertEqual([r["event_id"] for r in second["added"]], ["e1"])
        self.assertEqual(second["added"][0]["reconciled"], "retried_after_timeout")
        self.assertEqual(len(hub.drawers), 1)
        self.assertEqual(len(hub.add_calls()), 2)

    def test_queue_saturation_rejects_with_visible_pending_state(self):
        hub = FakeHubTransport()
        provider = make_provider(hub, settings=write_settings(max_pending=1))
        first = provider.enqueue_approved_event(event("e1", "QUEUED fact"))
        second = provider.enqueue_approved_event(event("e2", "OVERFLOW fact"))
        self.assertEqual(first["status"], "pending")
        self.assertEqual(second["status"], "pending")
        self.assertEqual(second["error"], "queue_full")
        self.assertEqual(hub.calls, [])
        pending_ids = {item["event_id"] for item in provider.pending_writes()}
        self.assertEqual(pending_ids, {"e1", "e2"})
        self.assertEqual(provider.write_receipt()["added"], [])
        processed = provider.process_pending_writes()
        self.assertEqual([r["event_id"] for r in processed["added"]], ["e1"])
        self.assertEqual([r["event_id"] for r in processed["pending"]], ["e2"])
        self.assertEqual(len(hub.drawers), 1)
        retried = provider.enqueue_approved_event(event("e2", "OVERFLOW fact"))
        self.assertEqual(retried["status"], "pending")
        final = provider.process_pending_writes()
        self.assertEqual({r["event_id"] for r in final["added"]}, {"e1", "e2"})
        self.assertEqual(len(hub.drawers), 2)


class DeletionSupersessionTests(unittest.TestCase):
    def test_delete_refuses_cross_scope_record(self):
        hub = FakeHubTransport()
        provider = make_provider(hub, settings=write_settings())
        receipt = provider.submit_approved_events([event("e1", "DELETE guarded fact")])
        drawer_id = receipt["added"][0]["drawer_id"]
        hub.wrong_wing_get.add(drawer_id)
        result = provider.delete_approved_event("e1")
        self.assertEqual(result["deleted"], [])
        self.assertEqual(result["errors"][0]["error"], "cross_scope_delete_refused")
        self.assertIn(drawer_id, hub.drawers)

    def test_delete_own_stored_event(self):
        hub = FakeHubTransport()
        provider = make_provider(hub, settings=write_settings())
        receipt = provider.submit_approved_events([event("e1", "DELETE own fact")])
        drawer_id = receipt["added"][0]["drawer_id"]
        result = provider.delete_approved_event("e1")
        self.assertEqual(result["deleted"][0]["event_id"], "e1")
        self.assertEqual(result["deleted"][0]["drawer_id"], drawer_id)
        self.assertEqual(hub.drawers, {})

    def test_supersession_and_correction_replace_only_same_scope_record(self):
        hub = FakeHubTransport()
        provider = make_provider(hub, settings=write_settings())
        first = provider.submit_approved_events([event("e1", "ORIGINAL guidance")])
        old_drawer = first["added"][0]["drawer_id"]
        second = provider.submit_approved_events(
            [event("e2", "CORRECTED guidance", supersedes="e1")]
        )
        self.assertEqual([r["event_id"] for r in second["added"]], ["e2"])
        self.assertNotIn(old_drawer, hub.drawers)
        self.assertEqual(len(hub.drawers), 1)
        current_drawer = second["added"][0]["drawer_id"]
        corrected = provider.submit_approved_events([event("e3", "CORRECTED again", corrects="e2")])
        self.assertEqual([r["event_id"] for r in corrected["added"]], ["e3"])
        self.assertNotIn(current_drawer, hub.drawers)
        self.assertEqual(len(hub.drawers), 1)

    def test_cross_scope_supersession_is_refused_before_write(self):
        hub = FakeHubTransport()
        provider = make_provider(hub, settings=write_settings())
        first = provider.submit_approved_events([event("e1", "GUARDED prior fact")])
        drawer_id = first["added"][0]["drawer_id"]
        hub.wrong_wing_get.add(drawer_id)
        adds_before = len(hub.add_calls())
        result = provider.submit_approved_events([event("e2", "REPLACEMENT fact", supersedes="e1")])
        self.assertTrue(
            any(
                e["event_id"] == "e2" and e["error"] == "cross_scope_supersede_refused"
                for e in result["errors"]
            )
        )
        self.assertEqual(len(hub.add_calls()), adds_before)
        self.assertIn(drawer_id, hub.drawers)


if __name__ == "__main__":
    unittest.main()
