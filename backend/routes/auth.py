"""Username/password accounts and revocable opaque browser sessions."""
import hashlib
import hmac
import secrets
import time
from collections import deque
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyCookie, APIKeyHeader
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from backend.account_tables import sessions, users

router = APIRouter(prefix="/api/v1/auth")
COOKIE = "gg_session"
TTL = 12 * 3600
operator_header = APIKeyHeader(name="X-Operator-Key", auto_error=False)
session_cookie = APIKeyCookie(name=COOKIE, auto_error=False)
attempts = {}
lock = Lock()


def throttle(request, *, account=None):
    """Bound credential checks by client and intensive requests by signed-in account."""
    now = time.monotonic()
    address = request.client.host if request.client else "local"
    bucket = ("account", account) if account else ("auth", address)
    limit = 30 if account else 12
    retry = HTTPException(429, "Please retry in one minute", headers={"Retry-After": "60"})
    with lock:
        if len(attempts) >= 2048:
            for key in list(attempts):
                if attempts[key][-1] <= now - 60:
                    del attempts[key]
            if bucket not in attempts and len(attempts) >= 2048:
                raise retry
        recent = attempts.setdefault(bucket, deque())
        while recent and recent[0] <= now - 60:
            recent.popleft()
        if len(recent) >= limit:
            raise retry
        recent.append(now)


def password_digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session_user(request):
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 128:
        return None
    with request.app.state.engine.connect() as db:
        return db.execute(select(users.c.id, users.c.username).select_from(users.join(sessions))
            .where(sessions.c.digest == token_digest(token), sessions.c.expires > int(time.time()))).mappings().one_or_none()


def require_user(request: Request, _cookie=Depends(session_cookie)):
    user = session_user(request)
    if user is None:
        raise HTTPException(401, "Sign in to your account")
    return user


def principal(request: Request, key: str | None = Depends(operator_header), _cookie=Depends(session_cookie)):
    if key:
        if not request.app.state.key or not hmac.compare_digest(key.encode(), request.app.state.key):
            raise HTTPException(401, "Invalid demo operator key")
        return None  # Legacy operator has access only to unowned demo runs.
    return require_user(request)["id"]


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: SecretStr = Field(min_length=12, max_length=128)


def issue_session(db, request, response, user_id):
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    db.execute(delete(sessions).where(sessions.c.expires <= now))
    old = request.cookies.get(COOKIE)
    if old:
        db.execute(delete(sessions).where(sessions.c.digest == token_digest(old)))
    db.execute(insert(sessions).values(digest=token_digest(token), user_id=user_id, expires=now + TTL))
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https" or request.url.hostname not in ("localhost","127.0.0.1","::1","testserver"),
                        path="/api/v1")


def encode_password(password):
    salt = secrets.token_hex(16)
    return salt + ":" + password_digest(password, salt)


class Recovery(Credentials):
    recovery_code: SecretStr = Field(min_length=32, max_length=100)


class PasswordChange(BaseModel):
    current_password: SecretStr = Field(min_length=12, max_length=128)
    new_password: SecretStr = Field(min_length=12, max_length=128)


@router.post("/change-password")
def change_password(body: PasswordChange, request: Request, response: Response,
                    user=Depends(require_user)):
    """Rotate the password, recovery code and current session. Revoke all old sessions."""
    throttle(request)
    user_id = user["id"]
    with request.app.state.engine.connect() as db:
        encoded = db.scalar(select(users.c.password_hash).where(users.c.id == user_id))
    if not encoded:
        raise HTTPException(401, "Sign in again")
    salt, expected = encoded.split(":")
    current = body.current_password.get_secret_value()
    if not hmac.compare_digest(password_digest(current, salt), expected):
        raise HTTPException(401, "Incorrect current password")
    new = body.new_password.get_secret_value()
    if new == current:
        raise HTTPException(422, "Choose a different password")
    recovery = secrets.token_urlsafe(32)
    replacement = encode_password(new)
    with request.app.state.engine.begin() as db:
        changed = db.execute(update(users).where(users.c.id == user_id, users.c.password_hash == encoded)
                             .values(password_hash=replacement, recovery_digest=token_digest(recovery)))
        if changed.rowcount != 1 or not db.scalar(select(sessions.c.digest).where(
                sessions.c.digest == token_digest(request.cookies[COOKIE]), sessions.c.user_id == user_id,
                sessions.c.expires > int(time.time()))):
            raise HTTPException(401, "Sign in again")
        db.execute(delete(sessions).where(sessions.c.user_id == user_id))
        issue_session(db, request, response, user_id)
    return {"username": user["username"], "recovery_code": recovery}


@router.post("/logout-all")
def logout_all(request: Request, response: Response, user=Depends(require_user)):
    with request.app.state.engine.begin() as db:
        db.execute(select(users.c.id).where(users.c.id == user["id"]).with_for_update())
        db.execute(delete(sessions).where(sessions.c.user_id == user["id"]))
    response.delete_cookie(COOKIE, path="/api/v1")
    return {"signed_out": True}


@router.post("/recover")
def recover(body: Recovery, request: Request, response: Response):
    throttle(request)
    name = body.username.lower()
    old = token_digest(body.recovery_code.get_secret_value())
    new_code = secrets.token_urlsafe(32)
    with request.app.state.engine.begin() as db:
        user_id = db.scalar(select(users.c.id).where(users.c.username == name, users.c.recovery_digest == old))
        if not user_id:
            raise HTTPException(401, "Invalid username or recovery code")
        changed = db.execute(update(users).where(users.c.id == user_id, users.c.recovery_digest == old)
            .values(password_hash=encode_password(body.password.get_secret_value()), recovery_digest=token_digest(new_code)))
        if changed.rowcount != 1:
            raise HTTPException(401, "Recovery code already used")
        db.execute(delete(sessions).where(sessions.c.user_id == user_id))
        issue_session(db, request, response, user_id)
    return {"username": name, "recovery_code": new_code}


@router.post("/register", status_code=201)
def register(body: Credentials, request: Request, response: Response):
    throttle(request)
    recovery = secrets.token_urlsafe(32)
    encoded = encode_password(body.password.get_secret_value())
    user_id, name = str(uuid4()), body.username.lower()
    try:
        with request.app.state.engine.begin() as db:
            db.execute(insert(users).values(id=user_id, username=name, password_hash=encoded, recovery_digest=token_digest(recovery)))
            issue_session(db, request, response, user_id)
    except IntegrityError:
        raise HTTPException(409, "Choose another username")
    return {"username": name, "recovery_code": recovery}


@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    throttle(request)
    name = body.username.lower()
    with request.app.state.engine.connect() as db:
        user = db.execute(select(users).where(users.c.username == name)).mappings().one_or_none()
    salt, expected = user["password_hash"].split(":") if user else ("00"*16, "00"*32)
    if not hmac.compare_digest(password_digest(body.password.get_secret_value(), salt), expected) or not user:
        raise HTTPException(401, "Invalid username or password")
    with request.app.state.engine.begin() as db:
        # Serialize login with password recovery before issuing a new session.
        current = db.scalar(select(users.c.password_hash).where(users.c.id == user["id"]).with_for_update())
        if current != user["password_hash"]:
            raise HTTPException(401, "Sign in again with the current password")
        issue_session(db, request, response, user["id"])
    return {"username": name}


@router.get("/me")
def me(user=Depends(require_user)):
    return {"username": user["username"]}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if token:
        with request.app.state.engine.begin() as db:
            db.execute(delete(sessions).where(sessions.c.digest == token_digest(token)))
    response.delete_cookie(COOKIE, path="/api/v1")
    return {"signed_out": True}
