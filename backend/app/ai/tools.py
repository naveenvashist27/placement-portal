"""Read-only, permission-scoped data tools for the AI Placement Assistant.

Every tool takes the database session and the *requesting* user. Student-specific tools only ever read
rows that belong to that user. Aggregate tools return counts and averages, never another student's name,
email, profile or individual offer. Each result carries `sources` so answers can cite the record they came from.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from rapidfuzz import fuzz
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Company, CompanyRole, CompanyYear, RoleSkill
from app.models.content import Event, InterviewExperience, Registration, RegistrationForm
from app.models.enums import EventStatus, ExperienceStatus, FormStatus, UserRole
from app.models.placement import PlacementRecord
from app.models.skill import Skill
from app.models.user import StudentProfile, User
from app.services import eligibility

MAX_ROWS = 15
PROFILE_FIELDS = (
    "course", "batch", "branch", "graduation_year", "cgpa", "tenth_percentage",
    "twelfth_percentage", "has_atkt", "current_semester", "phone", "linkedin_url", "github_url",
)
ELIGIBILITY_KEYS = ("cgpa", "tenth_percentage", "twelfth_percentage", "has_atkt", "course", "batch", "graduation_year")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    dt = _aware(dt)
    return dt.isoformat() if dt else None


def _is_open(form: RegistrationForm) -> bool:
    deadline = _aware(form.registration_deadline)
    start = _aware(form.registration_start)
    now = _now()
    return form.status == FormStatus.OPEN and deadline >= now and (start is None or start <= now)


def _src(kind: str, ident: int, label: str, path: str) -> dict:
    return {"type": kind, "id": ident, "label": label, "path": path}


async def _profile(db: AsyncSession, user: User) -> StudentProfile | None:
    if user.role != UserRole.STUDENT:
        return None
    return (await db.execute(select(StudentProfile).where(StudentProfile.user_id == user.id))).scalar_one_or_none()


def _elig_values(profile: StudentProfile | None) -> dict:
    return {k: getattr(profile, k, None) for k in ELIGIBILITY_KEYS}


async def _names(db: AsyncSession, model, ids: set[int], attr: str) -> dict[int, str]:
    if not ids:
        return {}
    rows = (await db.execute(select(model).where(model.id.in_(ids)))).scalars().all()
    return {r.id: getattr(r, attr) for r in rows}


# ---------------------------------------------------------------- tools


async def search_companies(db: AsyncSession, user: User, query: str | None = None, skill: str | None = None) -> dict:
    """Companies with their roles, eligibility text and visit years, filtered by free text and/or a skill."""
    stmt = select(Company).where(Company.is_active.is_(True))
    if query:
        like = f"%{query.strip()}%"
        role_match = (
            select(CompanyYear.company_id)
            .join(CompanyRole, CompanyRole.company_year_id == CompanyYear.id)
            .where(CompanyRole.title.ilike(like))
        )
        stmt = stmt.where(
            or_(
                Company.name.ilike(like),
                Company.industry.ilike(like),
                Company.description.ilike(like),
                Company.hiring_info.ilike(like),
                Company.id.in_(role_match),
            )
        )
    if skill:
        skill_match = (
            select(CompanyYear.company_id)
            .join(CompanyRole, CompanyRole.company_year_id == CompanyYear.id)
            .join(RoleSkill, RoleSkill.role_id == CompanyRole.id)
            .join(Skill, Skill.id == RoleSkill.skill_id)
            .where(Skill.name.ilike(f"%{skill.strip()}%"))
        )
        title_match = (
            select(CompanyYear.company_id)
            .join(CompanyRole, CompanyRole.company_year_id == CompanyYear.id)
            .where(or_(CompanyRole.title.ilike(f"%{skill.strip()}%"), CompanyRole.eligibility.ilike(f"%{skill.strip()}%")))
        )
        stmt = stmt.where(or_(Company.id.in_(skill_match), Company.id.in_(title_match)))
    companies = (await db.execute(stmt.order_by(Company.updated_at.desc()).limit(MAX_ROWS))).scalars().all()
    if not companies:
        return {"companies": [], "sources": [], "note": "No matching companies are recorded in the portal."}

    ids = [c.id for c in companies]
    years = (await db.execute(select(CompanyYear).where(CompanyYear.company_id.in_(ids)))).scalars().all()
    roles = (
        await db.execute(select(CompanyRole).where(CompanyRole.company_year_id.in_([y.id for y in years] or [0])))
    ).scalars().all()
    year_of = {y.id: y for y in years}
    out = []
    for c in companies:
        c_years = sorted({y.visit_year for y in years if y.company_id == c.id}, reverse=True)
        c_roles = [
            {
                "title": r.title,
                "year": year_of[r.company_year_id].visit_year,
                "eligibility": (r.eligibility or "")[:400] or None,
                "selection_process": (r.selection_info or "")[:400] or None,
            }
            for r in roles
            if year_of[r.company_year_id].company_id == c.id
        ]
        c_roles.sort(key=lambda r: r["year"], reverse=True)
        out.append(
            {
                "id": c.id,
                "name": c.name,
                "industry": c.industry,
                "visit_years": c_years,
                "roles": c_roles[:8],
                "hiring_info": (c.hiring_info or "")[:500] or None,
            }
        )
    return {"companies": out, "sources": [_src("company", c.id, c.name, f"/companies/{c.id}") for c in companies]}


async def open_applications(db: AsyncSession, user: User) -> dict:
    """Registration forms currently accepting applications, with eligibility and the student's own status."""
    forms = (
        await db.execute(
            select(RegistrationForm)
            .where(RegistrationForm.status == FormStatus.OPEN, RegistrationForm.registration_deadline >= _now())
            .order_by(RegistrationForm.registration_deadline.asc())
            .limit(MAX_ROWS)
        )
    ).scalars().all()
    forms = [f for f in forms if _is_open(f)]
    profile = await _profile(db, user)
    mine: set[int] = set()
    if user.role == UserRole.STUDENT:
        mine = set((await db.execute(select(Registration.form_id).where(Registration.student_id == user.id))).scalars().all())
    companies = await _names(db, Company, {f.company_id for f in forms if f.company_id}, "name")
    roles = await _names(db, CompanyRole, {f.role_id for f in forms if f.role_id}, "title")
    items = []
    for f in forms:
        rules = json.loads(f.eligibility_json) if f.eligibility_json else {}
        item = {
            "form_id": f.id,
            "title": f.title,
            "company": companies.get(f.company_id),
            "role": roles.get(f.role_id),
            "deadline": _iso(f.registration_deadline),
            "eligibility": eligibility.describe(rules) or ["No eligibility rules set"],
            "apply_link": f.external_link,
        }
        if user.role == UserRole.STUDENT:
            reasons = eligibility.check(f.eligibility_json, _elig_values(profile))
            item["you_are_eligible"] = not reasons
            item["why_not_eligible"] = reasons
            item["you_applied"] = f.id in mine
        items.append(item)
    note = None if items else "No application forms are open right now."
    return {"open_forms": items, "note": note, "sources": [_src("form", f.id, f.title, "/events") for f in forms]}


