"""
Agent 2 — Filter
Scores each job 1-10 using Claude Code CLI.
Skips jobs already scored in previous runs.
Saves a markdown report to output/filter_report.md.
"""

import json
from datetime import datetime
from pathlib import Path

from agents._claude import call_claude, extract_json


SEEN_SCORES_FILE = Path("output/seen_scores.json")
REPORT_FILE = Path("output/filter_report.md")


def load_seen_scores() -> dict:
    """Returns {job_id: score_dict} for previously scored jobs."""
    if SEEN_SCORES_FILE.exists():
        return json.loads(SEEN_SCORES_FILE.read_text())
    return {}


def save_seen_scores(scores: dict):
    SEEN_SCORES_FILE.parent.mkdir(parents=True, exist_ok=True)
    SEEN_SCORES_FILE.write_text(json.dumps(scores, indent=2, ensure_ascii=False))


SCORE_PROMPT = """You are scoring job fit for a candidate. Output ONLY valid JSON, nothing else.

CANDIDATE PROFILE:
- Yutong (Richie) Jin, Auckland NZ, no visa needed
- ME in Human Interface Technology, University of Canterbury (GPA 7.63)
- Skills: C#, Unity, VR (Meta Quest), Python, LLM/TTS/STT, ML, Docker, Kubernetes, R, Java, Swift
- Experience: HITLab NZ research assistant (VR AI agents), WEL Networks software intern, SIAT CAS ML engineer
- Published thesis: VR AI agent user study, N=26, large effect sizes
- Languages: English (fluent), Korean (fluent), Chinese (native)

JOB:
Title: {title}
Company: {company}
Description:
{jd}

SCORING (1-10):
9-10: Near-perfect (Unity/VR/AI/game role, Auckland or remote, reasonable seniority)
7-8: Good match, most skills align
5-6: Partial match, notable gaps
3-4: Poor match
1-2: Wrong domain entirely

Output ONLY this JSON:
{{"score": <int>, "reason": "<2 sentences>", "skill_gaps": ["<gap>"], "strengths": ["<strength>"]}}"""


def score_job(job: dict) -> dict:
    prompt = SCORE_PROMPT.format(
        title=job["title"],
        company=job["company"],
        jd=job["jd"][:3000],
    )
    try:
        raw = call_claude(prompt)
        return extract_json(raw)
    except Exception as e:
        print(f"    [Filter] Error: {e}")
        return {"score": 0, "reason": f"Error: {e}", "skill_gaps": [], "strengths": []}


def save_report(all_jobs: list[dict], passed: list[dict], min_score: int):
    passed_ids = {j["id"] for j in passed}
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [
        f"# Job Filter Report — {date_str}",
        f"\n**Total scored:** {len(all_jobs)} | **Passed (≥{min_score}/10):** {len(passed)} | **Filtered out:** {len(all_jobs) - len(passed)}",
        "\n---\n",
        f"## ✓ Passed ({len(passed)} jobs)\n",
        "| Score | Company | Title | Source | Strengths |",
        "|-------|---------|-------|--------|-----------|",
    ]
    for j in sorted(passed, key=lambda x: x.get("fit_score", 0), reverse=True):
        strengths = ", ".join(j.get("fit_strengths", [])[:2]) or "—"
        source = j.get("source", "")
        lines.append(f"| **{j['fit_score']}/10** | {j['company']} | [{j['title']}]({j['url']}) | {source} | {strengths} |")

    not_passed = [j for j in all_jobs if j["id"] not in passed_ids]
    lines += [
        f"\n## ✗ Filtered Out ({len(not_passed)} jobs)\n",
        "| Score | Company | Title | Reason |",
        "|-------|---------|-------|--------|",
    ]
    for j in sorted(not_passed, key=lambda x: x.get("fit_score", 0), reverse=True):
        reason = j.get("fit_reason", "")[:80]
        lines.append(f"| {j.get('fit_score', '?')}/10 | {j['company']} | {j['title']} | {reason} |")

    lines += [
        "\n---",
        "\n## Job Details (Passed Only)\n",
    ]
    for j in passed:
        gaps = ", ".join(j.get("skill_gaps", [])) or "none"
        lines += [
            f"### [{j['fit_score']}/10] {j['company']} — {j['title']}",
            f"- **Source:** {j['source']}  ",
            f"- **URL:** {j['url']}  ",
            f"- **Apply:** {j.get('apply_email') or j.get('apply_url', 'N/A')}  ",
            f"- **Reason:** {j.get('fit_reason', '')}  ",
            f"- **Skill gaps:** {gaps}  ",
            "",
        ]

    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n[Filter] Report saved → {REPORT_FILE}")


def run(jobs: list[dict], resume: str, min_score: int = 6) -> list[dict]:
    seen_scores = load_seen_scores()
    passed = []
    all_scored = []

    print(f"\n[Filter] Scoring {len(jobs)} jobs via Claude Code...")

    for job in jobs:
        # Re-use previous score if already scored
        if job["id"] in seen_scores:
            cached = seen_scores[job["id"]]
            job["fit_score"] = cached["score"]
            job["fit_reason"] = cached.get("reason", "")
            job["skill_gaps"] = cached.get("skill_gaps", [])
            job["fit_strengths"] = cached.get("strengths", [])
            print(f"  ◎ [{job['fit_score']}/10] {job['company']} — {job['title']} (cached)")
        else:
            result = score_job(job)
            job["fit_score"] = result.get("score", 0)
            job["fit_reason"] = result.get("reason", "")
            job["skill_gaps"] = result.get("skill_gaps", [])
            job["fit_strengths"] = result.get("strengths", [])
            # Save to cache
            seen_scores[job["id"]] = {
                "score": job["fit_score"],
                "reason": job["fit_reason"],
                "skill_gaps": job["skill_gaps"],
                "strengths": job["fit_strengths"],
            }
            mark = "✓" if job["fit_score"] >= min_score else "✗"
            print(f"  {mark} [{job['fit_score']}/10] {job['company']} — {job['title']}")

        if job["fit_score"] >= min_score:
            job["status"] = "filtered_in"
            passed.append(job)
        else:
            job["status"] = "filtered_out"

        all_scored.append(job)

    save_seen_scores(seen_scores)
    save_report(all_scored, passed, min_score)
    print(f"[Filter] {len(passed)}/{len(all_scored)} jobs passed.")
    return passed
