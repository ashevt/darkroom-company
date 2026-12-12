from . import given, then, when
from .access_steps import invite


def install_guides(w, current):
    from factory.knowledge import clause_files

    w.local_product()
    files = w.provision._template()
    for key, promise in (
        ("old", "Export an amount to legacy format A."),
        ("current", "Export a corrected amount to format B."),
    ):
        files.update(
            clause_files(
                key,
                promise,
                "founder-accepted",
                {
                    "given": "The corrected amount is 350.",
                    "when": "The founder exports.",
                    "then": promise,
                },
            )
        )
    files["docs/AGENTS.md"] = "# Export\n\n[Accepted export contract](clauses/" + current + ".md)\n"
    files["specs/AGENTS.md"] = "# Examples\n\nThe current clause links to its executable example.\n"
    base = w.product.head(w.repo, "main")
    w.contract_revision = w.product.change(
        w.repo, "main", base, files, "Record linked clauses", "seed-guides"
    )
    w.lookup_number = 0


def lookup(w):
    from factory.dispatch import tick

    from .pilot_steps import ScriptedModel

    class Observe(ScriptedModel):
        def ask(self, ctx, operation, instructions, data, schema):
            w.supplied = data["project"]
            return super().ask(ctx, operation, instructions, data, schema)

    w.provider_fixture = True
    w.lookup_number += 1
    user_request = "How do we export the corrected amount?"
    run = w.endpoint(
        "POST",
        "initiatives",
        data={"request": user_request, "request_key": "fresh-lookup-" + str(w.lookup_number)},
    )
    w.lookup_run = tick(w.db, w.a, w.x, run["id"], model_client=Observe())
    event = next(e for e in w.lookup_run["events"] if "role_context" in e["payload"])
    w.trace = event["payload"]["role_context"]
    assert w.trace["context_paths"] == list(w.supplied)


@given("a project has a current clause and a fresh agent has only the root guide and the assignment")
def current_guide(w):
    install_guides(w, "current")


@when("the agent looks up the promise and how to check it")
def current_lookup(w):
    lookup(w)


@then("it returns the current clause and scenario using the relevant branch")
def current_verified(w):
    assert w.trace["context_paths"] == [
        "AGENTS.md",
        "docs/AGENTS.md",
        "docs/clauses/current.md",
        "specs/current.feature",
    ]
    assert (
        "format B" in w.supplied["docs/clauses/current.md"]
        and "Then Export a corrected amount to format B." in w.supplied["specs/current.feature"]
    )
    assert w.trace["revision"] == w.contract_revision


@given(
    "a fresh agent previously retrieved an obsolete clause and the guide was corrected with the documentation"
)
def stale_route(w):
    install_guides(w, "old")
    lookup(w)
    assert (
        "docs/clauses/old.md" in w.trace["context_paths"]
        and "specs/old.feature" in w.trace["context_paths"]
    )
    w.original_lookup = w.lookup_run["id"]
    w.contract_revision = w.product.change(
        w.repo,
        "main",
        w.contract_revision,
        {
            "docs/AGENTS.md": "# Export\n\n[Current promise](clauses/current.md)\n",
            "docs/user-guide.md": "Use format B for the current export.",
        },
        "Correct the user guide and the nearest contract route",
        "correct-guide",
    )


@when("the lookup is repeated in a clean session")
def fresh_lookup(w):
    lookup(w)


@then("the agent cites the current revision and relevant scenario and the second result is recorded")
def retained_lookup(w):
    current_verified(w)
    assert w.original_lookup != w.lookup_run["id"]
    detail = w.endpoint("GET", "initiatives/" + w.lookup_run["id"])
    cited = next(
        e["payload"]["role_context"] for e in detail["events"] if "role_context" in e["payload"]
    )
    assert cited["revision"] == w.contract_revision and "specs/current.feature" in cited["context_paths"]
    assert "docs/clauses/old.md" not in cited["context_paths"]