async def upcoming_deadlines(db: AsyncSession, user: User, days: int = 14) -> dict:
    """Application deadlines, published events and the student's own interviews in the next `days` days."""
    days = max(1, min(int(days or 14), 90))
    now, until = _now(), _now() + timedelta(days=days)
    forms = (
        await db.execute(
            select(RegistrationForm)
            .where(
                RegistrationForm.status == FormStatus.OPEN,
                RegistrationForm.registration_deadline.between(now, until),
            )
            .order_by(RegistrationForm.registration_deadline.asc())
            .limit(MAX_ROWS)
        )
    ).scalars().all()
    events = (
        await db.execute(
            select(Event)
            .where(Event.status == EventStatus.PUBLISHED, Event.registration_deadline.between(now, until))
            .order_by(Event.registration_deadline.asc())
            .limit(MAX_ROWS)
        )
    ).scalars().all()
    interviews = []
    if user.role == UserRole.STUDENT:
        rows = (
            await db.execute(
                select(Registration, RegistrationForm)
                .join(RegistrationForm, RegistrationForm.id == Registration.form_id)
                .where(Registration.student_id == user.id, Registration.interview_at.between(now, until))
                .order_by(Registration.interview_at.asc())
            )
        ).all()
        interviews = [
            {"form": f.title, "interview_at": _iso(r.interview_at), "details": r.interview_details} for r, f in rows
        ]
    companies = await _names(db, Company, {f.company_id for f in forms if f.company_id}, "name")
    return {
        "window_days": days,
        "application_deadlines": [
            {"title": f.title, "company": companies.get(f.company_id), "deadline": _iso(f.registration_deadline)}
            for f in forms
        ],
        "event_deadlines": [{"title": e.title, "deadline": _iso(e.registration_deadline)} for e in events],
        "my_interviews": interviews,
        "note": None if (forms or events or interviews) else f"Nothing is due in the next {days} days.",
        "sources": [_src("form", f.id, f.title, "/events") for f in forms]
        + [_src("event", e.id, e.title, "/events") for e in events],
    }


