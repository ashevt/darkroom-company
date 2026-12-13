"""Exercise native import and hire layout against a disposable stock npm server."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from invitation_smoke import check_invitation
from organization_smoke import main
from playwright.sync_api import expect, sync_playwright

from deploy.paperclip.company import NAMES, SKILLS, archive, files
from factory.paperclip import PaperclipClient
from factory.skill_pack import provision_skills
from specs.steps.hire_layout import CSS, EDGES, MEASURE


def check(root, url, _):
    config = dict(
        line.split("=", 1) for line in (root / "supervisor.env").read_text().splitlines()
    )
    api = PaperclipClient(url, config["PAPERCLIP_BOARD_TOKEN"])._request
    source = api("POST", "companies", {"name": "Workshop"})
    team = {"company_id": source["id"], "agents": {}}
    provision_skills(api, team)
    provision_skills(api, team)
    catalog = f"companies/{source['id']}/skills"
    design, = (s for s in api("GET", catalog) if s["slug"] == "frontend-design")
    license_file = api("GET", f"{catalog}/{design['id']}/files?path=LICENSE.txt")
    assert license_file["content"] == files()["skills/frontend-design/LICENSE.txt"]
    for adapter in ("claude_local", "codex_local"):
        package = files(adapter=adapter)
        preview = api("POST", "companies/import/preview", dict(
            source=dict(type="inline", files=package, expectedFileCount=len(package)),
            target=dict(mode="new_company"), collisionStrategy="skip",
        ))
        assert not preview["errors"] and not preview["envInputs"], preview["errors"]
        assert [a["adapterType"] for a in preview["manifest"]["agents"]] == [adapter] * 4
    target = "Example Studio"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        check_invitation(url, api, browser, source)
        page = browser.new_page(viewport={"width": 1440, "height": 820})
        page.route("**/*", lambda route: route.continue_()
                   if route.request.url.startswith(url + "/") else route.abort())
        response = page.context.request.post(
            url + "/api/auth/sign-in/email",
            headers={"Origin": url},
            data={"email": "supervisor@darkroom.invalid",
                  "password": (root / "operator-password").read_text()},
        )
        assert response.ok
        page.goto(url + "/" + source["issuePrefix"] + "/company/import")
        page.get_by_text("Local zip", exact=True).click()
        page.locator("input[type=file]").set_input_files({
            "name": "darkroom-team.zip", "mimeType": "application/zip", "buffer": archive()
        })
        page.get_by_placeholder("Imported Organization").fill(target)
        page.get_by_text("Preview import", exact=True).click()
        button = page.get_by_text(f"Import {len(package)} files", exact=True)
        expect(button).to_be_enabled(timeout=20000)
        expect(page.locator("label").filter(
            has_text="Start imported agents and routines paused"
        ).locator("input")).to_be_checked()
        assert page.locator("select").evaluate_all(
            "els => els.map(el => el.value)"
        )[-4:] == ["codex_local"] * 4
        button.click()
        page.wait_for_url("**/dashboard", timeout=60000)
        page.wait_for_load_state("domcontentloaded")
        company, = [c for c in api("GET", "companies") if c["name"] == target]
        assert company["requireBoardApprovalForNewAgents"]
        base = f"companies/{company['id']}/"
        agents = api("GET", base + "agents")
        print([(a["name"], a["status"], a["adapterType"]) for a in agents], flush=True)
        assert len(agents) == 4
        pm, = [a["id"] for a in agents if a["name"] == "PM"]
        for agent in agents:
            assert agent["status"] == "paused" and agent["adapterType"] == "codex_local"
            assert agent["reportsTo"] == (None if agent["id"] == pm else pm)
            hb = agent["runtimeConfig"]["heartbeat"]
            assert not hb["enabled"] and not hb["wakeOnDemand"]
            assert hb["maxConcurrentRuns"] == (2 if agent["name"] == "Developer" else 1)
            skills = api("GET", f"agents/{agent['id']}/skills")["desiredSkills"]
            assert {k.split("/")[-1] for k in skills if k.startswith("company/")} == set(
                SKILLS[next(key for key in NAMES if NAMES[key] == agent["name"])]
            )
        assert not api("GET", base + "heartbeat-runs")
        name = "ResearchEditor" * 4
        def hire_agent(label):
            return api("POST", base + "agent-hires", {
                "name": label, "role": "general", "reportsTo": pm,
                "adapterType": "codex_local", "adapterConfig": {},
                "runtimeConfig": {"heartbeat": {"enabled": False, "wakeOnDemand": False}},
            })

        hires = [hire_agent(label) for label in (name, "HR", "Research Editor")]
        page.emulate_media(color_scheme="dark")
        page.goto(url + "/" + company["issuePrefix"] + "/decisions")
        page.add_style_tag(path=CSS)
        inbox = page.locator(".coordinator-needs-you").first
        cards = inbox.locator("[data-attention-card]")
        expect(cards).to_have_count(3)
        expect(cards.first).to_be_visible()

        def assert_full_width():
            edges = inbox.evaluate(EDGES)
            assert edges["toolbar"] == edges["count"], edges
            # Paperclip measures the inner card inside a one-pixel focus ring.
            assert all(abs(a - b) <= 1 for a, b in zip(edges["toolbar"], edges["card"], strict=True)), edges

        for width in (2048, 1440, 1024, 390):
            page.set_viewport_size({"width": width, "height": 920})
            assert_full_width()
            if width == 2048 and os.getenv("DARKROOM_TEST_CAPTURE"):
                page.screenshot(path=os.environ["DARKROOM_TEST_CAPTURE"])
        page.set_viewport_size({"width": 2048, "height": 920})
        cards.filter(has_text=name).get_by_text("View configuration", exact=True).click()
        expect(page.locator('[data-artifact="approval"]:visible').first).to_be_visible()
        assert_full_width()
        for width in [1440, 1200, 1024, 820, 390, 320]:
            page.set_viewport_size({"width": width, "height": 720})
            panel = page.locator('[data-coordinator-review-panel][data-artifact="approval"]:visible')
            expect(panel.get_by_text(name, exact=True)).to_be_visible()
            info = panel.evaluate(MEASURE)
            assert info["fits"] and info["distinct"] and info["gap"] >= 8, (width, info)
        for hire in hires:
            assert api("GET", "approvals/" + hire["approval"]["id"])["status"] == "pending"
        # Use the server's own selector and synthetic, offline test credentials.
        pid_file, = root.rglob("postmaster.pid")
        subprocess.run([
            "node", Path(__file__).resolve().parent / "fixtures/paperclip_accounts.mjs",
            Path(sys.argv[1]).resolve(), pid_file, company["id"], *(a["id"] for a in agents),
        ], cwd=root, env={"PATH": os.environ["PATH"], "HOME": str(root), "PAPERCLIP_HOME": str(root),
                        "PAPERCLIP_TELEMETRY_DISABLED": "true"}, check=True)
        print("Native import, assignments, paused state and full-width inbox plus six approval widths passed.")


if __name__ == "__main__":
    main(check)