@given(
    "capture already contains authorized source S at revision R with receipt date and verification status"
)
def accepted_source(w):
    w.local_product()
    w.payload = {
        "title": "December kickoff",
        "text": "Use a synthetic amount of 350.",
        "source_id": "source-S",
        "version": "R",
    }
    w.first = w.endpoint("POST", "knowledge/meetings", data=w.payload)
    w.first = w.git_merge_meeting(w.first)
    assert w.first["received"] and w.first["verification"] == "reported by source"


@when("the team processes S at R again on request")
def replay(w):
    w.reply = w.endpoint("POST", "knowledge/meetings", data=w.payload)


@then("one record retains its provenance and accessible link and can be found through its card")
def indexed(w):
    records = w.endpoint("GET", "knowledge/meetings")
    assert len(records) == 1 and w.reply == w.first == records[0]
    assert w.request("GET", w.reply["source_url"]) == w.payload["text"]
    assert "Founder submission" in w.request("GET", w.reply["card_url"])
    assert w.endpoint("GET", "knowledge/context?q=kickoff")[0]["revision"] == w.first["revision"]


@given("the founder opened A and sent the PM transcript text authorized for A without timestamps")
def founder(w):
    w.start("Capture the kickoff in this initiative")
    w.local_product()
    invite(w, "lena", w.x, "owner")
    w.payload = {
        "title": "Kickoff",
        "text": "Use the new rate.\n\nCould we export PDF next?",
        "source_id": "call",
    }
    w.payload["initiative_id"] = w.run["id"]
    w.first = w.endpoint("POST", "knowledge/meetings", data=w.payload)


@when("the PM confirms capture of the meeting")
def merge(w):
    w.reply = w.git_merge_meeting(w.first)


@then("the task opens the card and original at the accepted revision of A")
def same_task(w):
    cards = w.detail()["knowledge"]
    assert [card["source_id"] for card in cards] == [w.reply["source_id"]]
    entry = cards[0]
    assert entry["published_commit"] == w.product.head(w.repo, "main")
    assert "/files/" + entry["published_commit"] + "/" in entry["card_url"]
    assert w.request("GET", entry["source_url"]) == w.payload["text"]
    assert w.request("GET", entry["card_url"]).startswith("# Kickoff")


@then("a fresh member finds the card from A's root guide and checks a conclusion by paragraph number")
def navigate(w):
    pin = w.reply["commit"]
    documents = "knowledge/files/" + pin + "/"
    for path, connection in (
        ("AGENTS.md", "knowledge/AGENTS.md"),
        ("knowledge/AGENTS.md", "02_index/cards/AGENTS.md"),
        ("knowledge/02_index/cards/AGENTS.md", "call.md"),
        (w.reply["card_path"], "#p2"),
    ):
        assert connection in w.endpoint("GET", documents + path, person="lena")
    numbered = "knowledge/01_capture/meetings/call/" + w.reply["revision"] + ".md"
    assert "PDF" in w.endpoint("GET", documents + numbered, person="lena").split('id="p2"')[1]


@given("the original is in A, its card awaits merge and the member resubmitted the same text as a file")
def resubmit_file(w):
    founder(w)
    assert w.first["status"] == "awaiting_merge"
    transcript = w.area / "meeting.txt"
    transcript.write_text(w.payload["text"], encoding="utf-8")
    # The project UI reads an uploaded text file before sending the same capture request.
    submitted = {**w.payload, "text": transcript.read_text(encoding="utf-8")}
    duplicate = w.endpoint("POST", "knowledge/meetings", data=submitted)
    assert duplicate == w.first


@when("the existing card PR is accepted")
def accept_duplicate(w):
    w.reply = w.git_merge_meeting(w.first)


@then("there is one original for the version, one current card and one confirmation in the task")
def single_confirmation(w):
    files = (
        w.product.git("ls-tree", "-r", "--name-only", w.reply["published_commit"])
        .stdout.decode()
        .splitlines()
    )
    assert [p for p in files if p.endswith(".txt")] == [
        "knowledge/01_capture/meetings/call/" + w.first["revision"] + ".txt"
    ]
    current = [p for p in files if p.startswith("knowledge/02_index/cards/") and p.count("/") == 3]
    assert set(current) == {"knowledge/02_index/cards/AGENTS.md", w.reply["card_path"]}
    assert w.detail()["knowledge"] == [w.reply]


