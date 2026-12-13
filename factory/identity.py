"""Human authentication: Google authorization code + PKCE, or a single-use operator ticket."""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from urllib import parse, request

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

from . import board_auth
from .db import connect, uid, write

routes = APIRouter()
session_cookie = "darkroom_session"
state_cookie = "darkroom_oauth_state"
join_cookie = "darkroom_join"
join_path = "/auth/join"
join_ttl = 600
google_keys = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=10)


def db_dependency():
    db = connect()
    try:
        yield db
    finally:
        db.close()


def email_address(value):
    value = value.strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise ValueError("Enter a valid email address.")
    return value


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def public_origin():
    origin = os.environ.get("DARKROOM_ORIGIN", "").rstrip("/")
    parts = parse.urlsplit(origin)
    if (
        not parts.hostname
        or parts.username
        or parts.password
        or parts.path
        or parts.query
        or parts.fragment
    ):
        return ""
    if parts.scheme == "https" or (
        parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        return origin
    return ""


def oauth_ready():
    return bool(
        public_origin()
        and os.environ.get("DARKROOM_GOOGLE_CLIENT_ID")
        and os.environ.get("DARKROOM_GOOGLE_CLIENT_SECRET")
    )


def session(db, req):
    token = req.cookies.get(session_cookie)
    if not token:
        return None
    return db.execute(
        """SELECT p.id,p.name,p.email,p.operator,s.csrf FROM sessions s
        JOIN people p ON p.id=s.user_id WHERE s.digest=? AND s.expires>?""",
        (digest(token), time.time()),
    ).fetchone()


def actor(req: Request, db=Depends(db_dependency)):
    login = session(db, req)
    if login is None:
        raise HTTPException(401, "Sign in to your factory workspace.")
    if req.method not in {"GET", "HEAD", "OPTIONS"}:
        from .recovery import paused

        if paused(db) and req.url.path.startswith("/api/"):
            raise HTTPException(
                409,
                "This restored workspace is read-only until an operator resumes it.",
            )
        csrf = req.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(csrf.encode(), login["csrf"].encode()):
            raise HTTPException(403, "Reload the workspace and try again.")
    return login


def invited_person(db, email, name="", owner=False):
    email = email_address(email)
    db.execute(
        """INSERT INTO people(id,email,name,operator) VALUES(?,?,?,?)
                  ON CONFLICT(email) DO NOTHING""",
        (uid(), email, (name or email.split("@")[0])[:120], int(owner)),
    )
    if owner:
        db.execute("UPDATE people SET operator=1 WHERE email=?", (email,))
    return db.execute("SELECT * FROM people WHERE email=?", (email,)).fetchone()


def allows_login(db, person):
    return person and (
        person["operator"]
        or db.execute(
            """
        SELECT 1 FROM company_members WHERE user_id=? UNION ALL
        SELECT 1 FROM project_members WHERE user_id=? LIMIT 1""",
            (person["id"], person["id"]),
        ).fetchone()
    )


def create_ticket(db, address):
    with write(db):
        person = db.execute(
            "SELECT * FROM people WHERE email=?", (email_address(address),)
        ).fetchone()
        if not allows_login(db, person):
            raise ValueError(
                "Add this owner or invite the member before issuing a login link."
            )
        token = secrets.token_urlsafe(40)
        db.execute(
            "DELETE FROM tickets WHERE expires<? OR user_id=?",
            (time.time(), person["id"]),
        )
        db.execute(
            "INSERT INTO tickets VALUES(?,?,?)",
            (digest(token), person["id"], time.time() + 900),
        )
    return token


def set_cookie(response, name, token, seconds, path="/"):
    response.set_cookie(
        name,
        token,
        httponly=True,
        secure=not public_origin().startswith("http://"),
        samesite="lax",
        max_age=seconds,
        path=path,
    )


def logged_in(db, person_id, *, ticket=False, native_token=None):
    token, csrf = secrets.token_urlsafe(40), secrets.token_urlsafe(24)
    db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
    db.execute(
        "INSERT INTO sessions VALUES(?,?,?,?)",
        (digest(token), person_id, csrf, time.time() + 43200),
    )
    response = (
        JSONResponse({"signed_in": True})
        if ticket and os.getenv("DARKROOM_BOARD_OWNER")
        else RedirectResponse("/", status_code=303)
    )
    set_cookie(response, session_cookie, token, 43200)
    if native_token:
        db.execute(
            "INSERT INTO board_sessions VALUES(?,?)",
            (digest(token), digest(native_token)),
        )
        set_cookie(response, board_auth.COOKIE, native_token, 43200)
    elif os.getenv("DARKROOM_BOARD_OWNER"):
        response.delete_cookie(board_auth.COOKIE)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@routes.get("/api/session")
def get_session(req: Request, db=Depends(db_dependency)):
    user = session(db, req)
    return {
        "user": {k: user[k] for k in ("id", "name", "email")} if user else None,
        "csrf_token": user["csrf"] if user else None,
        "can_create_company": bool(user and user["operator"]),
        "setup_required": not oauth_ready(),
        "login_url": "/auth/login" if oauth_ready() else None,
    }


@routes.get("/auth/login")
def login(next: str = "/", db=Depends(db_dependency)):
    if not oauth_ready():
        raise HTTPException(
            503, "The operator must configure the factory's Google web client."
        )
    state, nonce, verifier = (secrets.token_urlsafe(40) for _ in range(3))
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    with write(db):
        db.execute("DELETE FROM oauth_states WHERE expires<=?", (time.time(),))
        db.execute("DELETE FROM board_joins WHERE expires<=?", (time.time(),))
        db.execute(
            "INSERT INTO oauth_states VALUES(?,?,?,?)",
            (digest(state), nonce, verifier, time.time() + 600),
        )
        if os.getenv("DARKROOM_BOARD_OWNER"):
            db.execute(
                "INSERT INTO board_routes VALUES(?,?)",
                (digest(state), board_auth.destination(next)),
            )
    query = parse.urlencode(
        {
            "client_id": os.environ["DARKROOM_GOOGLE_CLIENT_ID"],
            "redirect_uri": public_origin() + "/auth/callback",
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
        }
    )
    response = RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + query)
    response.delete_cookie(join_cookie, path=join_path)
    set_cookie(response, state_cookie, state, 600, "/auth/callback")
    return response


