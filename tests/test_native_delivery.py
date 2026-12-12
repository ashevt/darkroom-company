import sqlite3
import unittest
from unittest.mock import Mock, patch

from factory import native_delivery as native


class NativeDelivery(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE dr_calls(state TEXT,estimate INTEGER)")
        native.prepare(self.db)
        self.client = Mock()
        self.event = dict(
            runId="heartbeat",
            agentId="agent",
            actorType="system",
            action="cost.reported",
            entityId="receipt",
            details={"costStatus": "unpriced"},
        )

    def test_reconcile_once_and_only_matching_receipt(self):
        self.db.execute("INSERT INTO dr_calls VALUES ('settled',2000),('settled',1888)")
        native.record(self.db, "heartbeat", "company", "agent", 1)
        self.client._request.return_value = [dict(self.event, agentId="other")]
        native.reconcile_costs(self.db, self.client)
        self.assertEqual(self.client._request.call_count, 1)
        self.client._request.return_value = [self.event]
        native.reconcile_costs(self.db, self.client)
        native.reconcile_costs(self.db, self.client)
        self.assertEqual(self.client._request.call_count, 3)
        method, path, body = self.client._request.call_args.args
        self.assertEqual(
            (method, path),
            ("POST", "companies/company/accounting/events/receipt/adjustments"),
        )
        self.assertEqual(body["correctedCents"], "0.1888")

    def test_no_zero_for_unsettled(self):
        self.db.execute("INSERT INTO dr_calls VALUES ('pending',NULL)")
        native.record(self.db, "heartbeat", "company", "agent", 0)
        native.reconcile_costs(self.db, self.client)
        self.client._request.assert_not_called()

    @patch.object(native, "Engine")
    def test_scope_bound_to_actor_and_card(self, engine):
        state = dict(
            company_id="c",
            project_id="p",
            id="r",
            owner_id="owner",
            decisions=[dict(id="d", kind="scope", status="open")],
        )
        self.client.identity.return_value = {"userId": "board"}
        item = dict(
            status="accepted",
            resolvedByUserId="board",
            idempotencyKey="scope/d",
            id="answer",
        )
        self.client._request.return_value = [
            dict(item, resolvedByUserId="other"),
            dict(item, idempotencyKey="scope/other"),
        ]
        native.resolve_scope(self.db, self.client, {"id": "i"}, state)
        engine.return_value.answer.assert_not_called()
        self.client._request.return_value = [item]
        with self.assertRaises(PermissionError):
            native.resolve_scope(self.db, self.client, {"id": "i"}, state)
        engine.return_value.answer.assert_not_called()
        saved = dict(issueId="i", key="scope-d", documentId="doc", revisionId="rev")
        item["payload"] = {"target": saved}
        with patch.object(native.native_documents, "scope_target", return_value=saved):
            native.resolve_scope(self.db, self.client, {"id": "i"}, state)
        engine.return_value.answer.assert_called_once_with(
            "c", "p", "r", "d", "owner", "approve", "answer", ""
        )

    @patch.object(native, "Engine")
    @patch.object(native.native_documents, "scope_target")
    def test_changed_revision_cannot_approve(self, target, engine):
        state = dict(
            company_id="c",
            project_id="p",
            id="r",
            owner_id="owner",
            decisions=[dict(id="d", kind="scope", status="open")],
        )
        target.return_value = {"issueId": "i", "key": "scope-d", "revisionId": "new"}
        self.client.identity.return_value = {"userId": "board"}
        self.client._request.return_value = [
            dict(
                status="accepted",
                resolvedByUserId="board",
                idempotencyKey="scope/d",
                id="answer",
                payload={"target": dict(target.return_value, revisionId="old")},
            )
        ]
        with self.assertRaises(PermissionError):
            native.resolve_scope(self.db, self.client, {"id": "i"}, state)
        engine.return_value.answer.assert_not_called()

    def test_process_hire_saves_empty_bundle_once_and_preserves_edits(self):
        from factory.paperclip import install_role_guide

        entries = {}
        writes = []

        def request(method, path, body=None):
            if method == "PUT":
                self.assertIsNone(body["baseRevisionId"])
                writes.append(path)
                entries[body["path"]] = body["content"]
            elif path.endswith("/instructions-bundle"):
                return dict(mode=None, entryFile="AGENTS.md", files=list(entries))
            else:
                return dict(isEntryFile=True, content=entries["AGENTS.md"])

        self.client._request.side_effect = request
        install_role_guide(self.client, "pm-id", "pm", "Verify scope")
        self.assertIn("roles/pm.md", entries["AGENTS.md"])
        entries["AGENTS.md"] = "Owner's customized description"
        install_role_guide(self.client, "pm-id", "pm", "Verify scope")
        self.assertEqual(writes, ["agents/pm-id/instructions-bundle/file"])
        self.assertEqual(entries["AGENTS.md"], "Owner's customized description")
