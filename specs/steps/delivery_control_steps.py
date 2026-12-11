"""Manual launch, spending authority and human/agent handoff contracts."""

import json
import time
from decimal import Decimal
from unittest.mock import patch

from factory import access
from factory.ledger import BudgetError
from factory.runtime import cycle

from . import given, then, when
from .delivery_steps import initial_review
from .worker_steps import prepare


@given("the founder has a saved draft and schedules are off")
def saved_draft(w):
    # Existing provisioned projects during an otherwise idle night.
    with w.db:
        w.db.execute("UPDATE setup_jobs SET status='ready'")
    data = {"request_key": "overnight", "request": "Export the corrected amount."}
    w.draft = w.endpoint("POST", "drafts", data=data)
    assert w.endpoint("POST", "drafts", data=data) == w.draft
    assert w.endpoint("GET", "workspace")["drafts"] == [w.draft]
    assert w.eng.runnable() == []


@when("a night passes without a manual start")
def night(w):
    with patch("time.time", return_value=time.time() + 8 * 3600):
        assert not cycle(w.db)


@then("paid runs for the draft total zero")
def nothing_spent(w):
    view = w.endpoint("GET", "workspace")
    assert view["initiatives"] == [] and view["drafts"] == [w.draft]
    assert Decimal(view["budget"]["estimated_usd"]) == Decimal(view["budget"]["reserved_usd"]) == 0


def agree(w, project=None, limit="10"):
    w.start(project=project, limit=limit)
    w.proposal()
    w.endpoint(
        "POST",
        "decisions/" + w.card["id"] + "/answer",
        project=project,
        data={"option": "approve", "answer_key": "agree-" + w.card["id"]},
    )


def submit(w, rev):
    return w.stage(
        "Developer",
        "submit-" + rev,
        "submit",
        {
            "revision": rev,
            "summary": "Correct an amount in a synthetic return.",
            "review_ref": rev,
            "preview_url": "https://example.invalid/" + rev,
        },
    )


def defect(w, rev, next_check):
    return w.stage(
        "Reviewer",
        "review-" + rev,
        "review",
        {
            "revision": rev,
            "approved": False,
            "evidence": "After a refresh the saved amount is 300.",
            "new_check": next_check,
            "observation": {
                "inputs": [
                    "Open the return with amount 300",
                    "Correct the amount to 350",
                    "Reload",
                ],
                "expected": "350",
                "actual": "300",
            },
        },
    )


@given("Developer submitted commit C where a corrected field is lost on refresh")
def broken(w):
    agree(w)
    submit(w, "C")


@when("Reviewer requests a change with reproduction steps")
def reproduce(w):
    defect(w, "C", "Save the correction and reopen the return in a fresh session.")


@then("the task returns to Developer with inputs, expected value and actual value")
def actionable(w):
    r = w.detail()
    assert (r["role"], r["status"], r["candidate"]["revision"]) == (
        "Developer",
        "queued",
        "C",
    )
    observed = r["review"]["observation"]
    assert len(observed["inputs"]) == 3 and observed["expected"] == "350" and observed["actual"] == "300"
    assert r["cause"] == r["review"]["new_check"] and not r["result"]


def budget_card(w):
    claim = w.eng.claim(*w.key, "scoped-developer")
    try:
        w.eng.ledger.reserve(*w.key, "Developer", "next-call", "openai", "model", "5", "scope")
    except BudgetError as err:
        assert err.scope == "run" and Decimal(err.extra_usd) == 3
        r = w.eng.require_budget(*w.key, claim["token"], err)
    else:
        raise AssertionError("The model reservation exceeded its run grant")
    w.card = r["decisions"][-1]
    assert w.card["recipient"] == "owner" and w.card["status"] == "open"
    return w.card


@given("X and Y are waiting for budget and an authorized owner sees a card granting USD 3 extra for X")
def two_budget_cards(w):
    agree(w, w.y, "2")
    budget_card(w)
    w.other_key = w.key
    agree(w, w.x, "2")
    budget_card(w)
    w.before = w.detail()
    assert w.card["id"] in {d["id"] for d in w.endpoint("GET", "workspace")["decisions"]}