@routes.get("/auth/callback")
def callback(req: Request, state: str = "", code: str = "", db=Depends(db_dependency)):
    if (
        not oauth_ready()
        or not code
        or not state
        or not hmac.compare_digest(
            state.encode(), req.cookies.get(state_cookie, "").encode()
        )
    ):
        raise HTTPException(400, "The sign-in request has expired. Start again.")
    with write(db):
        route = db.execute(
            "SELECT path FROM board_routes WHERE state=?", (digest(state),)
        ).fetchone()
        path = route[0] if route else "/"
        row = db.execute(
            "DELETE FROM oauth_states WHERE digest=? AND expires>? RETURNING *",
            (digest(state), time.time()),
        ).fetchone()
    if not row:
        raise HTTPException(400, "The sign-in request has expired. Start again.")
    client = os.environ["DARKROOM_GOOGLE_CLIENT_ID"]
    payload = parse.urlencode(
        {
            "client_id": client,
            "client_secret": os.environ["DARKROOM_GOOGLE_CLIENT_SECRET"],
            "code": code,
            "code_verifier": row["verifier"],
            "redirect_uri": public_origin() + "/auth/callback",
            "grant_type": "authorization_code",
        }
    ).encode()
    try:
        with request.urlopen(
            request.Request("https://oauth2.googleapis.com/token", data=payload),
            timeout=12,
        ) as r:
            token = json.load(r)["id_token"]
        keys = google_keys.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            keys.key,
            algorithms=["RS256"],
            audience=client,
            issuer=["https://accounts.google.com", "accounts.google.com"],
            options={"require": ["iss", "sub", "aud", "exp", "iat", "email", "nonce"]},
        )
    except (jwt.PyJWTError, KeyError, ValueError, OSError):
        raise HTTPException(401, "Google sign-in could not be verified.") from None
    if claims.get("email_verified") is not True or claims["nonce"] != row["nonce"]:
        raise HTTPException(403, "A verified Google email is required.")
    response = complete_sign_in(db, claims, path)
    response.delete_cookie(state_cookie, path="/auth/callback")
    return response


