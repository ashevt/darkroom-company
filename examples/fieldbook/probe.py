"""Two synthetic sessions on an ephemeral loopback Supabase stack. No service key."""

import os
import secrets
from urllib.parse import urlsplit

import httpx

TABLE = "/rest/v1/fieldbook_journals"
HIKES = [{"id": "trail-one", "name": "Cedar Loop", "km": 2.5}]


def signup(client, password=None):
    result = client.post(
        "/auth/v1/signup",
        json={
            "email": f"fieldbook-{secrets.token_hex(10)}@example.com",
            "password": password or secrets.token_urlsafe(32),
        },
    )
    result.raise_for_status()
    account = result.json()
    if not account.get("access_token"):
        raise RuntimeError("Use a disposable local stack with auto-confirmation.")
    return account


def session(user):
    return {
        "Authorization": "Bearer " + user["access_token"],
        "Prefer": "return=representation",
    }


def verify(client):
    a, b = signup(client), signup(client)
    first, second = a["user"]["id"], b["user"]["id"]
    assert first != second
    record = dict(user_id=first, hikes=HIKES)
    own = TABLE + "?user_id=eq." + first
    # The second account cannot create a first row on another user's behalf.
    assert client.post(TABLE, json=record, headers=session(b)).status_code == 403
    response = client.post(TABLE, json=record, headers=session(a))
    assert response.status_code == 201 and response.json() == [record]
    assert client.get(TABLE).status_code in (401, 403)
    assert client.get(TABLE, headers=session(b)).json() == []
    assert client.patch(own, json={"hikes": []}, headers=session(b)).json() == []
    assert (
        client.patch(own, json={"user_id": second}, headers=session(a)).status_code
        == 403
    )
    assert client.get(own, headers=session(a)).json() == [record]
    saved = client.patch(own, json={"hikes": []}, headers=session(a))
    assert saved.json() == [dict(user_id=first, hikes=[])]
    assert client.delete(own, headers=session(a)).status_code == 403
    print(
        "Two local Auth users. Own writes and reads passed. Cross-account and anonymous access blocked."
    )


def local_client():
    url = os.environ["NEXT_PUBLIC_SUPABASE_URL"]
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port:
        raise ValueError("Only a disposable IPv4 loopback stack is supported.")
    return httpx.Client(
        base_url=url,
        trust_env=False,
        follow_redirects=False,
        headers={"apikey": os.environ["NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"]},
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    with local_client() as client:
        verify(client)
