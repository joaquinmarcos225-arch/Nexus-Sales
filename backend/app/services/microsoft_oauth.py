"""Microsoft Entra ID OAuth 2.0 — Outlook mail + Calendar vía Microsoft Graph."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
import urllib.parse
from typing import Any

import httpx

MICROSOFT_AUTH_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
MICROSOFT_TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
GRAPH_ME_URL = "https://graph.microsoft.com/v1.0/me"

DEFAULT_SCOPES = (
    "offline_access",
    "openid",
    "profile",
    "email",
    "User.Read",
    "Mail.ReadWrite",
    "Mail.Send",
    "Calendars.ReadWrite",
)


def _clean_env(raw: str | None) -> str:
    return (raw or "").strip().strip('"').strip("'").replace("\r", "").strip().lstrip("\ufeff")


def _client_id() -> str:
    v = _clean_env(os.getenv("MICROSOFT_CLIENT_ID"))
    if not v:
        raise RuntimeError("MICROSOFT_CLIENT_ID no configurado")
    return v


def _client_secret() -> str:
    v = _clean_env(os.getenv("MICROSOFT_CLIENT_SECRET"))
    if not v:
        raise RuntimeError("MICROSOFT_CLIENT_SECRET no configurado")
    return v


def _redirect_uri() -> str:
    v = _clean_env(os.getenv("MICROSOFT_REDIRECT_URI"))
    if not v:
        raise RuntimeError("MICROSOFT_REDIRECT_URI no configurado")
    return v


def _state_secret() -> bytes:
    raw = (
        os.getenv("MICROSOFT_OAUTH_STATE_SECRET")
        or os.getenv("GOOGLE_OAUTH_STATE_SECRET")
        or os.getenv("MICROSOFT_CLIENT_SECRET")
        or ""
    ).strip()
    if not raw:
        raise RuntimeError(
            "Definí MICROSOFT_OAUTH_STATE_SECRET (o GOOGLE_OAUTH_STATE_SECRET) para firmar el state OAuth.",
        )
    return raw.encode("utf-8")


def oauth_is_configured() -> bool:
    try:
        _client_id()
        _client_secret()
        _redirect_uri()
        _state_secret()
        return True
    except RuntimeError:
        return False


def oauth_configuration_error() -> str | None:
    try:
        _client_id()
        _client_secret()
        _redirect_uri()
        _state_secret()
        return None
    except RuntimeError as e:
        return str(e)


def _integrations_path() -> str:
    return "/configuracion/integraciones"


def frontend_redirect_success() -> str:
    base = (os.getenv("NEXUS_FRONTEND_URL") or "http://127.0.0.1:5173").rstrip("/")
    return f"{base}{_integrations_path()}?microsoft=connected"


def frontend_redirect_error(code: str, detail: str = "") -> str:
    base = (os.getenv("NEXUS_FRONTEND_URL") or "http://127.0.0.1:5173").rstrip("/")
    q = urllib.parse.urlencode({"microsoft_error": code, "msg": detail[:200]})
    return f"{base}{_integrations_path()}?{q}"


def encode_oauth_state(company_id: int, user_id: int) -> str:
    iat = int(time.time())
    msg = f"{company_id}:{user_id}:{iat}"
    sig = hmac.new(_state_secret(), msg.encode("utf-8"), hashlib.sha256).hexdigest()
    token = f"{msg}:{sig}"
    return base64.urlsafe_b64encode(token.encode("utf-8")).decode("utf-8")


def decode_oauth_state(state: str, *, max_age_sec: int = 900) -> tuple[int, int]:
    try:
        token = base64.urlsafe_b64decode(state.encode("utf-8")).decode("utf-8")
        msg, sig = token.rsplit(":", 1)
        company_s, user_s, iat_s = msg.split(":", 2)
        company_id = int(company_s)
        user_id = int(user_s)
        iat = int(iat_s)
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError("state inválido") from e
    if int(time.time()) - iat > max_age_sec:
        raise ValueError("state expirado")
    expected = hmac.new(_state_secret(), msg.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise ValueError("state corrupto")
    return company_id, user_id


def build_authorization_url(*, state: str) -> str:
    scope = " ".join(DEFAULT_SCOPES)
    params = {
        "client_id": _client_id(),
        "redirect_uri": _redirect_uri(),
        "response_type": "code",
        "response_mode": "query",
        "scope": scope,
        "state": state,
        "prompt": "consent",
    }
    return f"{MICROSOFT_AUTH_URL}?{urllib.parse.urlencode(params)}"


def exchange_code_for_tokens(code: str) -> dict[str, Any]:
    data = {
        "code": code,
        "client_id": _client_id(),
        "client_secret": _client_secret(),
        "redirect_uri": _redirect_uri(),
        "grant_type": "authorization_code",
        "scope": " ".join(DEFAULT_SCOPES),
    }
    with httpx.Client(timeout=30.0) as client:
        res = client.post(MICROSOFT_TOKEN_URL, data=data)
        res.raise_for_status()
        return res.json()


def refresh_access_token(refresh_token: str) -> dict[str, Any]:
    data = {
        "client_id": _client_id(),
        "client_secret": _client_secret(),
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
        "scope": " ".join(DEFAULT_SCOPES),
    }
    with httpx.Client(timeout=30.0) as client:
        res = client.post(MICROSOFT_TOKEN_URL, data=data)
        res.raise_for_status()
        return res.json()


def fetch_microsoft_user_email(access_token: str) -> str | None:
    with httpx.Client(timeout=20.0) as client:
        res = client.get(
            GRAPH_ME_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            params={"$select": "mail,userPrincipalName"},
        )
        res.raise_for_status()
        body = res.json()
        mail = (body.get("mail") or "").strip()
        if mail:
            return mail
        upn = (body.get("userPrincipalName") or "").strip()
        return upn or None