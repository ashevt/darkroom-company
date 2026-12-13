"""Validate native connection choices without touching provider credentials."""

from .paperclip import PaperclipError


def personal(binding):
    """Project an installed binding onto Paperclip's per-run selection mode."""
    if (
        not isinstance(binding.get("provider"), str)
        or not binding["provider"]
        or binding.get("method")
        not in {
            "subscription",
            "api_key",
        }
    ):
        raise PaperclipError(
            "Select the provider and sign-in method in Paperclip first."
        )
    return dict(
        mode="responsible_user", provider=binding["provider"], method=binding["method"]
    )


def checked_choice(cid, auth, connections):
    """Never treat a missing personal default as permission to spend a shared grant."""
    if auth.get("mode") == "responsible_user" and auth == personal(auth):
        return "responsible_user"
    if (
        auth.get("mode") == "shared"
        and auth.get("connectionId")
        and auth.get("grantId")
    ):
        for conn in connections:
            if (
                conn.get("companyId") == cid
                and conn.get("status") == "connected"
                and conn.get("ownership") == "shared"
                and conn.get("id") == auth["connectionId"]
                and conn.get("grantId") == auth["grantId"]
                and conn.get("provider") == auth.get("provider")
                and conn.get("method") == auth.get("method")
            ):
                return "shared"
    raise PaperclipError("Check the connection in this company. No automatic fallback.")
