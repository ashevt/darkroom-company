"""Browser acceptance against the real HTTP app; optional Playwright and Chromium."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None

from factory import access
from factory.agreements import prior_agreements
from factory.db import connect, initialize, write
from factory.engine import Engine
from factory.identity import create_ticket, invited_person
from factory.provision import Provisioner


@unittest.skipUnless(
    sync_playwright and shutil.which("chromium"), "Requires Playwright and Chromium"
)
class FactoryBrowser(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.origin = f"http://127.0.0.1:{port}"
        # An isolated database and web process; no worker or external account is started.
        self.enterContext(
            patch.dict(
                os.environ, {"DARKROOM_DATA": directory, "DARKROOM_ORIGIN": self.origin}
            )
        )
        initialize()
        self.db = connect()
        self.addCleanup(self.db.close)
        with write(self.db):
            self.owner = invited_person(
                self.db, "founder@example.test", "Founder", owner=True
            )
        web = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "factory.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
                "--log-level",
                "error",
            ],
            cwd=Path(__file__).resolve().parents[1],
        )

        def stop_web():
            web.terminate()
            web.wait(timeout=10)

        self.addCleanup(stop_web)
        for _ in range(100):
            try:
                with urlopen(self.origin + "/api/session", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(0.05)
        else:
            self.fail("Local factory did not start")
        pw = self.enterContext(sync_playwright())
        self.browser = pw.chromium.launch(
            executable_path=shutil.which("chromium"),
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        self.addCleanup(self.browser.close)

    def signed_in(self, address, mobile=False):
        viewport = (
            {"width": 375, "height": 812} if mobile else {"width": 1280, "height": 860}
        )
        page = self.browser.new_page(viewport=viewport)
        page.set_default_timeout(6000)
        page.goto(self.origin + "/#ticket=" + create_ticket(self.db, address))
        expect(page.locator(".side-email")).to_contain_text(address)
        self.assertNotIn("ticket=", page.url)
        return page

    @staticmethod
    def save(page):
        page.locator("dialog [type=submit]").click()
        expect(page.locator("dialog")).to_be_hidden()

    @staticmethod
    def go(page, label):
        if page.get_by_role("button", name="Toggle menu").is_visible():
            page.get_by_role("button", name="Toggle menu").click()
        page.get_by_role("navigation").get_by_role(
            "link", name=label, exact=False
        ).first.click()

    def test_founder_creates_and_approves_scope_on_mobile(self):
        page = self.signed_in(self.owner["email"], mobile=True)
        page.get_by_role("button", name="Create company").click()
        page.locator("dialog [name=name]").fill("Tax team")
        self.save(page)
        page.get_by_role("button", name="Create project").click()
        page.locator("dialog [name=name]").fill("Sandbox")
        self.save(page)
        page.get_by_role("button", name="New initiative").click()
        page.locator("dialog [name=title]").fill("Field correction")
        page.locator("dialog [name=request]").fill(
            "I can correct a field after uploading my test form."
        )
        page.get_by_role("button", name="Save draft").click()
        expect(page.get_by_role("heading", name="Your private drafts")).to_be_visible()
        company, project = page.url.split("#/")[1].split("/")[:2]
        engine = Engine(self.db)
        self.assertEqual(engine.runs(company, project), [])
        self.assertEqual(engine.budget(company, project)["reserved_usd"], "0.000000")
        page.get_by_role("button", name="Review and launch").click()
        self.save(page)
        expect(page.get_by_role("heading", name="Field correction")).to_be_visible()
        company, project, _, run = page.url.split("#/")[1].split("/")
        page.get_by_role("button", name="Add transcript").click()
        page.locator("dialog [name=title]").fill("Form fixture kickoff")
        page.locator("dialog [name=text]").fill(
            "The tester corrects the saved total from 7 to 9."
        )
        self.save(page)
        expect(page.get_by_role("heading", name="Form fixture kickoff")).to_be_visible()
        href = page.get_by_role("link", name="Source revision").get_attribute("href")
        self.assertIn("/api/projects/" + project + "/knowledge/sources/", href)
        original = page.request.get(href)
        self.assertEqual(original.status, 200)
        self.assertIn("7 to 9", original.text())

        def finish(action, data):
            claim = engine.claim(company, project, run, "fixture-worker")
            engine.finish(company, project, run, claim["token"], action, data)

        finish(
            "propose",
            {
                "user": "Test founder",
                "outcome": "Correct a captured total",
                "conditions": "Use the test form",
                "exclusions": "No real tax filing",
                "example": "Change 7 to 9",
            },
        )
        self.go(page, "Decisions")
        page.get_by_role("button", name="Cite source").click()
        source = page.locator(
            "dialog select option:not([disabled])"
        ).first.get_attribute("value")
        page.locator("dialog select").select_option(source)
        self.save(page)
        page.get_by_role("button", name="Review decision").click()
        expect(
            page.locator("dialog").get_by_role("link", name="Form fixture kickoff")
        ).to_have_attribute("href", href)
        expect(page.locator("dialog")).to_contain_text("Change 7 to 9")
        page.locator("dialog [name=option]").select_option("approve")
        self.save(page)
        expect(page.get_by_role("heading", name="No open decisions")).to_be_visible()
        revision = "a" * 40
        preview = "https://prototype.example.test/"
        finish(
            "submit",
            {
                "revision": revision,
                "preview_url": preview,
                "summary": "Added editing",
                "review_ref": revision,
            },
        )
        finish(
            "review",
            {"revision": revision, "evidence": "Checked the input", "approved": True},
        )
        finish(
            "accept",
            {
                "revision": revision,
                "preview_url": preview,
                "observed": "The field changed to 9",
            },
        )
        self.go(page, "Initiatives")
        page.get_by_role("link", name="Field correction", exact=False).click()
        expect(page.get_by_role("heading", name="Delivery result")).to_be_visible()
        expect(page.get_by_role("link", name="Open preview")).to_have_attribute(
            "href", preview
        )
        expect(page.locator("#main")).to_contain_text("The field changed to 9")
        self.assertTrue(
            page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        )

        original = engine.get(company, project, run)
        old = original["decision_id"]
        self.go(page, "Initiatives")
        page.get_by_role("button", name="New initiative").click()
        page.locator("dialog [name=title]").fill("Export the corrected total")
        page.locator("dialog [name=request]").fill(
            "Export the corrected total to a spreadsheet"
        )
        self.save(page)
        expect(
            page.get_by_role("heading", name="Export the corrected total")
        ).to_be_visible()
        run = page.url.split("/")[-1]
        matches = prior_agreements(
            self.db, company, project, run, "Export the corrected total"
        )
        self.assertEqual([row["id"] for row in matches], [old])
        finish(
            "propose",
            {
                "user": "Tester",
                "outcome": "Export a corrected total",
                "conditions": "Use test form",
                "exclusions": "Filing",
                "example": {
                    "given": "Amount 9",
                    "when": "Export",
                    "then": "Row contains 9",
                    "reference": "Test fixture",
                },
                "open_choice": "Choose the export format",
                "prior_agreements": matches,
            },
        )
        self.go(page, "Decisions")
        earlier = page.get_by_role(
            "link", name="Earlier agreement · Correct a captured total"
        )
        expect(earlier).to_be_visible()
        self.assertTrue(earlier.get_attribute("href").endswith("/" + old))
        earlier.click()
        expect(page.get_by_role("heading", name="Linked decision")).to_be_visible()
        expect(page.locator("#main")).to_contain_text("The field changed to 9")
        expect(page.locator("#main")).to_contain_text("Change 7 to 9")
        page.reload()
        expect(page.get_by_role("heading", name="Linked decision")).to_be_visible()
        self.assertTrue(page.url.endswith("/" + old))

    def test_invited_member_is_limited_to_assigned_project_and_source_audience(self):
        owner = self.owner["id"]
        company = access.add_company(self.db, owner, "Test company", "company")["id"]
        shared = access.add_project(
            self.db, company, owner, "Shared project", "shared"
        )["id"]
        other = access.add_project(
            self.db, company, owner, "Restricted project", "other"
        )["id"]
        email = "member@example.test"
        access.invite(self.db, shared, owner, email)
        founder = self.signed_in(self.owner["email"])
        self.go(founder, "Knowledge")
        founder.get_by_role("button", name="Add transcript").click()
        founder.locator("dialog [name=title]").fill("Founder-only note")
        founder.locator("dialog [name=text]").fill("Internal draft from the meeting")
        founder.locator("dialog [name=audience]").select_option("restricted")
        self.save(founder)
        expect(founder.get_by_role("heading", name="Founder-only note")).to_be_visible()
        protected_source = founder.get_by_role(
            "link", name="Source revision"
        ).get_attribute("href")
        member = self.signed_in(email)
        expect(member.get_by_role("heading", name="Shared project")).to_be_visible()
        self.go(member, "Knowledge")
        expect(member.locator("#main")).not_to_contain_text("Founder-only note")
        self.assertIn(member.request.get(protected_source).status, (403, 404))
        self.go(member, "Team")
        expect(
            member.get_by_role("button", name="Invite a collaborator")
        ).to_have_count(0)
        self.assertNotIn(
            "Restricted project",
            member.get_by_role("combobox", name="Project").inner_text(),
        )
        member.goto(f"{self.origin}/#/{company}/{other}/overview/")
        expect(
            member.get_by_role("heading", name="Could not open this workspace")
        ).to_be_visible()
        expect(member.locator("main")).not_to_contain_text("Restricted project")

    def test_project_owner_controls_roles_subtasks_and_finances(self):
        owner = self.owner["id"]
        company = access.add_company(self.db, owner, "QA company", "qa-company")["id"]
        project = access.add_project(
            self.db, company, owner, "QA project", "qa-project"
        )["id"]
        page = self.signed_in(self.owner["email"])

        def click(label):
            page.get_by_role("button", name=label, exact=True).click()

        def field(name, value):
            page.locator(f"dialog [name={name}]").fill(value)

        self.go(page, "Team")
        click("Add Marketing")
        self.save(page)
        expect(page.get_by_text("Research Editor", exact=True).first).to_be_visible()
        click("Propose agent")
        for name, value in {
            "name": "Technical writer",
            "purpose": "Explain changes",
            "instructions": "Read the approved specification and write an example.",
            "handoff": "Check every example against the release.",
        }.items():
            field(name, value)
        self.save(page)
        self.go(page, "Decisions")
        click("Review role")
        page.locator("dialog [name=answer]").select_option("approve")
        self.save(page)
        self.go(page, "Team")
        expect(page.locator("#main")).to_contain_text("Technical writer")
        self.go(page, "Budget")
        click("Set limit")
        field("amount_usd", "1.50")
        field("reason", "Limit the prototype budget")
        self.save(page)
        expect(page.locator("#main")).to_contain_text("$1.50")
        click("Reconcile")
        field("provider_project", "synthetic-billing")
        field("start", "2026-01-01")
        field("end", "2026-01-02")
        field("billed_usd", "0.12")
        self.save(page)
        expect(page.locator("#main")).to_contain_text("synthetic-billing")
        expect(page.locator("#main")).to_contain_text("Difference $0.12")
        self.go(page, "Initiatives")
        click("New initiative")
        field("title", "Prototype")
        field("request", "Document the agreed release.")
        self.save(page)
        click("Add subtask")
        field("title", "Review examples")
        page.locator("dialog [name=assignee]").select_option(owner)
        self.save(page)
        expect(page.locator("#main")).to_contain_text("Review examples")
        click("Run with subtasks")
        self.save(page)
        click("Mark complete")
        field("evidence", "The examples match the approved wording.")
        self.save(page)
        expect(page.locator("#main")).to_contain_text("Completed")
        current = {"revision": "a" * 40, "status": "ready", "environment": "production"}
        previous = {**current, "revision": "b" * 40}
        provider = Provisioner(self.db)
        provider._bind(company, project, "production", current)
        provider._bind(
            company,
            project,
            "release_history",
            {"entries": [current, previous, previous]},
        )
        self.go(page, "Resources")
        expect(page.get_by_role("button", name="Restore release")).to_have_count(1)
        click("Restore release")
        expect(page.locator("dialog")).to_contain_text(previous["revision"])
        page.get_by_role("button", name="Cancel", exact=True).click()
        click("Retire project")
        field("reason", "Test completed")
        expect(page.locator("dialog")).to_contain_text("continue to incur charges")
        self.save(page)
        expect(page.locator("#main")).to_contain_text("Retired")
        self.go(page, "Initiatives")
        expect(page.get_by_role("button", name="New initiative")).to_have_count(0)

    def test_company_grant_and_revocation_preserve_other_company(self):
        actor = self.owner["id"]
        first = access.add_company(self.db, actor, "Alpha", "a")["id"]
        second = access.add_company(self.db, actor, "Beta", "b")["id"]
        x = access.add_project(self.db, first, actor, "Alpha shared", "x")["id"]
        y = access.add_project(self.db, first, actor, "Alpha internal", "y")["id"]
        z = access.add_project(self.db, second, actor, "Beta shared", "z")["id"]
        email = "member@example.test"
        access.invite(self.db, x, actor, email)
        access.invite(self.db, z, actor, email)
        founder = self.signed_in(self.owner["email"])
        founder.goto(self.origin + f"/#/{first}/{x}/team/")
        member = self.signed_in(email)

        def read(pid):
            return member.request.get(
                self.origin + "/api/projects/" + pid + "/workspace"
            )

        self.assertEqual(read(x).status, 200)
        self.assertEqual(read(y).status, 404)
        self.assertEqual(read(z).status, 200)
        # A standalone ticket never creates a Paperclip session. The old
        # paired-session endpoint has been removed entirely.
        self.assertEqual(
            member.request.get(self.origin + "/auth/board-access").status, 404
        )
        self.assertFalse(
            any(c["name"].startswith("paperclip-") for c in member.context.cookies())
        )
        founder.get_by_role("button", name="Invite to company").click()
        founder.locator("dialog [name=email]").fill(email)
        self.save(founder)
        expect(
            founder.get_by_role("button", name="Remove from company")
        ).to_be_visible()
        founder.reload()
        self.assertEqual(read(y).status, 200)
        self.assertEqual(read(y).json()["company_members"], [])
        member.goto(self.origin + f"/#/{first}/{y}/team/")
        expect(member.locator("#main")).to_contain_text("Project team")
        expect(member.get_by_role("button", name="Invite to company")).to_have_count(0)
        founder.get_by_role("button", name="Remove from company").click()
        self.save(founder)
        self.assertEqual(read(x).status, 404)
        self.assertEqual(read(y).status, 404)
        self.assertEqual(read(z).status, 200)
        member.reload()
        expect(member.locator("body")).not_to_contain_text("Alpha internal")
        member.goto(self.origin + f"/#/{second}/{z}/overview/")
        expect(member.locator("#main")).to_contain_text("Beta shared")
