"""AI Placement Assistant orchestration.

Two modes share the same permission-scoped tools (app/ai/tools.py):
- llm:   Claude decides which tools to call (function calling), then answers only from the tool results.
- rules: no API key configured. Keyword intent routing picks the tools and answers are rendered from templates.
Either way, every fact comes from the database and the answer carries the records it was built from.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools import TOOLS, run_tool
from app.core.config import get_settings
from app.models.user import User

log = logging.getLogger("assistant")
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"

SYSTEM = """You are the AI Placement Assistant of the IIPS DAVV placement portal, talking to {name} (role: {role}).
Today is {today}.

Rules:
- Answer ONLY from tool results. Call tools for anything about companies, roles, packages, deadlines, eligibility,
  applications, announcements or statistics. Never guess dates, packages, companies or eligibility.
- If the tools return nothing relevant, say plainly that the portal has no record of it and suggest asking the
  placement cell. Do not fill gaps with general knowledge about companies.
- Prefer the most recent records; mention dates in a readable form (e.g. 28 Dec 2026).
- You can only see this user's own applications and profile. Never claim to know other students' data.
- Be concise: short paragraphs or bullet lists, markdown allowed, no tables wider than 4 columns.
- For general preparation advice you may add brief generic tips, clearly marked as general advice."""


# ---------------------------------------------------------------- shared helpers


def _dedupe_sources(sources: list[dict]) -> list[dict]:
    seen, out = set(), []
    for s in sources:
        key = (s.get("type"), s.get("id"), s.get("label"))
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out[:8]


def _fmt_date(iso: str | None) -> str:
    if not iso:
        return "no date"
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y, %I:%M %p")
    except ValueError:
        return iso


# ---------------------------------------------------------------- LLM mode


async def _llm_answer(messages: list[dict], db: AsyncSession, user: User) -> dict:
    s = get_settings()
    tools = [{"name": n, "description": t["description"], "input_schema": t["schema"]} for n, t in TOOLS.items()]
    system = SYSTEM.format(name=user.full_name, role=user.role.value, today=datetime.now(timezone.utc).strftime("%d %b %Y"))
    convo = [{"role": m["role"], "content": m["content"]} for m in messages]
    sources: list[dict] = []
    used: list[str] = []
    headers = {"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    async with httpx.AsyncClient(timeout=60) as client:
        for _ in range(s.ai_max_tool_rounds + 1):
            resp = await client.post(
                ANTHROPIC_URL,
                headers=headers,
                json={"model": s.ai_model, "max_tokens": 1200, "system": system, "tools": tools, "messages": convo},
            )
            resp.raise_for_status()
            data = resp.json()
            blocks = data.get("content", [])
            calls = [b for b in blocks if b.get("type") == "tool_use"]
            if data.get("stop_reason") != "tool_use" or not calls:
                text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
                return {"answer": text or "I couldn't form an answer.", "sources": _dedupe_sources(sources), "tools_used": used, "mode": "llm"}
            convo.append({"role": "assistant", "content": blocks})
            results = []
            for call in calls:
                out = await run_tool(call["name"], call.get("input"), db, user)
                used.append(call["name"])
                sources.extend(out.get("sources", []))
                payload = {k: v for k, v in out.items() if k != "sources"}
                results.append({"type": "tool_result", "tool_use_id": call["id"], "content": json.dumps(payload, default=str)[:12000]})
            convo.append({"role": "user", "content": results})
    return {"answer": "That needed too many lookups. Please ask a narrower question.", "sources": _dedupe_sources(sources), "tools_used": used, "mode": "llm"}


# ---------------------------------------------------------------- rules mode

SKILL_WORDS = ["ai/ml", "machine learning", "ml", "ai", "python", "java", "frontend", "front-end", "backend",
               "back-end", "full stack", "full-stack", "data", "react", "node", "devops", "cloud", "testing", "android"]


def classify(question: str) -> list[tuple[str, dict]]:
    """Map a question to tool calls. Pure function, unit-tested."""
    q = question.lower()
    calls: list[tuple[str, dict]] = []
    company = None
    m = re.search(r"(?:eligible|eligibility)\s+(?:for|at|in)\s+([a-z0-9&.\- ]{2,40})", q)
    if m:
        company = m.group(1).strip(" ?.")
    if company and re.search(r"\b(am i|my|me)\b", q):
        calls.append(("check_eligibility", {"company": company}))
    if re.search(r"\b(my application|application status|applied|my status)\b", q):
        calls.append(("my_applications", {}))
    if re.search(r"\b(deadline|last date|due|upcoming|interview|test|this week|next week)\b", q):
        days = 7 if "week" in q else 30 if "month" in q else 14
        calls.append(("upcoming_deadlines", {"days": days}))
    if re.search(r"\b(open|currently accepting|apply now|forms?|match|eligible companies|which companies .* eligible)\b", q) and not company:
        calls.append(("open_applications", {}))
    if re.search(r"\b(announcement|notice|news|published|latest update)\b", q):
        calls.append(("recent_announcements", {}))
    if re.search(r"\b(average|highest|package|ctc|lpa|statistic|stats|trend|most (offered|frequent)|frequently|sector)\b", q):
        calls.append(("placement_stats", {}))
    if re.search(r"\b(profile|my cgpa|my details|complete)\b", q):
        calls.append(("my_profile", {}))
    skill = next((w for w in SKILL_WORDS if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", q)), None)
    if re.search(r"\b(compan(y|ies)|role|hiring|recruit|visit|job|developer|engineer)\b", q) or skill:
        if skill:
            calls.append(("search_companies", {"skill": {"ai": "ai", "ml": "machine learning"}.get(skill, skill).replace("front-end", "frontend").replace("back-end", "backend")}))
        elif not any(c[0] in ("placement_stats", "check_eligibility") for c in calls):
            calls.append(("search_companies", {}))
    if not calls or re.search(r"\b(document|prepare|preparation|process|round|tips|how)\b", q):
        calls.append(("search_knowledge", {"query": question}))
    seen, unique = set(), []
    for name, args in calls:
        if name not in seen:
            seen.add(name)
            unique.append((name, args))
    return unique[:4]


def _render(name: str, out: dict) -> str:
    if out.get("error"):
        return ""
    lines: list[str] = []
    if name == "search_companies" and out.get("companies"):
        lines.append("**Companies in the portal**")
        for c in out["companies"][:8]:
            roles = ", ".join(sorted({r["title"] for r in c["roles"]})[:4]) or "roles not recorded"
            years = ", ".join(str(y) for y in c["visit_years"][:4]) or "no visit year recorded"
            lines.append(f"- **{c['name']}**{' (' + c['industry'] + ')' if c['industry'] else ''}: {roles}. Visited: {years}")
    elif name == "open_applications" and out.get("open_forms"):
        lines.append("**Open applications**")
        for f in out["open_forms"]:
            tag = ""
            if "you_are_eligible" in f:
                tag = " ✅ you're eligible" if f["you_are_eligible"] else f" ⚠️ not eligible: {'; '.join(f['why_not_eligible'])}"
                if f["you_applied"]:
                    tag += " (already applied)"
            lines.append(f"- **{f['title']}**{' – ' + f['company'] if f['company'] else ''}, closes {_fmt_date(f['deadline'])}.{tag}")
    elif name == "upcoming_deadlines":
        if out.get("application_deadlines") or out.get("event_deadlines"):
            lines.append(f"**Due in the next {out['window_days']} days**")
            for d in out["application_deadlines"] + out["event_deadlines"]:
                lines.append(f"- {d['title']}: {_fmt_date(d['deadline'])}")
        for i in out.get("my_interviews", []):
            lines.append(f"- 🎯 Your interview for **{i['form']}**: {_fmt_date(i['interview_at'])}{' – ' + i['details'] if i['details'] else ''}")
    elif name == "my_applications" and out.get("applications"):
        lines.append("**Your applications**")
        for a in out["applications"]:
            lines.append(f"- {a['form']}: **{a['status'].replace('_', ' ').title()}**" + (f" (interview {_fmt_date(a['interview_at'])})" if a["interview_at"] else ""))
    elif name == "check_eligibility" and out.get("results"):
        lines.append("**Eligibility check**")
        for r in out["results"]:
            verdict = "✅ Eligible" if r["eligible"] else "❌ Not eligible – " + "; ".join(r["reasons"])
            lines.append(f"- {r['form']} ({'open' if r['open_now'] else 'closed'}): {verdict}")
    elif name == "my_profile" and out.get("profile") is not None:
        p = out["profile"]
        lines.append(f"**Your profile is {out['completion_percent']}% complete.** CGPA: {p.get('cgpa') or 'not set'}, course: {p.get('course') or 'not set'}.")
        if out["missing"]:
            lines.append("Missing: " + ", ".join(m.replace("_", " ") for m in out["missing"]))
    elif name == "placement_stats":
        if out["placements_recorded"]:
            lines.append(f"**{out['placements_recorded']} placements recorded.** Average package {out['average_package_lpa']} LPA, highest {out['highest_package_lpa']} LPA.")
        if out["most_offered_roles"]:
            lines.append("Most offered roles: " + ", ".join(f"{r['role']} ({r['times_offered']})" for r in out["most_offered_roles"][:5]))
        if out["frequently_visiting_companies"]:
            lines.append("Frequent visitors: " + ", ".join(f"{c['company']} ({c['visit_years']} yrs)" for c in out["frequently_visiting_companies"][:5]))
        if out["sectors_by_company_count"]:
            lines.append("Sectors: " + ", ".join(f"{s['sector']} ({s['companies']})" for s in out["sectors_by_company_count"][:5]))
    elif name == "recent_announcements" and out.get("announcements"):
        lines.append("**Latest announcements**")
        for a in out["announcements"]:
            lines.append(f"- **{a['title']}** ({_fmt_date(a['published_on'])[:11]}): {a['summary'][:160]}")
    elif name == "search_knowledge" and out.get("passages"):
        lines.append("**From portal records**")
        for p in out["passages"][:3]:
            lines.append(f"- {p['text'][:260]}… _({p['source']})_")
    if not lines and out.get("note"):
        lines.append(out["note"])
    return "\n".join(lines)


async def _rules_answer(question: str, db: AsyncSession, user: User) -> dict:
    sources: list[dict] = []
    parts: list[str] = []
    used: list[str] = []
    for name, args in classify(question):
        out = await run_tool(name, args, db, user)
        used.append(name)
        sources.extend(out.get("sources", []))
        text = _render(name, out)
        if text:
            parts.append(text)
    answer = "\n\n".join(parts) or "I couldn't find anything in the portal records about that. Please check with the placement cell."
    return {"answer": answer, "sources": _dedupe_sources(sources), "tools_used": used, "mode": "rules"}


# ---------------------------------------------------------------- entry point


async def answer(messages: list[dict], db: AsyncSession, user: User) -> dict:
    s = get_settings()
    if s.anthropic_api_key:
        try:
            return await _llm_answer(messages, db, user)
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            log.warning("LLM call failed, falling back to rules mode: %s", exc)
    return await _rules_answer(messages[-1]["content"], db, user)
