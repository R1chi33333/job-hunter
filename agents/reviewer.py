"""
Agent 4 — Reviewer
QC checks cover letters against 8 criteria via `claude -p`.
Loops back to Writer up to 2 times if letter fails.
No API key needed.
"""

from agents._claude import call_claude, extract_json
from agents import writer as agent_writer


REVIEW_PROMPT_TEMPLATE = """You are a strict cover letter QC reviewer. Evaluate this cover letter against 8 criteria.
Output ONLY valid JSON — no other text.

COMPANY: {company}
JOB TITLE: {title}
JD SNIPPET: {jd}

COVER LETTER TO REVIEW:
{letter}

Check each criterion strictly. A criterion FAILS if it is absent or clearly weak.

Output ONLY this JSON:
{{
  "passed": <true if ALL 8 pass, false otherwise>,
  "criteria": {{
    "HOOK": {{"pass": <bool>, "note": "<brief note>"}},
    "COMPANY_SPECIFIC": {{"pass": <bool>, "note": "<what company product/game was mentioned, or 'missing'>"}},
    "QUANTIFIED": {{"pass": <bool>, "note": "<which metric was used, or 'missing'>"}},
    "PORTFOLIO": {{"pass": <bool>, "note": "<'found' or 'missing'>"}},
    "LENGTH": {{"pass": <bool>, "note": "<word count>"}},
    "NO_AI_CLICHES": {{"pass": <bool>, "note": "<offending phrase if any, or 'clean'>"}},
    "SALUTATION": {{"pass": <bool>, "note": "<salutation used>"}},
    "JD_ALIGNED": {{"pass": <bool>, "note": "<brief note on skill alignment>"}}
  }},
  "overall_feedback": "<2-3 sentences: what needs fixing in a rewrite>"
}}

CRITERIA DEFINITIONS:
1. HOOK: First sentence is specific/impactful. FAILS if starts with "I am writing to apply" or "I am passionate"
2. COMPANY_SPECIFIC: Names the company's specific game, product, or mission. FAILS if generic.
3. QUANTIFIED: Contains at least one real number (d=1.22, 95%, N=26, 6M+ records, etc.)
4. PORTFOLIO: Contains "r1chi33333.github.io"
5. LENGTH: ≤400 words total
6. NO_AI_CLICHES: No "leverage", "synergy", "seamlessly", "passionate about", "dynamic", "hardworking team player", "I am writing to apply"
7. SALUTATION: Specific name or team — NOT "To Whom It May Concern"
8. JD_ALIGNED: Skills/experience matches what JD actually asks for"""


def review_letter(letter: str, job: dict) -> dict:
    prompt = REVIEW_PROMPT_TEMPLATE.format(
        company=job["company"],
        title=job["title"],
        jd=job["jd"][:800],
        letter=letter,
    )
    try:
        raw = call_claude(prompt)
        return extract_json(raw)
    except Exception as e:
        return {"passed": False, "criteria": {}, "overall_feedback": f"Review error: {e}"}


def run(all_jobs: list[dict], passed_jobs: list[dict], resume: str) -> list[dict]:
    print(f"\n[Reviewer] QC checking {len(passed_jobs)} cover letters via Claude Code...")

    for job in passed_jobs:
        letter = job.get("draft_letter", "")
        if not letter:
            job["status"] = "NEEDS_HUMAN_REVIEW"
            job["reviewer_notes"] = "No draft letter found."
            print(f"  ✗ [{job['company']}] No draft — skipping")
            continue

        attempt = 0
        max_attempts = 2
        review = None

        while attempt <= max_attempts:
            review = review_letter(letter, job)
            failed = [k for k, v in review.get("criteria", {}).items() if not v.get("pass")]

            if review.get("passed"):
                print(f"  ✓ [{job['company']}] Approved on attempt {attempt + 1}")
                break

            attempt += 1
            if attempt > max_attempts:
                print(f"  ✗ [{job['company']}] Failed {max_attempts} rewrites → NEEDS_HUMAN_REVIEW")
                print(f"    Failed criteria: {', '.join(failed)}")
                job["status"] = "NEEDS_HUMAN_REVIEW"
                break

            print(f"  ↺ [{job['company']}] Attempt {attempt} failed [{', '.join(failed)}] — rewriting...")
            feedback = review.get("overall_feedback", "")

            # Inject reviewer feedback into the job context for the rewrite
            job["_reviewer_feedback"] = (
                f"PREVIOUS ATTEMPT FAILED. Reviewer feedback:\n{feedback}\n"
                f"Failed criteria: {', '.join(failed)}\nFix ALL of these in the rewrite."
            )
            try:
                # Temporarily add feedback to the JD context
                original_jd = job["jd"]
                job["jd"] = job["_reviewer_feedback"] + "\n\n" + original_jd
                new_letter = agent_writer.write_cover_letter(job, resume)
                job["jd"] = original_jd
                letter = new_letter
                job["draft_letter"] = letter
            except Exception as e:
                job["jd"] = original_jd
                print(f"    Rewrite error: {e}")
                break

        job.pop("_reviewer_feedback", None)
        job["final_letter"] = letter
        job["reviewer_notes"] = review.get("overall_feedback", "") if review else ""
        job["reviewer_criteria"] = review.get("criteria", {}) if review else {}

        if job.get("status") != "NEEDS_HUMAN_REVIEW":
            job["status"] = "qc_passed"

    qc_ok = sum(1 for j in passed_jobs if j.get("status") == "qc_passed")
    print(f"\n[Reviewer] {qc_ok}/{len(passed_jobs)} letters passed QC.")
    return passed_jobs
