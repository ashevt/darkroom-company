"""Check the process-to-Paperclip boundary without a network or model key."""

import io
import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from factory import native_adapter, native_chat


class NativeChat(unittest.TestCase):
    def setUp(self):
        self.issue = dict(
            id=str(uuid4()),
            companyId="company",
            conversationUserId="human",
            conversationAgentId="pm",
            conversationSessionGeneration=0,
        )
        self.wake = dict(wakeCommentId="message", conversationSessionGeneration=0)
        self.question = dict(
            issueId=self.issue["id"],
            companyId="company",
            id="message",
            authorUserId="human",
            body="Hello!",
            origin="comment",
            createdAt="1",
        )

    def test_already_posted_reply_suppresses_another_publication(self):
        reply = dict(
            self.question,
            id="reply",
            createdAt="2",
            authorUserId=None,
            authorAgentId="pm",
            createdByRunId="original-run",
            body="Hi!",
        )
        self.assertEqual(
            native_chat.history([reply, self.question], self.issue, self.wake),
            ("message", []),
        )

    def test_unrelated_or_missing_human_message_cannot_be_replaced_with_latest(self):
        later = dict(self.question, id="next", createdAt="3")
        for change in (
            dict(authorUserId="someone-else"),
            dict(deletedAt="2"),
            dict(companyId="other"),
            dict(issueId="other"),
            dict(origin="fast_response"),
        ):
            with self.subTest(change=change), self.assertRaises(PermissionError):
                native_chat.history(
                    [dict(self.question, **change), later], self.issue, self.wake
                )

    def test_reset_invalidates_previous_turn(self):
        self.issue["conversationSessionGeneration"] = 1
        with self.assertRaises(PermissionError):
            native_chat.history([self.question], self.issue, self.wake)

    @patch.dict(os.environ, PAPERCLIP_API_KEY="run-token", PAPERCLIP_AGENT_ID="pm")
    @patch("factory.native_adapter.http.client.HTTPConnection")
    def test_only_a_matching_agent_receipt_confirms_publication(self, connection):
        api = connection.return_value
        reply = {"issue": self.issue["id"], "body": "Привет!"}
        for agent in ("pm", "different"):
            response = io.BytesIO(
                json.dumps(
                    dict(
                        authorAgentId=agent,
                        issueId=reply["issue"],
                        createdByRunId="run",
                    )
                ).encode()
            )
            response.status = 201
            api.getresponse.return_value = response
            if agent == "pm":
                native_adapter.publish("run", reply)
            else:
                with self.assertRaises(RuntimeError):
                    native_adapter.publish("run", reply)
            method, path, body, headers = api.request.call_args.args
            self.assertEqual(
                (method, path), ("POST", f"/api/issues/{reply['issue']}/comments")
            )
            self.assertEqual(json.loads(body), {"body": "Привет!"})
            self.assertEqual(headers["Authorization"], "Bearer run-token")
            self.assertEqual(headers["X-Paperclip-Run-Id"], "run")