@given("a member submitted a permitted transcript to A and the PM cannot write the project card")
def denied_remote(w):
    w.start("Retain meeting notes for the founding team")
    w.local_product()
    # A local product repository rejects new refs, like a provider that denies writes.
    hook = w.product.directory / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o700)
    w.payload = {
        "title": "Founders meeting",
        "text": "Test a batch import.",
        "initiative_id": w.run["id"],
    }


@when("the PM attempts to record the meeting")
def record_denied(w):
    w.reply = w.endpoint("POST", "knowledge/meetings", data=w.payload)


@then("the original task shows the failed write and no successful receipt")
def denied_receipt(w):
    (receipt,) = w.detail()["knowledge"]
    assert receipt["status"] == "failed" and receipt["error"]
    assert receipt["card_url"] is None and receipt["published_commit"] is None
    assert w.request("GET", receipt["source_url"]) == w.payload["text"]
    assert not w.product.git("for-each-ref", "refs/heads/darkroom/meeting").stdout


@given("a card cites paragraph 8 of R1 and the speaker corrected an amount in R2")
def correction(w):
    w.local_product()
    w.payload = {
        "title": "Correction",
        "text": "\n\n".join(["Opening"] * 7 + ["Amount 300."]),
        "source_id": "call",
        "version": "R1",
        "conclusions": [{"kind": "observation", "text": "Amount 300.", "paragraph": 8}],
    }
    w.first = w.git_merge_meeting(w.endpoint("POST", "knowledge/meetings", data=w.payload))


@when("the PM accepts the corrected text of the same meeting")
def corrected(w):
    payload = {
        **w.payload,
        "version": "R2",
        "previous": w.first["revision"],
        "text": w.payload["text"].replace("300", "350"),
        "conclusions": [{"kind": "observation", "text": "Amount 350.", "paragraph": 8}],
    }
    w.reply = w.git_merge_meeting(w.endpoint("POST", "knowledge/meetings", data=payload))


@then(
    "the current card cites the corrected amount in R2 and the earlier link still opens paragraph 8 of R1"
)
def both_versions(w):
    assert "350" in w.request("GET", w.reply["card_url"]) and "#p8" in w.request(
        "GET", w.reply["card_url"]
    )
    assert w.request("GET", w.first["source_url"]).split("\n\n")[7] == "Amount 300."
    assert w.reply["previous"] == w.first["revision"] and w.reply["revision"] != w.first["revision"]


@given("decision D cited R1 and corrected revision R2 is available")
def pin_source(w):
    w.start("Use the agreed amount")
    w.proposal()
    correction(w)
    w.cite_url = f"initiatives/{w.run['id']}/decisions/{w.card['id']}/sources"
    w.citation = w.endpoint(
        "POST", w.cite_url, data={"source_id": w.first["source_id"], "revision": w.first["revision"]}
    )[0]


@when("the team updates the source index")
def correct_index(w):
    corrected(w)


@then("the current reference opens R2 and D still resolves to R1 and its date of use")
def historical_use(w):
    from datetime import datetime

    latest = w.endpoint("GET", "knowledge/meetings/call")
    assert latest["revision"] == w.reply["revision"] and "350" in w.request("GET", latest["source_url"])
    decision = w.detail()["decisions"][0]
    assert decision["sources"] == [w.citation]
    assert datetime.fromisoformat(w.citation["cited_at"]).tzinfo
    assert w.citation["revision"] == w.first["revision"] and "300" in w.request(
        "GET", w.citation["source_url"]
    )


@given("the contract promises CSV and paragraph 12 says “Next time we could try PDF”")
def accepted_csv(w):
    from .worker_steps import approved

    approved(w)
    w.provider_fixture = True
    run = w.tick()
    assert (
        run["scope"]["outcome"] == "Download the corrected CSV" and run["candidate"]["contract_revision"]
    )
    w.before = w.detail()
    w.text = "\n\n".join(
        ["The current contract promises CSV."]
        + ["Opening remarks."] * 10
        + ["Next time we could try PDF."]
    )


