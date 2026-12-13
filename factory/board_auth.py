"""Bridge verified Google identities to native Paperclip sessions on loopback."""

import hashlib
import hmac
import html
import json
import os
import re
from http.cookies import SimpleCookie
from pathlib import Path
from urllib import error, request

from fastapi import HTTPException
from fastapi.responses import HTMLResponse

BASE = "http://127.0.0.1:3100"
COOKIE = "paperclip-default.session_token"
INVITE = re.compile(r"/invite/pcp_invite_[A-Za-z0-9_-]{43}")


def join_page(message, status=403, *, retry=True):
    template = Path(__file__).with_name("join.html").read_text(encoding="utf-8")
    template = template.replace("{{hidden}}", "" if retry else "hidden")
    return HTMLResponse(
        template.replace("{{message}}", html.escape(message)), status_code=status
    )


def invitation_path(value, origin):
    path = value.strip().removeprefix(origin).removesuffix("/")
    return path if INVITE.fullmatch(path) else ""


def destination(path):
    if INVITE.fullmatch(path.removesuffix("/")):
        return path.removesuffix("/")
    if re.fullmatch(
        r"/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*/?", path
    ) and not path.startswith(("/api/", "/auth/", "/factory/", "/static/")):
        return path
    return "/"


def invitation(path):
    try:
        with request.urlopen(
            BASE + "/api/invites/" + path.split("/")[-1], timeout=6
        ) as res:
            return json.load(res)
    except error.HTTPError as exc:
        if exc.code in (400, 403, 404, 410):
            return {}
    except (OSError, ValueError):
        pass
    raise HTTPException(503, "Paperclip could not check the link. Try again shortly.")


def human_invitation(path):
    if not INVITE.fullmatch(path):
        return False
    info = invitation(path)
    return bool(
        info.get("inviteType") == "company_join"
        and info.get("allowedJoinTypes") in ("human", "both")
        and info.get("companyId")
        and not info.get("joinRequestStatus")
    )


def sign_in(person, *, registering=False):
    """Only the installation operator uses the pre-existing administrator identity."""
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    owner = person["operator"] and person["id"] == os.environ["DARKROOM_BOARD_OWNER"]
    if owner:
        payload = {
            "email": "supervisor@darkroom.invalid",
            "password": (credentials / "board-password").read_text(),
        }
    else:
        if person["operator"] or not person["subject"]:
            raise HTTPException(403, "A verified Google account is required.")
        key = (credentials / "member-key").read_bytes()
        if len(key) < 32:
            raise HTTPException(503, "Member login is unavailable.")
        payload = {
            "email": person["email"],
            "password": hmac.new(
                key, person["subject"].encode(), hashlib.sha256
            ).hexdigest(),
        }

    def send(action):
        req = request.Request(
            BASE + "/api/auth/" + action + "/email",
            headers={
                "Content-Type": "application/json",
                "Origin": os.environ["DARKROOM_ORIGIN"].rstrip("/"),
            },
            data=json.dumps(payload).encode(),
        )
        with request.urlopen(req, timeout=10) as result:
            user = json.load(result)["user"]
            if user["email"].lower() != payload["email"]:
                raise HTTPException(403, "Board identity mismatch.")
            for value in result.headers.get_all("Set-Cookie", []):
                token = SimpleCookie(value).get(COOKIE)
                if token and token.value:
                    return user["id"], token.value
        raise HTTPException(503, "Missing board session.")

    try:
        if registering and not owner:
            payload["name"] = person["name"] or person["email"].split("@")[0]
            try:
                return send("sign-up")
            except error.HTTPError as exc:
                # A signup may have committed before its response was received.
                if exc.code not in {409, 422}:
                    raise
                del payload["name"]
        return send("sign-in")
    except (OSError, KeyError, ValueError):
        raise HTTPException(503, "Paperclip sign-in failed. Try again later.") from None