async def my_applications(db: AsyncSession, user: User) -> dict:
    """The requesting student's own applications and their status."""
    if user.role != UserRole.STUDENT:
        return {"applications": [], "note": "Only student accounts have applications.", "sources": []}
    rows = (
        await db.execute(
            select(Registration, RegistrationForm)
            .join(RegistrationForm, RegistrationForm.id == Registration.form_id)
            .where(Registration.student_id == user.id)
            .order_by(Registration.created_at.desc())
            .limit(MAX_ROWS)
        )
    ).all()
    companies = await _names(db, Company, {f.company_id for _, f in rows if f.company_id}, "name")
    return {
        "applications": [
            {
                "form": f.title,
                "company": companies.get(f.company_id),
                "status": r.status.value if r.status else "APPLIED",
                "applied_on": _iso(r.created_at),
                "interview_at": _iso(r.interview_at),
                "note_from_placement_cell": r.review_note,
            }
            for r, f in rows
        ],
        "note": None if rows else "You have not applied to any drive yet.",
        "sources": [_src("form", f.id, f.title, "/events") for _, f in rows],
    }


async def check_eligibility(db: AsyncSession, user: User, company: str) -> dict:
    """Check the student's profile against every form (open or past) recorded for a company."""
    if user.role != UserRole.STUDENT:
        return {"results": [], "note": "Eligibility checks are only for student accounts.", "sources": []}
    matches = (
        await db.execute(select(Company).where(Company.name.ilike(f"%{company.strip()}%")).limit(5))
    ).scalars().all()
    if not matches:
        return {"results": [], "note": f"No company named '{company}' is recorded in the portal.", "sources": []}
    forms = (
        await db.execute(
            select(RegistrationForm)
            .where(RegistrationForm.company_id.in_([c.id for c in matches]), RegistrationForm.status != FormStatus.DRAFT)
            .order_by(RegistrationForm.registration_deadline.desc())
            .limit(MAX_ROWS)
        )
    ).scalars().all()
    profile = await _profile(db, user)
    name = {c.id: c.name for c in matches}
    results = []
    for f in forms:
        reasons = eligibility.check(f.eligibility_json, _elig_values(profile))
        results.append(
            {
                "company": name.get(f.company_id),
                "form": f.title,
                "open_now": _is_open(f),
                "deadline": _iso(f.registration_deadline),
                "criteria": eligibility.describe(json.loads(f.eligibility_json)) if f.eligibility_json else [],
                "eligible": not reasons,
                "reasons": reasons,
            }
        )
    note = None
    if not forms:
        note = "This company has no published application form, so there are no recorded eligibility rules to check."
    return {
        "results": results,
        "note": note,
        "sources": [_src("company", c.id, c.name, f"/companies/{c.id}") for c in matches]
        + [_src("form", f.id, f.title, "/events") for f in forms],
    }


async def my_profile(db: AsyncSession, user: User) -> dict:
    """The requesting student's own academic profile and how complete it is."""
    profile = await _profile(db, user)
    if profile is None:
        return {"profile": None, "completion_percent": 0, "missing": list(PROFILE_FIELDS), "sources": []}
    values = {k: getattr(profile, k) for k in PROFILE_FIELDS}
    missing = [k for k, v in values.items() if v in (None, "")]
    pct = round(100 * (len(PROFILE_FIELDS) - len(missing)) / len(PROFILE_FIELDS))
    shown = {k: values[k] for k in ELIGIBILITY_KEYS + ("branch", "current_semester")}
    return {
        "profile": {"name": user.full_name, **shown},
        "completion_percent": pct,
        "missing": missing,
        "sources": [_src("profile", user.id, "Your profile", "/profile")],
    }