@when("the PM publishes the meeting card")
def publish_proposal(w):
    w.reply = w.git_merge_meeting(
        w.endpoint(
            "POST",
            "knowledge/meetings",
            data={"text": w.text, "title": "Review export", "initiative_id": w.run["id"]},
        )
    )


@then("CSV links to the accepted clause and PDF is labeled as a proposal citing paragraph 12")
def verify_proposal(w):
    import re

    card = w.request("GET", w.reply["card_url"])
    assert "Previously accepted decisions" in card and "CSV" in card
    url = re.search(r"\[Accepted clause\]\(([^)]+)\)", card).group(1)
    assert "corrected CSV" in w.request("GET", url)
    proposal = card.split("## Proposals")[1].split("\n##")[0]
    assert "PDF" in proposal and "#p12" in proposal and "Accepted clause" not in proposal


@then(
    "the contract and budget keep their values and there are no Developer tasks or Decisions cards for PDF"
)
def no_new_scope(w):
    run = w.detail()
    assert (
        run["scope"] == w.before["scope"]
        and run["budget"] == w.before["budget"]
        and run["subtasks"] == w.before["subtasks"]
    )
    assert [d["id"] for d in run["decisions"]] == [d["id"] for d in w.before["decisions"]]
    assert all("PDF" not in t["title"] for t in run["subtasks"])


@given("release awaits a choice between CSV and PDF and Decisions already contains open card D for it")
def format_choice(w):
    w.start("Export the final record")
    w.proposal()
    w.answer("approve")
    w.local_product()
    change = {
        "kind": "scope_change",
        "title": "Change the format from CSV to PDF?",
        "options": ["approve", "decline"],
        "recommendation": "decline",
        "consequences": "Change the founder's release output.",
        "proposal": w.scope("Switch to PDF"),
        "affected_checks": ["EXPORT-1"],
    }
    w.card = w.stage("Developer", "format-choice", "ask", change)["decisions"][-1]


@when("the PM receives a meeting passage with a new argument for PDF")
def format_argument(w):
    w.argument = "We could try PDF because the recipient needs a printed copy."
    w.reply = w.git_merge_meeting(
        w.endpoint(
            "POST",
            "knowledge/meetings",
            data={"text": w.argument, "title": "Release meeting", "initiative_id": w.run["id"]},
        )
    )


@then(
    "the meeting card links to D, its owner sees the argument and source, and exactly one format choice stays open"
)
def same_choice(w):
    card = w.request("GET", w.reply["card_url"])
    assert "[Decision " + w.card["id"] + "]" in card
    open_cards = [d for d in w.detail()["decisions"] if d["status"] == "open"]
    assert [d["id"] for d in open_cards] == [w.card["id"]]
    (pinned,) = open_cards[0]["sources"]
    assert (
        pinned["source_id"] == w.reply["source_id"]
        and w.request("GET", pinned["source_url"]) == w.argument
    )
    assert next(
        d["sources"] for d in w.endpoint("GET", "workspace")["decisions"] if d["id"] == w.card["id"]
    ) == [pinned]


@given("a member of A and B pasted a transcript in an unbound chat")
def unscoped(w):
    invite(w, "lena", w.x, "owner")
    invite(w, "lena", w.z, "partner")
    w.unbound_text = "Proposed change for the founders."


@when("the member asks the PM to save it")
def ask_where(w):
    w.reply = w.request(
        "POST",
        "/api/knowledge/meetings",
        data={"title": "Discussion", "text": w.unbound_text},
        person="lena",
        status=409,
    )


@then("the PM asks for the destination and neither repository has a new source or card")
def retained_local(w):
    assert "Choose the destination company and project" in w.reply["detail"]
    for project in (w.x, w.z):
        assert w.endpoint("GET", "knowledge/meetings", project=project, person="lena") == []


@given(
    "only two A members may read the original, a summary is approved for team A, and nothing is approved for B"
)
def restricted(w):
    w.local_product()
    invite(w, "lena", w.x, "owner")
    invite(w, "ira", w.x, "owner")
    w.payload = {
        "title": "Restricted terms",
        "text": "Nonpublic revenue 4000.",
        "source_id": "notes",
        "readers": ["owner", "lena"],
        "approved_summary": "Discussed contract.",
    }