@when("the owner authorizes the spend on that card")
def authorize(w):
    w.answer("approve")


@then(
    "X has USD 3 extra, Y stays on hold, and standing budget policy and product contract retain their values"
)
def scoped_spend(w):
    x, y = w.detail(), w.eng.get(*w.other_key)
    assert Decimal(x["budget"]["limit_usd"]) - Decimal(w.before["budget"]["limit_usd"]) == 3
    assert (
        x["status"] == "queued"
        and x["budget"]["company_limit_usd"] == w.before["budget"]["company_limit_usd"]
    )
    assert x["scope"] == w.before["scope"] and x["decision_id"] == w.before["decision_id"]
    assert y["status"] == "awaiting_decision" and Decimal(y["budget"]["limit_usd"]) == 2
    assert y["decisions"][-1]["status"] == "open"


@given("a run awaits extra spend and its open decision names an authorized billing owner")
def blocked_budget(w):
    agree(w, limit="2")
    budget_card(w)
    access.invite(w.db, w.x, "owner", "lena@example.invalid")
    w.before = w.detail()


@when("a collaborator with project access but no spending authority submits approval")
def collaborator(w):
    w.endpoint(
        "POST",
        "decisions/" + w.card["id"] + "/answer",
        person="lena",
        data={"option": "approve", "answer_key": "not-owner"},
        status=409,
    )


@then("the decision remains pending for its owner and the run acquires no funds or continuation")
def denied(w):
    r = w.detail()
    assert r["decisions"] == w.before["decisions"] and r["decisions"][-1]["status"] == "open"
    assert r["budget"] == w.before["budget"] and r["revision"] == w.before["revision"]
    assert not w.eng.runnable()


@given("a project owner has a manual routine with no reviewer and its project team includes Reviewer R")
def manual(w):
    w.reviewer = next(a["id"] for a in w.endpoint("GET", "workspace")["agents"] if a["role"] == "Reviewer")
    w.routine = w.endpoint(
        "POST",
        "routines",
        data={
            "name": "Prepare release",
            "reviewer_id": None,
            "request": "Build and review the release.",
            "request_key": "release-routine",
        },
    )
    assert not w.routine["reviewer_id"]


@when("the owner selects R in the routine's reviewer field and saves the settings")
def settings(w):
    w.endpoint("PATCH", "routines/" + w.routine["id"], data={"reviewer_id": w.reviewer})


@then("reopening the routine shows R as the default reviewer and its instruction text is unchanged")
def persisted(w):
    item = next(r for r in w.endpoint("GET", "workspace")["routines"] if r["id"] == w.routine["id"])
    assert item["reviewer_id"] == w.reviewer and item["request"] == w.routine["request"]


@then("saving the setting has started zero runs")
def no_launch(w):
    assert w.endpoint("GET", "workspace")["initiatives"] == [] and not w.eng.runnable()


@given("the contract allows both interface choices and the PM has authority to decide")
def interface(w):
    prepare(w)
    w.provider_fixture = True
    w.question = "Where should the CSV download link appear?"
    w.options = ["Below the amount", "Beside the amount"]
    send = w.model.sender

    def provider(body, secret, op):
        params = json.loads(body)
        kind = params["text"]["format"]["name"]
        data = json.loads(params["input"])
        if kind == "pm_choice":
            assert data["referral"]["options"] == w.options
            answer = {
                "option": w.options[0],
                "reason": "The label stays readable on narrow screens.",
            }
        elif kind == "develop" and not data["review"]["prior_pm_choices"]:
            answer = {
                "summary": "Two allowed placements.",
                "limitations": "",
                "files": [],
                "referral": {
                    "authority": "implementation",
                    "contract_ref": data["review"]["decision_id"],
                    "question": w.question,
                    "options": w.options,
                },
            }
        else:
            reply = send(body, secret, op)
            if kind == "scope":
                item = reply["output"][0]["content"][0]
                scope = json.loads(item["text"])
                scope["conditions"] += ". The PM may place the download beside or below the amount."
                item["text"] = json.dumps(scope)
            elif kind == "develop":
                assert data["review"]["prior_pm_choices"][0]["option"] == w.options[0]
                w.choice_reached_developer = True
            return reply
        return {
            "model": params["model"],
            "id": "fixture-" + op,
            "status": "completed",
            "usage": {"input_tokens": 60, "output_tokens": 20},
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": json.dumps(answer)}],
                }
            ],
        }

    w.model.sender = provider
    w.card = w.tick()["decisions"][0]
    w.answer("approve")
    w.choice_reached_developer = False


