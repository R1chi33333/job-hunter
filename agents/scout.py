"""
Agent 1 — Scout (Fast + Safe)

Strategy:
- Seek: use saved login session (looks like a real logged-in user)
- Indeed: anonymous, listing-only
- Company direct: visit detail pages (few, worth it)
- NO individual job detail page visits for Seek/Indeed
- Random short delays to mimic human browsing
- Full pagination until no new results
- Skip all previously seen job IDs
"""

import json
import re
import time
import random
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout


SEEK_URL   = "https://www.seek.co.nz/{kw}-jobs/in-Auckland?dateRange=14&page={page}"
INDEED_URL = "https://nz.indeed.com/jobs?q={kw}&l=Auckland%2C+Auckland&fromage=14&start={start}"

SEEN_FILE    = Path("output/seen_jobs.json")
SESSION_FILE = Path("config/seek_session.json")


# ── Helpers ────────────────────────────────────────────────────

def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]

def _wait():
    """Short random human-like pause."""
    time.sleep(random.uniform(0.3, 0.8))

def load_seen() -> set:
    if SEEN_FILE.exists():
        return set(json.loads(SEEN_FILE.read_text()).get("ids", []))
    return set()

def save_seen(ids: set):
    SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    SEEN_FILE.write_text(json.dumps({"ids": sorted(ids)}, indent=2))

def _make_job(uid, title, company, url, snippet, source, email="") -> dict:
    return {
        "id": uid, "title": title, "company": company,
        "url": url, "apply_url": url, "apply_email": email,
        "source": source,
        "jd": f"{title}. {company}. {snippet}".strip(". "),
        "jd_snippet": snippet,
        "full_jd_loaded": False,
        "scraped_at": datetime.now().isoformat(),
        "status": "new",
    }


# ── Seek (listing-only, with session cookie) ───────────────────

def scrape_seek(page, keyword: str, seen: set) -> list[dict]:
    jobs = []
    print(f"  [Seek] '{keyword}' → ", end="", flush=True)
    page_num = 1

    while True:
        url = SEEK_URL.format(kw=keyword.replace(" ", "-"), page=page_num)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            _wait()

            # --- Extract job cards from listing page ---
            new_this_page = 0

            # Method 1: article cards with data-automation
            cards = page.query_selector_all('article[data-automation="normalJob"]')

            # Method 2: fallback — any article on the page
            if not cards:
                cards = page.query_selector_all("article")

            for card in cards:
                try:
                    t_el  = card.query_selector('a[data-automation="jobTitle"]')
                    co_el = card.query_selector('[data-automation="advertiser-name"]')
                    d_el  = card.query_selector('[data-automation="jobShortDescription"]')

                    if not t_el:
                        continue

                    title   = t_el.inner_text().strip()
                    company = co_el.inner_text().strip() if co_el else ""
                    snippet = d_el.inner_text().strip() if d_el else ""
                    href    = t_el.get_attribute("href") or ""

                    if not title or not href.startswith("/job/"):
                        continue

                    uid = _slug(f"seek-{company}-{title}")
                    if uid in seen:
                        continue

                    jobs.append(_make_job(
                        uid, title, company,
                        "https://www.seek.co.nz" + href,
                        snippet, "seek"
                    ))
                    seen.add(uid)
                    new_this_page += 1
                except Exception:
                    continue

            # Fallback: just grab title links if no cards found
            if new_this_page == 0 and page_num == 1:
                links = page.query_selector_all('a[data-automation="jobTitle"]')
                for link in links:
                    title = link.inner_text().strip()
                    href  = link.get_attribute("href") or ""
                    if title and href.startswith("/job/"):
                        uid = _slug(f"seek-{keyword}-{title}")
                        if uid not in seen:
                            jobs.append(_make_job(uid, title, "", "https://www.seek.co.nz" + href, "", "seek"))
                            seen.add(uid)
                            new_this_page += 1

            print(f"p{page_num}({new_this_page}) ", end="", flush=True)

            if new_this_page == 0:
                break  # no new results, stop paginating

            page_num += 1
            _wait()

        except PWTimeout:
            print(f"[timeout p{page_num}] ", end="", flush=True)
            break
        except Exception as e:
            print(f"[err p{page_num}] ", end="", flush=True)
            break

    print(f"→ {sum(1 for j in jobs if j['source']=='seek')} jobs")
    return jobs


# ── Indeed (listing-only, anonymous) ──────────────────────────

def scrape_indeed(page, keyword: str, seen: set) -> list[dict]:
    jobs = []
    print(f"  [Indeed] '{keyword}' → ", end="", flush=True)
    page_num = 0

    while True:
        url = INDEED_URL.format(kw=keyword.replace(" ", "+"), start=page_num * 10)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            _wait()

            cards = page.query_selector_all(".job_seen_beacon")
            if not cards:
                break

            new_this_page = 0
            for card in cards:
                try:
                    t_el  = card.query_selector("h2.jobTitle a, h2 a")
                    co_el = card.query_selector('[data-testid="company-name"]')
                    d_el  = card.query_selector('[class*="job-snippet"], [class*="snippet"]')

                    if not t_el:
                        continue

                    title   = t_el.inner_text().strip()
                    company = co_el.inner_text().strip() if co_el else ""
                    snippet = d_el.inner_text().strip() if d_el else ""
                    href    = t_el.get_attribute("href") or ""

                    if not title:
                        continue

                    uid = _slug(f"indeed-{company}-{title}")
                    if uid in seen:
                        continue

                    full_url = "https://nz.indeed.com" + href if href.startswith("/") else href
                    jobs.append(_make_job(uid, title, company, full_url, snippet, "indeed"))
                    seen.add(uid)
                    new_this_page += 1
                except Exception:
                    continue

            print(f"p{page_num+1}({new_this_page}) ", end="", flush=True)

            if new_this_page == 0:
                break

            page_num += 1
            _wait()

        except Exception:
            break

    print(f"→ {len(jobs)} jobs")
    return jobs


