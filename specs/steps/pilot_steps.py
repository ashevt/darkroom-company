"""An approval crosses HTTP, decisions, worker dispatch and a real local product repository."""

from factory.dispatch import tick
from factory.exercise import exercise

from . import given, then, when
from .provider_steps import setup


def csv_project(w):
    """The offline CSV handoff exercises the HTTP-only download path.

    The actual styled starter needs a sandboxed browser. DynamicBrowser
    checks the same red/green download against that unmodified baseline.
    """
    files = w.provision._template()
    files["public/index.html"] = '<main><a href="/account/">Open documents</a></main>'
    return files


class ScriptedModel:
    """The test supplies external model output. All handoff state and files come from the factory."""

    def __init__(self):
        self.calls = []

    def ask(self, ctx, operation, *args):
        self.calls.append((ctx.role, ctx.agent, operation))
        if operation == "scope":
            return {
                "user": "co-founder",
                "outcome": "Download the corrected CSV",
                "conditions": "Synthetic input",
                "exclusions": "Filing the declaration",
                "open_choice": "",
                "example": {
                    "given": "The corrected amount is 350.",
                    "when": "Download the CSV.",
                    "then": "The CSV contains 350.",
                    "reference": "Founder supplied 350.",
                    "setup": [],
                    "trigger": "click",
                    "control": "Download CSV",
                    "observe": "download",
                    "target": "",
                    "expected": "amount\n350",
                },
            }
        if operation == "develop":
            return {
                "summary": "Add one CSV download",
                "limitations": "Synthetic example",
                "files": [
                    {
                        "path": "public/index.html",
                        "content": '<a href="amount.csv" download>Download CSV</a>',
                    },
                    {"path": "public/amount.csv", "content": "amount\n350"},
                ],
            }
        raise AssertionError("Unexpected role dispatch: " + operation)


@given("the founder asked Tax's PM to export a corrected amount and the PM proposed a CSV with that value")
def proposal(w):
    setup(w)
    base = w.product.head(w.repo, "main")
    w.product.change(w.repo, "main", base, csv_project(w), "Install V1 template", "seed")
    w.model = ScriptedModel()
    w.host.served = "latest"
    w.start("Export the corrected amount for a Tax Platform test.")
    w.tick = lambda: tick(w.db, *w.key, provisioner=w.service, model_client=w.model, exercise=exercise)
    w.tick()
    w.card = w.detail()["decisions"][0]


@given("the proposal and reference example await the founder's decision and no implementation has started")
def held(w):
    run = w.detail()
    assert run["status"] == "awaiting_decision" and run["scope"] is None and run["candidate"] is None
    assert (
        run["proposal"]["example"]["reference"] == "Founder supplied 350." and w.model.calls[0][0] == "PM"
    )


@when("the founder accepts that scope and example in the initiative")
def approval(w):
    w.answer("approve")
    assigned = w.detail()
    assert assigned["role"] == "Developer"
    w.tick()


@then(
    "Tax's PM links the accepted decision, versioned product clause and acceptance scenario in its handoff"
)
def contract(w):
    run = w.detail()
    candidate = run.get("candidate")
    assert candidate, f"Missing candidate in {run['status']}: {run['cause']}"
    files = w.service.snapshot(w.a, w.x, candidate["revision"])["files"]
    clause = candidate["clause_id"]
    assert w.card["id"] in files[f"docs/clauses/{clause}.md"]
    assert "@covers_" + clause in files[f"specs/{clause}.feature"]
    assert "Download the CSV." in files[f"specs/{clause}.feature"]
    assert clause + ".md" in files["docs/AGENTS.md"] and clause + ".feature" in files["specs/AGENTS.md"]


@then("one assignment continues the authorized run with Tax's Developer and its configured Reviewer")
def ownership(w):
    workspace = w.endpoint("GET", "workspace")
    roles = {r["role"]: r["id"] for r in workspace["agents"]}
    assert len(workspace["initiatives"]) == 1 and w.detail()["reviewer"] == roles["Reviewer"]
    assert [item[1] for item in w.model.calls] == [roles["PM"], roles["Developer"]]
    assert w.detail()["stage"] == "review" and w.detail()["id"] == w.run["id"]


@given("Google sign-in and the file format are agreed and only the output language is unknown")
def earlier_agreement(w):
    setup(w)
    base = w.product.head(w.repo, "main")
    w.product.change(w.repo, "main", base, w.provision._template(), "Install role instructions", "template")
    w.start("Agree Google sign-in and CSV format")
    agreement = w.scope("Sign in with Google and export a CSV report.")
    w.card = w.stage("PM", "format", "propose", agreement)["decisions"][-1]
    w.answer("approve")
    w.previous = w.card
    # Matching words from another project must never become prompt context.
    w.start("Private CSV", project=w.y)
    w.proposal()
    w.eng.answer(*w.key, w.card["id"], "owner", "approve", "sibling-approval")
    w.run = w.endpoint(
        "POST",
        "initiatives",
        data={
            "request": "Choose the language for the CSV report",
            "request_key": "output-language",
        },
    )
    w.key = (w.a, w.x, w.run["id"])


@when("the PM asks the founder to clarify requirements")
def clarify_language(w):
    class ProposalModel(ScriptedModel):
        def ask(self, ctx, operation, instructions, payload, schema):
            assert operation == "scope"
            refs = next(
                h["accepted_project_decisions"]
                for h in payload["previous_decisions"]
                if "accepted_project_decisions" in h
            )
            assert [r["id"] for r in refs] == [w.previous["id"]]
            answer = super().ask(ctx, operation)
            answer["open_choice"] = "Which output language should the report use?"
            return answer

    tick(w.db, *w.key, provisioner=w.service, model_client=ProposalModel(), exercise=exercise)


@then("the question asks for the language and links to the decision that settled the other details")
def linked_language(w):
    card = w.detail()["decisions"][0]
    assert card["status"] == "open"
    assert card["data"]["open_choice"] == "Which output language should the report use?"
    (ref,) = card["data"]["prior_agreements"]
    assert ref["url"] == "/#/" + "/".join((w.a, w.x, "initiative", w.previous["run_id"], w.previous["id"]))
    earlier = w.endpoint("GET", "initiatives/" + ref["run_id"])
    assert any(d["id"] == ref["id"] and d["answer"] == "approve" for d in earlier["decisions"])
