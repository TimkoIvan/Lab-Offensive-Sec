import html
import os
import secrets
import sqlite3
from flask import Flask, make_response, redirect, request

app = Flask(__name__)
DB_PATH = os.environ.get("SESSION_DB_PATH", "/tmp/lab_sessions.db")


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, username TEXT NOT NULL)"
        )
        conn.commit()


def save_session(token: str, username: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sessions (token, username) VALUES (?, ?)",
            (token, username),
        )
        conn.commit()


def get_session_user(token: str) -> str | None:
    if not token:
        return None
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT username FROM sessions WHERE token = ?", (token,)
        ).fetchone()
    return row[0] if row else None


init_db()


@app.get("/")
def index():
    host = request.host.split(":")[0].lower()

    if host == "news.lab":
        return """<!doctype html>
<html>
<head><title>Lab News</title></head>
<body>
  <h1>Lab Daily News</h1>
  <p>Headline: Campus network simulation environment is operational.</p>
</body>
</html>
"""

    if host == "shop.lab":
        return """<!doctype html>
<html>
<head><title>Lab Shop</title></head>
<body>
  <h1>Lab Shop</h1>
  <p>Browse our catalog over HTTP, then sign in securely to checkout.</p>
  <p><a href="https://shop.lab/login">Sign In to Checkout</a></p>
  <form action="https://shop.lab/login" method="POST">
    <label>Username: <input type="text" name="username" value="alice"></label><br>
    <label>Password: <input type="password" name="password" value="LabPassword123"></label><br>
    <button type="submit">Login</button>
  </form>
</body>
</html>
"""

    return """<!doctype html>
<html>
<head><title>Lab Bank</title></head>
<body>
  <h1>Lab Bank Portal</h1>
  <p>Welcome to Lab Bank. Please proceed to sign in.</p>
  <p><a href="/login">Sign In</a></p>
</body>
</html>
"""


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return """<!doctype html>
<html>
<head><title>Lab Sign In</title></head>
<body>
  <h1>Sign In</h1>
  <form action="/login" method="POST">
    <label>Username: <input type="text" name="username"></label><br>
    <label>Password: <input type="password" name="password"></label><br>
    <button type="submit">Log In</button>
  </form>
</body>
</html>
"""

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if not username or not password:
        return "Missing username or password", 400

    token = secrets.token_urlsafe(24)
    save_session(token, username)

    is_https = request.headers.get("X-Forwarded-Proto", "http").lower() == "https"
    resp = make_response(redirect("/account", code=302))
    resp.set_cookie(
        "session_id",
        token,
        path="/",
        httponly=True,
        secure=is_https,
        samesite="Lax",
    )
    return resp


@app.get("/account")
def account():
    token = request.cookies.get("session_id", "")
    user = get_session_user(token)
    if not user:
        return redirect("/login", code=302)

    safe_user = html.escape(user)
    return f"""<!doctype html>
<html>
<head><title>Account Summary</title></head>
<body>
  <h1>Account Overview</h1>
  <p>Signed in as: <strong>{safe_user}</strong></p>
  <p>Checking Balance: EUR 4,250.00</p>
</body>
</html>
"""
