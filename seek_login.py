#!/usr/bin/env python3
"""
One-time Seek login helper.
Opens a real Chrome window — log in with Google as usual.
Saves your session so Playwright can reuse it automatically.

Run once: python3 seek_login.py
"""

from pathlib import Path
from playwright.sync_api import sync_playwright

SESSION_FILE = Path("config/seek_session.json")


def main():
    print("Opening Seek login page...")
    print("→ Log in with Google as usual")
    print("→ Once you see your Seek homepage, press ENTER here to save the session\n")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",          # 用真实 Chrome，不是 Playwright 自带的 Chromium
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = ctx.new_page()

        page.goto("https://www.seek.co.nz/oauth/login", wait_until="domcontentloaded")

        input("✓ Log in to Seek in the browser window, then press ENTER here...")

        SESSION_FILE.parent.mkdir(exist_ok=True)
        ctx.storage_state(path=str(SESSION_FILE))
        browser.close()

    print(f"\n✓ Session saved to {SESSION_FILE}")
    print("You won't need to log in again — Playwright will reuse this session.")


if __name__ == "__main__":
    main()