def complete_sign_in(db, claims, path, *, pending=None):
    board = bool(os.getenv("DARKROOM_BOARD_OWNER"))
    address = email_address(claims["email"])
    person = db.execute("SELECT * FROM people WHERE email=?", (address,)).fetchone()
    if person and person["subject"] not in (None, claims["sub"]):
        raise HTTPException(403, "Google identity mismatch.")
    known = (
        person
        and db.execute(
            "SELECT 1 FROM board_identities WHERE person=?", (person["id"],)
        ).fetchone()
    )
    owner = (
        person
        and person["operator"]
        and person["id"] == os.getenv("DARKROOM_BOARD_OWNER")
    )
    if board:
        if pending and (owner or known):
            return board_auth.join_page(
                "Your account changed. Sign in again.", retry=False
            )
        if not owner and not known and not board_auth.human_invitation(path):
            if pending:
                return board_auth.join_page(invalid_invite)
            return start_join(db, address, claims, path)
    elif not allows_login(db, person):
        raise HTTPException(
            403, "This Google account has no invitation to this factory."
        )
    with write(db):
        if (
            pending
            and not db.execute(
                "DELETE FROM board_joins WHERE digest=? AND expires>?",
                (pending["digest"], time.time()),
            ).rowcount
        ):
            return board_auth.join_page(expired_join, retry=False)
        person = invited_person(db, address)
        if person["subject"] not in (None, claims["sub"]):
            raise HTTPException(403, "Google identity mismatch.")
        db.execute(
            "UPDATE people SET subject=?,name=? WHERE id=?",
            (
                claims["sub"],
                str(claims.get("name") or person["name"])[:120],
                person["id"],
            ),
        )
        person = db.execute(
            "SELECT * FROM people WHERE id=?", (person["id"],)
        ).fetchone()
    if board:
        response = board_login(db, person, path, registering=not known and not owner)
    else:
        with write(db):
            response = logged_in(db, person["id"])
    return response


invalid_invite = "Use a current invitation for a person on this site. If yours has expired or was used, ask your teammate for a new one."
expired_join = (
    "Your sign-in has expired. Open the original invitation link and sign in again."
)


def start_join(db, address, claims, path):
    """Keep verified identity briefly, without creating a person or a board session."""
    token = secrets.token_urlsafe(40)
    name = str(claims.get("name") or "")[:120]
    with write(db):
        db.execute(
            "INSERT INTO board_joins VALUES(?,?,?,?,?)",
            (digest(token), address, claims["sub"], name, time.time() + join_ttl),
        )
    response = (
        board_auth.join_page(invalid_invite)
        if path.startswith("/invite/")
        else RedirectResponse(join_path, status_code=303)
    )
    set_cookie(response, join_cookie, token, join_ttl, join_path)
    return response


def pending_join(req, db):
    if not os.getenv("DARKROOM_BOARD_OWNER") or not oauth_ready():
        raise HTTPException(404, "Not found")
    token = req.cookies.get(join_cookie)
    if not token or session(db, req):
        return None
    return db.execute(
        "SELECT * FROM board_joins WHERE digest=? AND expires>?",
        (digest(token), time.time()),
    ).fetchone()


@routes.get(join_path)
def join_screen(req: Request, db=Depends(db_dependency)):
    if not pending_join(req, db):
        return board_auth.join_page(expired_join, retry=False)
    return board_auth.join_page(
        "Google sign-in worked. Paste your invitation within ten minutes to continue.",
        200,
    )


