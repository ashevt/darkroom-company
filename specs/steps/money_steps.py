"""Production ledger and HTTP budget views with deterministic provider receipts."""

import datetime as dt
from decimal import Decimal

from factory.ledger import BudgetError, usage_estimate

from . import given, then, when


def reserve(w, maximum):
    return w.ledger.reserve(*w.key, "PM", "lookup", "openai", "requested", maximum, "billable-project")


def settle(w, amount, *, inputs=0, cached=0, outputs=0):
    return w.ledger.settle(
        *w.key, "lookup", "receipt-U", "actual-model", inputs, cached, outputs, amount
    )


def balance(w):
    return w.endpoint("GET", "budget")


@given(
    r"sample rates per million tokens are ([\d.]+) for fresh input, ([\d.]+) for cached input and ([\d.]+) for output, and the provider reports ([\d.]+) million input including ([\d.]+) million cached plus ([\d.]+) million output",
    pattern=True,
)
def rates(w, fresh, cached, output, i, c, o):
    w.start()
    reserve(w, "10")
    w.rates = (fresh, cached, output)
    w.counts = tuple(int(Decimal(v) * 1000000) for v in (i, c, o))


@when("the factory meters the call")
def meter(w):
    amount = usage_estimate(*w.counts, *w.rates)
    settle(w, amount, inputs=w.counts[0], cached=w.counts[1], outputs=w.counts[2])


@then(
    r"the estimate is ([\d.]+) units and the ledger identifies provider, actual model, agent and run",
    pattern=True,
)
def priced(w, expected):
    r = balance(w)["receipts"][0]
    assert Decimal(r["estimated_usd"]) == Decimal(expected)
    assert (r["provider"], r["actual_model"], r["agent"], r["run_id"]) == (
        "openai",
        "actual-model",
        "PM",
        w.run["id"],
    )


@given(r"usage receipt U for ([\d.]+) has already been counted", pattern=True)
def counted(w, amount):
    w.start()
    reserve(w, amount)
    settle(w, amount)
    w.final_charge = amount


@when("the provider delivers U again")
@when("the same settlement is delivered again")
def replay_charge(w):
    w.delivery = settle(w, w.final_charge)


@then(r"the total for U remains ([\d.]+)", pattern=True)
def once(w, expected):
    bills = balance(w)
    assert Decimal(bills["estimated_usd"]) == Decimal(expected) and len(bills["receipts"]) == 1
    assert bills["receipts"][0]["receipt_id"] == "receipt-U"


@given(
    r"the estimate is USD (\d+) and the bill is USD (\d+) for the same project and UTC day", pattern=True
)
def billed(w, estimate, bill):
    w.start()
    reserve(w, estimate)
    settle(w, estimate)
    today = dt.datetime.now(dt.UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    start = int(today.timestamp())
    w.endpoint(
        "POST",
        "billing/reconcile",
        data={
            "provider": "openai",
            "provider_project": "billable-project",
            "start_utc": start,
            "end_utc": start + 86400,
            "billed_usd": bill,
        },
    )


@when("the owner opens reconciliation")
def reconcile(w):
    w.statements = balance(w)["statements"]


@then(
    r"estimate (\d+), bill (\d+) and unexplained difference (\d+) USD are shown separately", pattern=True
)
def totals(w, estimate, bill, difference):
    assert len(w.statements) == 1
    row = w.statements[0]
    assert [Decimal(row[k]) for k in ("estimated_usd", "billed_usd", "difference_usd")] == list(
        map(Decimal, (estimate, bill, difference))
    )


@given(r"the company has (\d+) units available and the run has (\d+) units of headroom", pattern=True)
def limited(w, company, run):
    w.start(limit=run)
    w.ledger.set_company_cap(w.a, "owner", company, "Pilot allocation")
    assert Decimal(w.eng.budget(*w.key)["available_usd"]) == Decimal(run)
    assert Decimal(balance(w)["available_usd"]) == Decimal(company)


@when(r"the run requests a call with a maximum cost of (\d+)", pattern=True)
def over(w, maximum):
    try:
        reserve(w, maximum)
    except BudgetError as error:
        w.reason = error
    else:
        raise AssertionError("Over-cap call was reserved")


@then("dispatch is withheld and the run limit is identified as the reason")
def limit_reason(w):
    assert w.reason.scope == "run" and balance(w)["receipts"] == []


@given(
    r"a company with (\d+) units reserved (\d+) for a call and its final provider receipt is (\d+)",
    pattern=True,
)
def prepay(w, cap, maximum, paid):
    w.start(limit=cap)
    w.ledger.set_company_cap(w.a, "owner", cap, "Pilot cap")
    reserve(w, maximum)
    w.final_charge = paid


@when("settlement completes")
def settle_now(w):
    settle(w, w.final_charge)


@then(r"the ledger shows (\d+) charged, zero reserved for that call and (\d+) available", pattern=True)
def settled_state(w, charged, available):
    b = balance(w)
    assert Decimal(b["estimated_usd"]) == Decimal(charged) and Decimal(b["available_usd"]) == Decimal(
        available
    )
    assert Decimal(b["reserved_usd"]) == 0 and b["receipts"][0]["state"] == "settled"


@given(
    r"a call has settled for (\d+) units, released its remaining (\d+) and the available balance is (\d+)",
    pattern=True,
)
def already_paid(w, charged, released, available):
    prepay(w, str(int(charged) + int(available)), str(int(charged) + int(released)), charged)
    settle_now(w)


@then(r"the available balance remains (\d+) and the call is charged exactly (\d+)", pattern=True)
def unchanged(w, available, charged):
    settled_state(w, charged, available)
    assert len(balance(w)["receipts"]) == 1


@given(
    r"a run sent a paid call with (\d+) units reserved and the provider outcome is unknown", pattern=True
)
def unknown(w, charge):
    w.start()
    reserve(w, charge)


@when("the owner stops the run")
def stop(w):
    w.endpoint("POST", "initiatives/" + w.run["id"] + "/stop")


@then(
    r"the ledger still shows (\d+) reserved pending reconciliation and no replacement call is dispatched",
    pattern=True,
)
def uncertain(w, total):
    b = balance(w)
    assert Decimal(b["reserved_usd"]) == Decimal(total) and Decimal(b["estimated_usd"]) == 0
    assert len(b["receipts"]) == 1 and not w.eng.runnable()