@when("the PM captures the meeting on behalf of one of those two members")
def restricted_capture(w):
    w.reply = w.git_merge_meeting(
        w.endpoint("POST", "knowledge/meetings", data=w.payload, person="lena")
    )


@then(
    "A's repository contains the permitted summary and only the original two members can read the transcript"
)
def permissions(w):
    archived = w.product.git("archive", "--format=tar", w.reply["published_commit"]).stdout
    assert b"Discussed contract." in archived and b"Nonpublic revenue" not in archived
    for person in ("owner", "lena"):
        assert "Nonpublic revenue" in w.request("GET", w.reply["source_url"], person=person)
    w.request("GET", w.reply["source_url"], person="ira", status=404)


@then("neither B's repository nor the shared factory journal contains excerpts or meeting links")
def no_transfer(w):
    from factory.local_product_git import LocalProductGit
    from factory.practices import Practices

    z = LocalProductGit(w.area / "products", (w.b, w.z))
    z_repo = z.repository(w.b, w.z)
    archive = z.git("archive", "--format=tar", z.head(z_repo, "main")).stdout
    assert b"Discussed contract." not in archive and b"/meetings/" not in archive
    assert w.endpoint("GET", "knowledge/meetings", project=w.z, person="partner") == []
    assert Practices(w.db, w.b, w.z).shared() == []


@given("company A holds a private document and a separately approved description of a method")
def share_method(w):
    restricted(w)
    restricted_capture(w)
    w.grant = w.endpoint(
        "POST",
        "knowledge/practices/share",
        data={
            "title": "Compare two exports",
            "method": "Reopen the file and compare the fields.",
            "recipient_company": w.b,
            "request_key": "share",
            "approve_for_destination": True,
        },
    )


@when("a member of B opens the method through the shared index")
def read(w):
    index = w.endpoint("GET", "knowledge/practices", project=w.z, person="partner")["received"]
    assert [item["id"] for item in index] == [w.grant["id"]]
    w.shared = w.endpoint(
        "GET", "knowledge/practices/shared/" + w.grant["id"], project=w.z, person="partner"
    )


@then("the method is accessible without private material, user IDs or secrets from A")
def safe(w):
    assert w.shared["method"] == "Reopen the file and compare the fields."
    assert set(w.shared) == {"id", "title", "method", "approved_at", "revision"}
    assert not any(
        word in str(w.shared) for word in (w.x, w.a, "Nonpublic", "Discussed contract", "owner")
    )


@given("a source and card exist and the owner authorized adoption in a project")
def practice(w):
    accepted_source(w)
    w.evidence = {
        "docs/contract.md": "Confirm each source against its retained revision.\n",
        "specs/sources.feature": "Feature: Versioned sources\n  Scenario: Open a saved revision\n    Given an accepted source\n    When I open its retained version\n    Then I see the original body\n",
    }
    base = w.product.head(w.repo, "main")
    w.adopt_revision = w.product.change(
        w.repo, "main", base, w.evidence, "Adopt traceable sources", "adopted"
    )


@when("the team records the adoption")
def adopt(w):
    w.adoption = w.endpoint(
        "POST",
        "knowledge/practices/adoptions",
        data={
            "source_id": w.first["source_id"],
            "source_revision": w.first["revision"],
            "request_key": "apply",
            "revision": w.adopt_revision,
            "changed_path": "docs/contract.md",
            "verification_path": "specs/sources.feature",
            "result": "Pass. Opened the original and compared its stored body with the fixture.",
        },
    )


@then("it links to the concrete project change and its verification result")
def proven(w):
    entry = w.endpoint("GET", "knowledge/practices")["adoptions"][0]
    assert entry["id"] == w.adoption["id"] and entry["revision"] == w.adopt_revision
    assert entry["verified_by"] == "owner" and entry["result"].startswith("Pass.")
    assert w.request("GET", entry["source_card"])
    assert all(
        w.product.read(w.repo, entry["revision"])[entry[key]] == w.evidence[entry[key]]
        for key in ("changed_path", "verification_path")
    )