async def placement_stats(db: AsyncSession, user: User) -> dict:
    """Aggregate placement analytics from recorded placements and company visits. No individual data."""
    pkg = (
        await db.execute(
            select(func.count(PlacementRecord.id), func.avg(PlacementRecord.package_lpa), func.max(PlacementRecord.package_lpa))
        )
    ).one()
    top_roles = (
        await db.execute(
            select(CompanyRole.title, func.count(CompanyRole.id).label("n"))
            .group_by(CompanyRole.title)
            .order_by(func.count(CompanyRole.id).desc())
            .limit(8)
        )
    ).all()
    frequent = (
        await db.execute(
            select(Company.id, Company.name, func.count(func.distinct(CompanyYear.visit_year)).label("visits"))
            .join(CompanyYear, CompanyYear.company_id == Company.id)
            .group_by(Company.id, Company.name)
            .order_by(func.count(func.distinct(CompanyYear.visit_year)).desc(), Company.name)
            .limit(8)
        )
    ).all()
    sectors = (
        await db.execute(
            select(Company.industry, func.count(Company.id))
            .where(Company.industry.is_not(None), Company.is_active.is_(True))
            .group_by(Company.industry)
            .order_by(func.count(Company.id).desc())
            .limit(8)
        )
    ).all()
    by_company = (
        await db.execute(
            select(Company.name, func.count(PlacementRecord.id), func.avg(PlacementRecord.package_lpa))
            .join(Company, Company.id == PlacementRecord.company_id)
            .group_by(Company.name)
            .order_by(func.count(PlacementRecord.id).desc())
            .limit(8)
        )
    ).all()
    count, avg, mx = pkg
    return {
        "placements_recorded": int(count or 0),
        "average_package_lpa": round(float(avg), 2) if avg is not None else None,
        "highest_package_lpa": round(float(mx), 2) if mx is not None else None,
        "most_offered_roles": [{"role": t, "times_offered": n} for t, n in top_roles],
        "frequently_visiting_companies": [{"company": name, "visit_years": v} for _, name, v in frequent],
        "sectors_by_company_count": [{"sector": s, "companies": n} for s, n in sectors],
        "placements_by_company": [
            {"company": n, "placements": c, "avg_package_lpa": round(float(a), 2) if a is not None else None}
            for n, c, a in by_company
        ],
        "note": "Frequency counts distinct visit years recorded per company. Packages come only from recorded placements.",
        "sources": [_src("analytics", 0, "Placement records", "/companies")]
        + [_src("company", cid, name, f"/companies/{cid}") for cid, name, _ in frequent[:5]],
    }


async def recent_announcements(db: AsyncSession, user: User, limit: int = 6) -> dict:
    """Latest published placement announcements / events."""
    limit = max(1, min(int(limit or 6), MAX_ROWS))
    events = (
        await db.execute(
            select(Event).where(Event.status == EventStatus.PUBLISHED).order_by(Event.created_at.desc()).limit(limit)
        )
    ).scalars().all()
    companies = await _names(db, Company, {e.company_id for e in events if e.company_id}, "name")
    return {
        "announcements": [
            {
                "title": e.title,
                "company": companies.get(e.company_id),
                "summary": (e.description or "")[:400],
                "published_on": _iso(e.created_at),
                "registration_deadline": _iso(e.registration_deadline),
            }
            for e in events
        ],
        "note": None if events else "No announcements have been published yet.",
        "sources": [_src("event", e.id, e.title, "/events") for e in events],
    }


_WORD = re.compile(r"[a-z0-9+#.]+")
_STOP = {"the", "a", "an", "is", "are", "for", "of", "to", "in", "and", "what", "which", "how", "do", "i", "me", "my", "about"}


def _terms(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP and len(w) > 1}


def rank_passages(query: str, passages: list[dict], k: int = 5) -> list[dict]:
    """Lexical retrieval: term overlap plus fuzzy token-set similarity. Pure function, unit-tested."""
    q_terms = _terms(query)
    scored = []
    for p in passages:
        text = p["text"]
        overlap = len(q_terms & _terms(text)) / (len(q_terms) or 1)
        fuzzy = fuzz.token_set_ratio(query.lower(), text[:2000].lower()) / 100
        score = 0.65 * overlap + 0.35 * fuzzy
        if score >= 0.25:
            scored.append((score, p))
    scored.sort(key=lambda s: s[0], reverse=True)
    return [{**p, "score": round(s, 3)} for s, p in scored[:k]]