# ── Company direct (detail pages, but few companies) ──────────

JOB_KW   = ["developer","engineer","programmer","designer","artist","vr","unity",
            "unreal","game","technical","software","animator","producer","qa","tester","lead","senior","junior"]
NOISE_KW = ["pc gamer","ign","kotaku","polygon","eurogamer","rock paper","press release",
            "blog","news","read more","review","article","interview","preview","trailer","cookie"]

def scrape_company_direct(page, company: dict, seen: set) -> list[dict]:
    jobs = []
    name, url = company["name"], company["careers_url"]
    print(f"  [{name}] ", end="", flush=True)

    try:
        page.goto(url, wait_until="domcontentloaded", timeout=25000)
        _wait()

        visited_urls = set()
        for link in page.query_selector_all("a"):
            try:
                href = link.get_attribute("href") or ""
                text = link.inner_text().strip()
                tl   = text.lower()
                if (any(k in tl for k in JOB_KW)
                        and not any(n in tl for n in NOISE_KW)
                        and 5 < len(text) < 120):
                    full = href if href.startswith("http") else url.rstrip("/") + "/" + href.lstrip("/")
                    uid  = _slug(f"{name}-{text}")
                    if uid not in seen and full not in visited_urls:
                        visited_urls.add(full)
                        try:
                            page.goto(full, wait_until="domcontentloaded", timeout=15000)
                            _wait()
                            body  = page.inner_text("body")[:6000]
                            email = re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", body)
                            jobs.append({**_make_job(uid, text, name, full, body[:500], "company_direct",
                                                      email.group(0) if email else ""),
                                         "jd": body, "full_jd_loaded": True})
                            seen.add(uid)
                        except Exception:
                            pass
            except Exception:
                continue

        print(f"{len(jobs)} jobs")
    except Exception as e:
        print(f"err: {e}")
    return jobs


# ── Lazy full-JD fetcher (used by Writer) ──────────────────────

def fetch_full_jd(job: dict) -> str:
    """Fetch full JD for a single job that only has a snippet. Called by Writer."""
    if job.get("full_jd_loaded"):
        return job["jd"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(job["url"], wait_until="domcontentloaded", timeout=20000)
            time.sleep(0.8)
            jd = ""
            for sel in ['[data-automation="jobAdDetails"]', "#jobDescriptionText"]:
                el = page.query_selector(sel)
                if el:
                    jd = el.inner_text().strip()
                    break
            if not jd:
                jd = page.inner_text("body")[:6000]
            email = re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", jd)
            if email:
                job["apply_email"] = email.group(0)
            browser.close()
            return jd
        except Exception:
            browser.close()
            return job.get("jd", "")


# ── Main ───────────────────────────────────────────────────────

def run(targets: dict, dry_run: bool = False) -> list[dict]:
    seen      = load_seen()
    all_jobs  = []
    keywords  = targets.get("keywords", [])
    platforms = targets.get("platforms", ["seek"])
    companies = targets.get("target_companies", [])

    print(f"  [Scout] {len(seen)} previously seen jobs — skipping those\n")

    with sync_playwright() as pw:
        # Seek: use saved session cookie so we look like a logged-in user
        seek_ctx_kwargs = {}
        if SESSION_FILE.exists():
            seek_ctx_kwargs["storage_state"] = str(SESSION_FILE)

        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )

        # --- Seek (with session) ---
        if "seek" in platforms and not dry_run:
            ctx  = browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                **seek_ctx_kwargs,
            )
            page = ctx.new_page()
            for kw in keywords:
                all_jobs.extend(scrape_seek(page, kw, seen))
            ctx.close()

        # --- Indeed (anonymous) ---
        if "indeed" in platforms and not dry_run:
            ctx  = browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            )
            page = ctx.new_page()
            for kw in keywords[:5]:
                all_jobs.extend(scrape_indeed(page, kw, seen))
            ctx.close()

        # --- Company direct ---
        if "company_direct" in platforms:
            ctx  = browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            )
            page = ctx.new_page()
            for co in companies:
                all_jobs.extend(scrape_company_direct(page, co, seen))
            ctx.close()

        browser.close()

    # Final dedup by id
    seen_ids, deduped = set(), []
    for j in all_jobs:
        if j["id"] not in seen_ids:
            seen_ids.add(j["id"])
            deduped.append(j)

    save_seen(seen | seen_ids)
    print(f"\n[Scout] {len(deduped)} new unique jobs found.")
    return deduped
