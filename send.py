#!/usr/bin/env python3
"""
Job Hunter — Sender CLI
Triggers application submission for approved jobs.

Usage:
  python3 send.py --job <job_id>         # Submit one specific job
  python3 send.py --all-approved         # Submit all qc_passed jobs
  python3 send.py --test-seek            # Test Seek flow (no actual submit)
  python3 send.py --test-email           # Generate email draft, send to yourself
  python3 send.py --list                 # List all ready-to-send jobs
"""

import argparse
import json
import sys
from pathlib import Path
from glob import glob

from agents import sender as agent_sender


def load_config(path: str) -> dict:
    return json.loads(Path(path).read_text())


def load_latest_jobs() -> list[dict]:
    files = sorted(Path("output/jobs").glob("*_final.json"), reverse=True)
    if not files:
        files = sorted(Path("output/jobs").glob("*.json"), reverse=True)
    if not files:
        return []
    return json.loads(files[0].read_text())


def find_job(jobs: list[dict], job_id: str) -> dict | None:
    for j in jobs:
        if j["id"] == job_id or job_id in j["id"]:
            return j
    return None


def list_ready_jobs(jobs: list[dict]):
    ready = [j for j in jobs if j.get("status") == "qc_passed"]
    needs_review = [j for j in jobs if j.get("status") == "NEEDS_HUMAN_REVIEW"]

    print(f"\n{'='*60}")
    print("READY TO SEND")
    print(f"{'='*60}")
    if ready:
        for j in ready:
            letter_file = Path("output/letters") / f"{j['id']}_final.md"
            print(f"  ID: {j['id']}")
            print(f"  {j['company']} — {j['title']}")
            print(f"  Score: {j.get('fit_score', '?')}/10 | Source: {j['source']}")
            send_via = j.get('apply_email') or j.get('apply_url', 'N/A')
            print(f"  Send via: {send_via}")
            print(f"  Letter: {'✓ exists' if letter_file.exists() else '✗ missing'}")
            print()
    else:
        print("  No jobs ready to send. Run main.py first.")

    if needs_review:
        print(f"\n⚠ NEEDS YOUR REVIEW ({len(needs_review)} jobs):")
        for j in needs_review:
            print(f"  {j['company']} — {j['title']}: {j.get('reviewer_notes', '')[:80]}")

    print(f"{'='*60}")


def confirm(prompt: str) -> bool:
    try:
        answer = input(f"\n{prompt} [y/N] ").strip().lower()
        return answer == "y"
    except (EOFError, KeyboardInterrupt):
        return False


def main():
    parser = argparse.ArgumentParser(description="Job Hunter Sender")
    parser.add_argument("--job", metavar="JOB_ID", help="Submit a specific job by ID")
    parser.add_argument("--all-approved", action="store_true", help="Submit all qc_passed jobs")
    parser.add_argument("--test-seek", action="store_true", help="Test Seek flow without submitting")
    parser.add_argument("--test-email", action="store_true", help="Generate and preview email draft")
    parser.add_argument("--list", action="store_true", help="List all ready jobs")
    args = parser.parse_args()

    profile = load_config("config/profile.json")
    resume_pdf = Path("config/Richie_Jin_Resume.pdf")
    jobs = load_latest_jobs()

    if not jobs:
        print("ERROR: No jobs found. Run main.py first.")
        sys.exit(1)

    if args.list:
        list_ready_jobs(jobs)
        return

    if args.test_seek:
        ready = [j for j in jobs if j.get("status") == "qc_passed" and j.get("source") == "seek"]
        if not ready:
            print("No Seek jobs ready. Using first available job for test.")
            ready = jobs[:1]
        print(f"\n[TEST MODE] Seek submission test for: {ready[0]['company']} — {ready[0]['title']}")
        agent_sender.run_single(ready[0], profile, resume_pdf, test_mode=True)
        return

    if args.test_email:
        ready = [j for j in jobs if j.get("apply_email")]
        if not ready:
            print("No jobs with email found. Using first available job.")
            ready = jobs[:1]
        print(f"\n[TEST MODE] Email draft for: {ready[0]['company']} — {ready[0]['title']}")
        draft = agent_sender.generate_email_draft(ready[0], profile)
        print(f"\n{'='*60}")
        print(draft)
        print(f"{'='*60}")
        return

    if args.job:
        job = find_job(jobs, args.job)
        if not job:
            print(f"ERROR: Job '{args.job}' not found in latest run.")
            print("Run: python3 send.py --list")
            sys.exit(1)

        print(f"\nAbout to submit:")
        print(f"  Company: {job['company']}")
        print(f"  Role:    {job['title']}")
        print(f"  Via:     {job.get('apply_email') or job.get('apply_url', 'N/A')}")
        print(f"  Status:  {job.get('status')}")

        letter_preview = (job.get("final_letter") or job.get("draft_letter", ""))[:300]
        print(f"\n  Letter preview:\n  {letter_preview}...\n")

        if not confirm("Send this application?"):
            print("Cancelled.")
            return

        success = agent_sender.run_single(job, profile, resume_pdf)
        if success:
            job["status"] = "submitted"
            print(f"\n✓ Application sent for {job['company']} — {job['title']}")
        else:
            print(f"\n✗ Submission failed. Check output/receipts/ for details.")
        return

    if args.all_approved:
        ready = [j for j in jobs if j.get("status") == "qc_passed"]
        if not ready:
            print("No qc_passed jobs found. Check output/jobs/ and output/letters/")
            return

        list_ready_jobs(jobs)
        if not confirm(f"Submit ALL {len(ready)} approved jobs?"):
            print("Cancelled.")
            return

        for job in ready:
            print(f"\n→ Submitting: {job['company']} — {job['title']}")
            success = agent_sender.run_single(job, profile, resume_pdf)
            job["status"] = "submitted" if success else "submit_failed"

        submitted = sum(1 for j in ready if j.get("status") == "submitted")
        print(f"\n✓ Submitted {submitted}/{len(ready)} applications.")
        return

    # Default: show help
    parser.print_help()
    print("\nQuick start:")
    print("  python3 send.py --list")
    print("  python3 send.py --job <job_id>")


if __name__ == "__main__":
    main()