async def search_knowledge(db: AsyncSession, user: User, query: str) -> dict:
    """Retrieve relevant passages from company profiles, role details, published notices and approved
    interview experiences (experiences are anonymised: the author is never included)."""
    passages: list[dict] = []
    for c in (await db.execute(select(Company).where(Company.is_active.is_(True)))).scalars().all():
        text = " ".join(x for x in (c.name, c.industry, c.description, c.hiring_info) if x)
        passages.append({"text": text, "source": _src("company", c.id, c.name, f"/companies/{c.id}")})
    rows = (
        await db.execute(
            select(CompanyRole, CompanyYear, Company)
            .join(CompanyYear, CompanyYear.id == CompanyRole.company_year_id)
            .join(Company, Company.id == CompanyYear.company_id)
        )
    ).all()
    for r, y, c in rows:
        text = f"{c.name} {y.visit_year} role {r.title}. Eligibility: {r.eligibility or '-'}. Selection: {r.selection_info or '-'}"
        passages.append({"text": text, "source": _src("company", c.id, f"{c.name} – {r.title} ({y.visit_year})", f"/companies/{c.id}")})
    for e in (await db.execute(select(Event).where(Event.status == EventStatus.PUBLISHED))).scalars().all():
        passages.append({"text": f"{e.title}. {e.description} {e.event_info or ''}", "source": _src("event", e.id, e.title, "/events")})
    exps = (
        await db.execute(
            select(InterviewExperience, Company)
            .join(Company, Company.id == InterviewExperience.company_id)
            .where(InterviewExperience.status == ExperienceStatus.APPROVED)
        )
    ).all()
    for x, c in exps:
        text = f"Interview experience at {c.name}: {x.overall_experience} Advice: {x.preparation_advice or ''}"
        passages.append({"text": text, "source": _src("experience", x.id, f"{c.name} interview experience", "/experiences")})
    hits = rank_passages(query, passages)
    return {
        "passages": [{"text": h["text"][:700], "source": h["source"]["label"], "score": h["score"]} for h in hits],
        "note": None if hits else "No portal content matches this question.",
        "sources": [h["source"] for h in hits],
    }


# ---------------------------------------------------------------- registry

TOOLS: dict[str, dict[str, Any]] = {
    "search_companies": {
        "fn": search_companies,
        "description": "Find companies recorded in the portal, with roles, eligibility text and visit years. "
        "Use `query` for a name, industry or role (e.g. 'Java', 'frontend') and `skill` for a technical skill.",
        "schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "skill": {"type": "string"}},
        },
    },
    "open_applications": {
        "fn": open_applications,
        "description": "Application forms open right now, with deadlines, eligibility, apply links and whether the "
        "current student is eligible / has applied.",
        "schema": {"type": "object", "properties": {}},
    },
    "upcoming_deadlines": {
        "fn": upcoming_deadlines,
        "description": "Application deadlines, event deadlines and the student's own interviews within the next N days.",
        "schema": {"type": "object", "properties": {"days": {"type": "integer", "minimum": 1, "maximum": 90}}},
    },
    "my_applications": {
        "fn": my_applications,
        "description": "The current student's own applications and their status.",
        "schema": {"type": "object", "properties": {}},
    },
    "check_eligibility": {
        "fn": check_eligibility,
        "description": "Check the current student's profile against a company's application eligibility rules.",
        "schema": {"type": "object", "properties": {"company": {"type": "string"}}, "required": ["company"]},
    },
    "my_profile": {
        "fn": my_profile,
        "description": "The current student's own academic profile and profile completion.",
        "schema": {"type": "object", "properties": {}},
    },
    "placement_stats": {
        "fn": placement_stats,
        "description": "Aggregate analytics: placements recorded, average/highest package, most offered roles, "
        "frequently visiting companies, sectors.",
        "schema": {"type": "object", "properties": {}},
    },
    "recent_announcements": {
        "fn": recent_announcements,
        "description": "Latest published placement announcements and events.",
        "schema": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 15}}},
    },
    "search_knowledge": {
        "fn": search_knowledge,
        "description": "Search company descriptions, role selection processes, published notices and anonymised "
        "interview experiences for free-text questions (preparation, process, documents, FAQs).",
        "schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
}


async def run_tool(name: str, args: dict | None, db: AsyncSession, user: User) -> dict:
    spec = TOOLS.get(name)
    if not spec:
        return {"error": f"Unknown tool {name}", "sources": []}
    allowed = set(spec["schema"].get("properties", {}))
    clean = {k: v for k, v in (args or {}).items() if k in allowed and v not in (None, "")}
    for k, v in clean.items():
        if isinstance(v, str):
            clean[k] = v[:200]
    try:
        return await spec["fn"](db, user, **clean)
    except (TypeError, ValueError) as exc:
        return {"error": f"Bad arguments for {name}: {exc}", "sources": []}