async def pasted_invitation(req: Request):
    if req.headers.get("origin") != public_origin():
        return ""
    if (
        req.headers.get("content-type", "").split(";")[0]
        != "application/x-www-form-urlencoded"
    ):
        return ""
    body = await req.body()
    if len(body) > 2048:
        return ""
    fields = parse.parse_qs(body.decode("ascii", "replace"), keep_blank_values=True)
    if set(fields) != {"invitation"} or len(fields["invitation"]) != 1:
        return ""
    return board_auth.invitation_path(fields["invitation"][0], public_origin())


@routes.post(join_path)
def join_board(
    req: Request, path=Depends(pasted_invitation), db=Depends(db_dependency)
):
    pending = pending_join(req, db)
    if not pending:
        return board_auth.join_page(expired_join, retry=False)
    if not path:
        return board_auth.join_page(invalid_invite)
    claims = dict(email=pending["email"], sub=pending["subject"], name=pending["name"])
    response = complete_sign_in(db, claims, path, pending=pending)
    if response.status_code == 303:
        response.delete_cookie(join_cookie, path=join_path)
    return response


@routes.post("/auth/ticket")
def exchange(body: dict, db=Depends(db_dependency)):
    token = body.get("token")
    if not isinstance(token, str) or len(token) > 200:
        raise HTTPException(400, "Invalid ticket.")
    with write(db):
        row = db.execute(
            "DELETE FROM tickets WHERE digest=? AND expires>? RETURNING user_id",
            (digest(token), time.time()),
        ).fetchone()
        if not row:
            raise HTTPException(
                403, "This one-time operator link has expired or was already used."
            )
        person = db.execute("SELECT * FROM people WHERE id=?", (row[0],)).fetchone()
        if not allows_login(db, person):
            raise HTTPException(403, "Membership expired.")
        return logged_in(db, person["id"], ticket=True)


@routes.post("/auth/logout")
def logout(req: Request, user=Depends(actor), db=Depends(db_dependency)):
    with write(db):
        db.execute(
            "DELETE FROM sessions WHERE digest=?",
            (digest(req.cookies[session_cookie]),),
        )
    response = (
        JSONResponse({"signed_out": True})
        if os.getenv("DARKROOM_BOARD_OWNER")
        else RedirectResponse("/", status_code=303)
    )
    response.delete_cookie(session_cookie)
    response.delete_cookie("paperclip-default.session_token")
    return response


def board_login(db, person, path, *, registering=False):
    native, token = board_auth.sign_in(person, registering=registering)
    with write(db):
        db.execute(
            "INSERT OR IGNORE INTO board_identities VALUES(?,?)", (person["id"], native)
        )
        if not db.execute(
            "SELECT 1 FROM board_identities WHERE person=? AND native_id=?",
            (person["id"], native),
        ).fetchone():
            raise HTTPException(403, "Board identity mismatch.")
        response = logged_in(db, person["id"], native_token=token)
    response.headers["location"] = board_auth.destination(path)
    return response


@routes.get("/auth/board")
def open_board(req: Request, next: str = "/", db=Depends(db_dependency)):
    path = board_auth.destination(next)
    user = session(db, req)
    if not user:
        return RedirectResponse(
            "/auth/login?" + parse.urlencode({"next": path}), status_code=303
        )
    person = db.execute("SELECT * FROM people WHERE id=?", (user["id"],)).fetchone()
    return board_login(db, person, path)


@routes.get("/auth/board-access")
def board_access(req: Request, db=Depends(db_dependency)):
    user = session(db, req)
    if not user:
        raise HTTPException(401, "Sign in to Paperclip.")
    native = req.cookies.get(board_auth.COOKIE)
    if (
        not native
        or not db.execute(
            "SELECT 1 FROM board_sessions WHERE session=? AND cookie_digest=?",
            (digest(req.cookies[session_cookie]), digest(native)),
        ).fetchone()
    ):
        raise HTTPException(403, "Reopen your personal Paperclip session.")
    return {"ok": True}