@when("Developer refers the choice to the PM after checking the contract")
def refer(w):
    r = w.tick()
    assert (r["stage"], r["role"]) == ("pm_choice", "PM"), r["cause"]
    assert r["pm_referral"]["contract_ref"] == w.card["id"]
    w.tick()


@then("the PM records a choice in the initiative without a human decision card")
def pm_choice(w):
    r = w.detail()
    assert r["role"] == "Developer" and r["status"] == "queued" and r["pm_referral"] is None, r["cause"]
    assert r["pm_choices"][0]["question"] == w.question and r["pm_choices"][0]["option"] == w.options[0]
    assert r["pm_choices"][0]["actor"] == "PM" and r["pm_choices"][0]["reason"]
    assert [d["kind"] for d in r["decisions"]] == ["scope"]
    inbox = w.endpoint("GET", "workspace")["decisions"]
    assert not [d for d in inbox if d["status"] == "open"]
    assert all(d["id"] == w.card["id"] and d["status"] == "answered" for d in inbox)
    resumed = w.tick()
    assert w.choice_reached_developer and resumed["candidate"] and resumed["stage"] == "review", resumed[
        "cause"
    ]


@given("the run limit is three attempts, the third missed its target and a useful partial artifact exists")
def third_attempt(w):
    agree(w)
    for rev, check in [
        ("C1", "Reopen the saved draft in a separate tab."),
        ("C2", "Compare the committed amount with the reloaded amount."),
    ]:
        submit(w, rev)
        defect(w, rev, check)
    submit(w, "C3")
    assert w.detail()["iteration"] == 3


@when("the implementer finishes the third attempt")
def finish_third(w):
    defect(w, "C3", "Supply the stored record for a newly reproducible case.")


@then("no fourth paid pass starts and the partial artifact, reason and resumption condition are visible")
def capped(w):
    r = w.detail()
    assert r["status"] == "partial" and r["result"]["attempts"] == 3
    assert r["result"]["revision"] == "C3" and r["result"]["preview_url"].endswith("/C3")
    assert (
        r["result"]["reason"] == r["review"]["evidence"]
        and r["result"]["resume_when"] == r["review"]["new_check"]
    )
    assert not w.eng.runnable() and not w.eng.claim(*w.key, "late-developer")


@given("the initiative already has an accepted version V1")
def version_one(w):
    initial_review(w)
    w.previous = w.stage(
        "PM",
        "accept-C1",
        "accept",
        {
            "revision": "C1",
            "preview_url": "https://example.invalid/C1",
            "observed": "CSV shows 350.",
        },
    )
    assert w.previous["status"] == "completed" and w.previous["result"]["revision"] == "C1"


@when("the founder requests a specific correction from that result")
def correction(w):
    w.next = w.endpoint(
        "POST",
        "initiatives",
        data={
            "request_key": "improve-export",
            "request": "Preserve cents when exporting the corrected amount.",
            "previous_run": w.previous["id"],
            "run_limit_usd": "1",
        },
    )


@then("the new iteration links to the original initiative and V1 remains accessible")
def version_history(w):
    updated = w.endpoint("GET", "initiatives/" + w.next["id"])
    prior = w.endpoint("GET", "initiatives/" + w.previous["id"])
    assert updated["previous_run"] == prior["id"] and updated["initiative_id"] == prior["initiative_id"]
    assert prior["result"] == w.previous["result"] and prior["status"] == "completed"
    assert updated["status"] == "queued" and updated["stage"] == "discovery"
