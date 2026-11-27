import os
import random
import socket
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

CLIENT_NAME = os.environ.get("CLIENT_NAME", "client1")
CLIENT_ROLE = os.environ.get("CLIENT_ROLE", "active").lower()
INTERVAL_MIN = float(os.environ.get("INTERVAL_MIN", "5"))
INTERVAL_MAX = float(os.environ.get("INTERVAL_MAX", "10"))
USERNAME = os.environ.get("USERNAME", "alice")
PASSWORD = os.environ.get("PASSWORD", "LabPassword123")
BANK_URL = os.environ.get("BANK_URL", "http://bank.lab/")
SHOP_URL = os.environ.get("SHOP_URL", "http://shop.lab/")
NEWS_URL = os.environ.get("NEWS_URL", "http://news.lab/")


def ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def resolve_host(hostname: str) -> str:
    return socket.gethostbyname(hostname)


def run_active_cycle() -> None:
    bank_host = urlparse(BANK_URL).hostname or "bank.lab"
    bank_ip = resolve_host(bank_host)

    session = requests.Session()
    resp = session.get(BANK_URL, allow_redirects=True, timeout=5)
    soup = BeautifulSoup(resp.text, "html.parser")

    form = soup.find("form")
    page_url = resp.url
    if form is None:
        link = soup.find("a", href=True)
        if link is None:
            raise RuntimeError(f"No form or login link found at {resp.url}")
        login_page_url = urljoin(resp.url, link["href"])
        login_page = session.get(login_page_url, allow_redirects=True, timeout=5)
        soup = BeautifulSoup(login_page.text, "html.parser")
        form = soup.find("form")
        page_url = login_page.url

    if form is None:
        raise RuntimeError(f"No login form found at {page_url}")

    action = form.get("action") or page_url
    post_url = urljoin(page_url, action)
    post_scheme = urlparse(post_url).scheme.upper()

    post_resp = session.post(
        post_url,
        data={"username": USERNAME, "password": PASSWORD},
        allow_redirects=True,
        timeout=5,
    )
    if not urlparse(post_resp.url).path.endswith("/account"):
        account_url = urljoin(post_url, "/account")
        post_resp = session.get(account_url, allow_redirects=True, timeout=5)

    has_cookie = "session_id" in session.cookies
    print(
        f"[{ts()}] [{CLIENT_NAME}] {bank_host} -> {bank_ip} | "
        f"login_url={post_url} | post_scheme={post_scheme} | "
        f"account={post_resp.status_code} | cookie={has_cookie}",
        flush=True,
    )

    shop_host = urlparse(SHOP_URL).hostname or "shop.lab"
    shop_ip = resolve_host(shop_host)
    shop_resp = session.get(SHOP_URL, allow_redirects=True, timeout=5)
    shop_soup = BeautifulSoup(shop_resp.text, "html.parser")
    shop_form = shop_soup.find("form")
    if shop_form is not None:
        shop_action = urljoin(shop_resp.url, shop_form.get("action") or shop_resp.url)
    else:
        shop_link = shop_soup.find("a", href=True)
        shop_action = urljoin(shop_resp.url, shop_link["href"]) if shop_link else "none"

    print(
        f"[{ts()}] [{CLIENT_NAME}] {shop_host} -> {shop_ip} | "
        f"form_action={shop_action} | status={shop_resp.status_code}",
        flush=True,
    )


def run_control_cycle() -> None:
    shop_host = urlparse(SHOP_URL).hostname or "shop.lab"
    bank_host = urlparse(BANK_URL).hostname or "bank.lab"
    shop_ip = resolve_host(shop_host)
    bank_ip = resolve_host(bank_host)

    resp = requests.get(NEWS_URL, allow_redirects=True, timeout=5)
    soup = BeautifulSoup(resp.text, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else "no-title"

    print(
        f"[{ts()}] [{CLIENT_NAME}] dns: {shop_host}->{shop_ip} {bank_host}->{bank_ip} | "
        f"GET {NEWS_URL} -> {resp.status_code} ({title})",
        flush=True,
    )


def main() -> None:
    # Stagger initial startup briefly so DNS and webserver finish booting
    time.sleep(2)
    while True:
        try:
            if CLIENT_ROLE == "active":
                run_active_cycle()
            else:
                run_control_cycle()
        except Exception as exc:
            print(f"[{ts()}] [{CLIENT_NAME}] WARN: {exc}", flush=True)

        delay = random.uniform(INTERVAL_MIN, INTERVAL_MAX)
        time.sleep(delay)


if __name__ == "__main__":
    main()
