"""
Agent 3 — Writer
Generates tailored cover letters using `claude -p` (Claude Code CLI).
No API key needed.
"""

from agents._claude import call_claude


WRITE_PROMPT_TEMPLATE = """Write a cover letter for this job application. Output ONLY the cover letter text — no explanation, no preamble, no headers.

APPLICANT: Yutong (Richie) Jin (goes by Richie)
EMAIL: richiejyt@gmail.com | PHONE: +64 027 292 2743 | LOCATION: Auckland, NZ
PORTFOLIO: https://r1chi33333.github.io | GITHUB: https://github.com/R1chi33333

KEY BACKGROUND:
- ME in Human Interface Technology, University of Canterbury (GPA 7.63)
- Thesis: "One Soul, Many Forms" — VR AI agents study:
  - Rapport: d=1.22 (p=.005), Credibility: d=1.13 (p=.008), N=26, between-subjects
- Skills: C#, Unity, VR (Meta Quest 3), Python, LLM/TTS/STT, ML, Docker, Kubernetes, R
- HITLab NZ research assistant | WEL Networks intern | SIAT CAS ML engineer
- Trilingual: English (fluent), Korean (fluent), Chinese (native)

THREE PROJECTS:
1. FIREBOY — VR Escape Room: abstract flame AI agent with LLM adaptive hints (Unity/C#)
2. THE WORLD BEYOND — collaborative shooter: embodied alien "Oppy", identity continuity design
3. WHISPERER — voice-only navigation: zero-visual agent, Meta Voice SDK + STT/TTS

JOB APPLYING TO:
Company: {company}
Title: {title}
Source: {source}
Fit score: {score}/10
Strengths vs this JD: {strengths}
Gaps to reframe: {gaps}

JOB DESCRIPTION:
{jd}

COVER LETTER RULES — FOLLOW ALL:
Structure: 4 paragraphs, ≤400 words total
1. HOOK — First sentence must be specific and impactful. NOT "I am writing to apply for...". Frame around what the company does that connects to your research/work.
2. WHY ME — 2-3 concrete evidence points matching THIS specific JD. Use project names, numbers.
3. WHY THEM — Name this company's specific game/product. Show you know their work.
4. CTA — Short, confident close. One sentence asking for an interview.

Tone: conversational but professional. Not stiff. Write like a real human, not an AI.
Salutation: "Dear [Team Name] Team," or "Dear Hiring Manager," (use the company name if possible)
Must include: at least ONE number/metric, portfolio URL https://r1chi33333.github.io
Forbidden words/phrases: "I am writing to apply", "passionate about", "leverage", "synergy", "seamlessly", "dynamic", "hardworking team player", "To Whom It May Concern"
Sign-off: "Best regards,\\nYutong (Richie) Jin"

Output ONLY the cover letter. Nothing else."""


def _ensure_full_jd(job: dict):
    """If job only has a snippet, fetch the full JD before writing."""
    if not job.get("full_jd_loaded") and len(job.get("jd", "")) < 300:
        from agents.scout import fetch_full_jd
        print(f"    (fetching full JD for {job['company']}...)", end=" ", flush=True)
        full = fetch_full_jd(job)
        if full:
            job["jd"] = full
            job["full_jd_loaded"] = True


def write_cover_letter(job: dict, resume: str) -> str:
    prompt = WRITE_PROMPT_TEMPLATE.format(
        company=job["company"],
        title=job["title"],
        source=job["source"],
        score=job.get("fit_score", "?"),
        strengths=", ".join(job.get("fit_strengths", [])) or "N/A",
        gaps=", ".join(job.get("skill_gaps", [])) or "none",
        jd=job["jd"][:3000],
    )
    return call_claude(prompt)


def run(jobs: list[dict], resume: str) -> list[dict]:
    print(f"\n[Writer] Writing cover letters for {len(jobs)} jobs via Claude Code...")
    for job in jobs:
        print(f"  → {job['company']} — {job['title']}")
        try:
            _ensure_full_jd(job)
            letter = write_cover_letter(job, resume)
            job["draft_letter"] = letter
            job["status"] = "draft_written"
            print(f"    ✓ {len(letter.split())} words")
        except Exception as e:
            print(f"    ✗ Failed: {e}")
            job["draft_letter"] = ""
            job["status"] = "write_failed"
    return jobs
