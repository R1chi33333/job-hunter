"""
Agent 5 — Sender (Dual-mode)
Mode A: Platform direct submit via Playwright (Seek, Indeed)
Mode B: Email draft output for Gmail MCP (company direct email)

Human must approve each application before this runs.
"""

import json
import time
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout


RECEIPTS_DIR = Path("output/receipts")
SESSION_FILE = Path("config/seek_session.json")


def _save_receipt(job: dict, screenshot: bytes | None = None, notes: str = ""):
    RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
    receipt = {
        "job_id": job["id"],
        "company": job["company"],
        "title": job["title"],
        "source": job["source"],
        "submitted_at": datetime.now().isoformat(),
        "apply_url": job.get("apply_url", ""),
        "apply_email": job.get("apply_email", ""),
        "notes": notes,
    }
    receipt_path = RECEIPTS_DIR / f"{job['id']}.json"
    receipt_path.write_text(json.dumps(receipt, indent=2))
    if screenshot:
        (RECEIPTS_DIR / f"{job['id']}.png").write_bytes(screenshot)
    return receipt_path


def submit_seek(page, job: dict, profile: dict, resume_pdf: Path) -> bool:
    """Submit application directly on Seek via Playwright."""
    print(f"  [Sender/Seek] Opening apply page: {job['apply_url']}")
    try:
        page.goto(job["apply_url"], wait_until="domcontentloaded", timeout=30000)
        time.sleep(2)

        # Session cookie handles auth — if redirected to login, session expired
        if "login" in page.url or "signin" in page.url:
            print("  ✗ Seek session expired. Run: python3 seek_login.py")
            return False

        # Upload resume
        resume_input = page.query_selector('input[type="file"]')
        if resume_input and resume_pdf.exists():
            resume_input.set_input_files(str(resume_pdf))
            print("  → Resume uploaded")
            time.sleep(1)

        # Fill cover letter textarea
        letter = job.get("final_letter", job.get("draft_letter", ""))
        cover_textarea = page.query_selector('textarea[name*="cover"], textarea[placeholder*="cover"], textarea[data-automation*="cover"]')
        if not cover_textarea:
            # Broader search
            textareas = page.query_selector_all("textarea")
            for ta in textareas:
                placeholder = ta.get_attribute("placeholder") or ""
                if "cover" in placeholder.lower() or "letter" in placeholder.lower():
                    cover_textarea = ta
                    break

        if cover_textarea and letter:
            cover_textarea.fill(letter)
            print("  → Cover letter filled")
            time.sleep(1)

        # Take screenshot before submit
        screenshot = page.screenshot()

        # Find and click submit — DO NOT auto-click in test mode
        submit_btn = page.query_selector('button[type="submit"], button[data-automation*="submit"]')
        if submit_btn:
            print("  → Submit button found. Clicking...")
            submit_btn.click()
            page.wait_for_load_state("networkidle", timeout=15000)
            time.sleep(2)
            screenshot_after = page.screenshot()
            _save_receipt(job, screenshot_after, notes="Submitted via Playwright on Seek")
            print(f"  ✓ Application submitted to {job['company']} on Seek!")
            return True
        else:
            _save_receipt(job, screenshot, notes="Submit button not found — manual submission needed")
            print("  ✗ Could not find submit button. Screenshot saved for manual completion.")
            return False

    except PWTimeout:
        print(f"  ✗ Timeout submitting to {job['company']}")
        return False
    except Exception as e:
        print(f"  ✗ Error submitting to {job['company']}: {e}")
        return False


def generate_email_draft(job: dict, profile: dict) -> str:
    """Generate email draft and Claude Code command for Gmail MCP sending."""
    letter = job.get("final_letter", job.get("draft_letter", ""))
    subject = f"{job['title']} Application — Yutong (Richie) Jin"
    to_email = job.get("apply_email", "careers@" + job["company"].lower().replace(" ", "") + ".com")
    sig = profile.get("email_signature", "Yutong (Richie) Jin")

    draft = f"""TO: {to_email}
SUBJECT: {subject}

{letter}

---
{sig}
"""
    return draft


def get_gmail_send_command(job: dict, profile: dict, resume_pdf: Path) -> str:
    """Returns the Claude Code command to paste into chat to send the email via Gmail MCP."""
    letter = job.get("final_letter", job.get("draft_letter", ""))
    subject = f"{job['title']} Application — Yutong (Richie) Jin"
    to_email = job.get("apply_email", "")
    sig = profile.get("email_signature", "Yutong (Richie) Jin")
    full_body = f"{letter}\n\n---\n{sig}"

    cmd = f"""Please send an email using Gmail with these details:
To: {to_email}
Subject: {subject}
Body:
{full_body}

Attach the file: {resume_pdf}"""
    return cmd


def run_single(job: dict, profile: dict, resume_pdf: Path, test_mode: bool = False) -> bool:
    """Submit one approved job. Returns True on success."""
    source = job.get("source", "")
    final_letter = job.get("final_letter", job.get("draft_letter", ""))

    if not final_letter:
        print(f"  ✗ No cover letter found for {job['company']} — {job['title']}")
        return False

    # Mode B: Email direct — generate draft + Claude Code command
    if job.get("apply_email") and source in ("company_direct", "rocketwerkz"):
        draft = generate_email_draft(job, profile)
        draft_path = Path("output") / "letters" / f"{job['id']}_email_draft.txt"
        draft_path.write_text(draft)

        cmd = get_gmail_send_command(job, profile, resume_pdf)
        cmd_path = Path("output") / "letters" / f"{job['id']}_gmail_command.txt"
        cmd_path.write_text(cmd)

        print(f"\n{'='*60}")
        print(f"  [Sender/Email] Email draft → {draft_path}")
        print(f"\n  ── Copy this command into Claude Code chat to send via Gmail ──")
        print(f"\n{cmd}")
        print(f"\n{'='*60}")
        _save_receipt(job, notes="Email draft generated — pending Gmail MCP send")
        return True

    # Mode A: Platform direct submit
    if source in ("seek", "indeed") and not test_mode:
        if not SESSION_FILE.exists():
            print("  ✗ No Seek session found. Run first: python3 seek_login.py")
            return False
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
            ctx = browser.new_context(
                storage_state=str(SESSION_FILE),
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            )
            page = ctx.new_page()
            result = submit_seek(page, job, profile, resume_pdf)
            browser.close()
        return result

    if test_mode:
        print(f"  [TEST MODE] Would submit to {job['company']} via {source}")
        print(f"  Letter preview (first 200 chars): {final_letter[:200]}...")
        return True

    # Fallback: generate email draft
    draft = generate_email_draft(job, profile)
    draft_path = Path("output") / "letters" / f"{job['id']}_email_draft.txt"
    draft_path.write_text(draft)
    print(f"  [Sender/Fallback] Email draft saved: {draft_path}")
    return True
