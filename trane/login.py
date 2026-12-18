"""The login: one ASGI gate in front of every route, and the pages it lets through.

Without a session, `/api/*`, `/content/*` and `/audio/*` answer 401 and every other path goes to `/login`. The login
page is plain HTML from here: it needs no app bundle, so it loads in one round trip on a long link. Only the page, its
two fonts and `/logout` pass the gate.
"""

import html
import ipaddress
import os
from http.cookies import SimpleCookie
from urllib.parse import parse_qs

from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from trane import users
from trane.content import ROOT
from trane.v2 import marks as v2_marks

DIST = ROOT / "app" / "dist" / "browser"
API = ("/api/", "/content/", "/audio/")
PUBLIC = {"/login", "/logout"}


def _token(scope) -> str | None:
    for k, v in scope.get("headers", []):
        if k == b"cookie":
            c = SimpleCookie()
            try:
                c.load(v.decode("latin-1"))
            except Exception:  # noqa: BLE001 - a bad cookie header is no session
                return None
            if users.COOKIE in c:
                return c[users.COOKIE].value
    return None


def _font(path: str) -> bool:
    # The login page's own fonts: built, hashed, harmless.
    return path.startswith("/media/") and path.endswith(".woff2") and "/" not in path[len("/media/"):]


class Gate:
    """Pure ASGI, so audio ranges and the Ask event stream pass through untouched."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not users.enabled():
            return await self.app(scope, receive, send)
        path = scope["path"]
        if path in PUBLIC or _font(path):
            return await self.app(scope, receive, send)
        user = await run_in_threadpool(users.session_user, _token(scope))
        if user:
            scope.setdefault("state", {})["user"] = user
            return await self.app(scope, receive, send)
        if path.startswith(API):
            res = JSONResponse({"error": "login"}, status_code=401, headers={"Cache-Control": "no-store"})
        else:
            res = RedirectResponse("/login", status_code=303, headers={"Cache-Control": "no-store"})
        await res(scope, receive, send)


def client_ip(request) -> str:
    """The caller's address. Behind the local proxy, the last X-Forwarded-For hop (the one Caddy appended)."""
    host = request.client.host if request.client else "?"
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = False
    fwd = request.headers.get("x-forwarded-for")
    if local and fwd:
        return fwd.split(",")[-1].strip()
    return host


def _secure(request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def _set_session(res: Response, request, token: str) -> Response:
    res.set_cookie(users.COOKIE, token, max_age=users.SESSION_DAYS * 86400, path="/", httponly=True,
                   secure=_secure(request), samesite="lax")
    return res


def _fonts() -> str:
    faces = []
    for family, stem in (("Oswald", "oswald-latin"), ("Newsreader", "newsreader-latin")):
        hit = sorted(p.name for p in (DIST / "media").glob(f"{stem}-*.woff2") if not p.name.startswith(f"{stem}-ext"))
        if hit:
            faces.append(f'@font-face{{font-family:"{family}";font-weight:400 600;font-display:swap;src:url("/media/{hit[0]}") format("woff2")}}')
    return "".join(faces)


STYLE = """
:root{--bg:#f3efe6;--surface:#faf7f0;--ink:#1b1a17;--muted:#6d675c;--rule:#ddd6c6;--accent:#1f5fa8;--accent-ink:#fff;--bad:#b3261e}
@media (prefers-color-scheme:dark){:root{--bg:#111214;--surface:#18191c;--ink:#ece7dc;--muted:#9a9486;--rule:#2a2b2f;--accent:#6fa3e0;--accent-ink:#0d1117;--bad:#ec6a5a}}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);font:17px/1.5 "Newsreader",Georgia,serif;padding:16px}
main{width:100%;max-width:360px}
h1{font:600 44px/1 "Oswald",sans-serif;letter-spacing:.06em;text-transform:uppercase;margin:0 0 4px}
p.lead{color:var(--muted);margin:0 0 28px}
label{display:block;font:500 13px "Oswald",sans-serif;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:16px 0 6px}
input{width:100%;font:inherit;padding:10px 12px;border:1px solid var(--rule);border-radius:4px;background:var(--surface);color:var(--ink)}
input:focus{outline:2px solid var(--accent);outline-offset:1px}
button{margin-top:24px;width:100%;padding:12px;border:0;border-radius:4px;background:var(--ink);color:var(--bg);font:500 15px "Oswald",sans-serif;letter-spacing:.14em;text-transform:uppercase;cursor:pointer}
.err{color:var(--bad);margin:16px 0 0}
"""


def _page(body: str, status: int = 200) -> HTMLResponse:
    doc = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
        f"<title>Trane</title><style>{_fonts()}{STYLE}</style></head><body><main>{body}</main>"
        # Keep the place in the app: the hash never reaches the server, so the form carries it.
        "<script>var n=document.querySelector('input[name=next]');if(n&&location.hash.startsWith('#/'))n.value=location.hash;</script>"
        "</body></html>"
    )
    return HTMLResponse(doc, status_code=status, headers={"Cache-Control": "no-store"})


def _login_form(error: str = "", name: str = "", status: int = 200) -> HTMLResponse:
    err = f'<p class="err" role="alert">{html.escape(error)}</p>' if error else ""
    return _page(
        '<h1>Trane</h1><p class="lead">A private listening guide. Log in to go on.</p>'
        '<form method="post" action="/login"><input type="hidden" name="next" value="">'
        f'<label for="name">Name</label><input id="name" name="name" autocomplete="username" autocapitalize="none" required value="{html.escape(name)}">'
        '<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required>'
        f"{err}<button>Log in</button></form>",
        status,
    )


def _invite_form(token: str, name: str, error: str = "", status: int = 200) -> HTMLResponse:
    err = f'<p class="err" role="alert">{html.escape(error)}</p>' if error else ""
    return _page(
        f'<h1>Trane</h1><p class="lead">Set a password for <b>{html.escape(name)}</b>. At least {users.MIN_PASSWORD} characters.</p>'
        f'<form method="post" action="/login"><input type="hidden" name="invite" value="{html.escape(token)}"><input type="hidden" name="next" value="">'
        f'<input type="text" name="name" value="{html.escape(name)}" autocomplete="username" hidden>'
        '<label for="password">New password</label><input id="password" name="password" type="password" autocomplete="new-password" required>'
        '<label for="password2">Again</label><input id="password2" name="password2" type="password" autocomplete="new-password" required>'
        f"{err}<button>Set password</button></form>",
        status,
    )


def _next(value: str) -> str:
    # Only a place inside the app: never an outside URL.
    return "/" + value if value.startswith("#/") and "\n" not in value else "/"


async def login_page(request):
    token = request.query_params.get("invite")
    if token:
        name = await run_in_threadpool(users.invitee, token)
        if name is None:
            return _login_form("This link has expired or was used. Ask for a new one.", status=410)
        return _invite_form(token, name)
    return _login_form()


async def login_post(request):
    body = parse_qs((await request.body()).decode("utf-8", "replace"))
    field = lambda k: (body.get(k) or [""])[0]  # noqa: E731
    ip = client_ip(request)
    nxt = _next(field("next"))
    if field("invite"):
        token = field("invite")
        name = await run_in_threadpool(users.invitee, token)
        if name is None:
            return _login_form("This link has expired or was used. Ask for a new one.", status=410)
        if field("password") != field("password2"):
            return _invite_form(token, name, "The two passwords differ.", 400)
        try:
            session = await run_in_threadpool(users.accept, token, field("password"))
        except ValueError as e:
            return _invite_form(token, name, str(e).capitalize() + ".", 400)
        return _set_session(RedirectResponse(nxt, status_code=303), request, session)
    if users.locked(ip):
        return _login_form("Too many tries. Wait 15 minutes.", field("name"), 429)
    session = await run_in_threadpool(users.login, field("name"), field("password"), ip)
    if session is None:
        return _login_form("Wrong name or password.", field("name"), 401)
    return _set_session(RedirectResponse(nxt, status_code=303), request, session)


async def logout(request):
    await run_in_threadpool(users.logout, request.cookies.get(users.COOKIE))
    res = RedirectResponse("/login", status_code=303, headers={"Cache-Control": "no-store"})
    res.delete_cookie(users.COOKIE, path="/", httponly=True, secure=_secure(request), samesite="lax")
    return res


def listener(request) -> str | None:
    """Whose listened marks a request reads and writes: the session's user. With the login off (the home service) it is
    `TRANE_LISTENER`, `marco` by default (trane-a76)."""
    user = request.scope.get("state", {}).get("user")
    if user or users.enabled():
        return user
    return (os.environ.get("TRANE_LISTENER") or "marco").strip().lower() or None


async def me(request):
    """Who is logged in, and the user's listened marks. `auth` is false when the login is off (the home service)."""
    user = listener(request)
    marks = await run_in_threadpool(lambda: v2_marks.view(users.marks(user))) if user else {k: {} for k in users.KINDS}
    # `library`: the user has a Jellyfin user, so the library routes answer (search, ingest). Today only Marco.
    library = bool(await run_in_threadpool(users.jellyfin_user, user))
    return JSONResponse({"auth": users.enabled(), "name": user, "marks": marks, "library": library}, headers={"Cache-Control": "no-store"})

