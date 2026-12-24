"""Assistant unit tests that need no database: intent routing, retrieval ranking, tool argument hygiene."""

import asyncio

from app.ai.assistant import classify
from app.ai.tools import TOOLS, rank_passages, run_tool


def names(q):
    return [n for n, _ in classify(q)]


def test_deadline_questions_route_to_deadlines():
    assert "upcoming_deadlines" in names("Which deadlines are approaching this week?")
    assert dict(classify("What is the last date to apply?"))["upcoming_deadlines"]["days"] == 14


def test_eligibility_question_extracts_company():
    calls = dict(classify("Am I eligible for TCS?"))
    assert calls["check_eligibility"] == {"company": "tcs"}


def test_skill_question_searches_by_skill():
    calls = dict(classify("Which companies offer Python developer roles?"))
    assert calls["search_companies"] == {"skill": "python"}


def test_status_and_stats():
    assert "my_applications" in names("What is my application status?")
    assert "placement_stats" in names("What is the average package?")


def test_unknown_question_falls_back_to_retrieval():
    assert names("hello there") == ["search_knowledge"]


def test_rank_passages_prefers_relevant_text():
    passages = [
        {"text": "Infosys hires Java backend developers. Eligibility 60% throughout.", "source": {"label": "a"}},
        {"text": "Annual sports day schedule and canteen menu.", "source": {"label": "b"}},
    ]
    hits = rank_passages("java backend eligibility", passages)
    assert hits and hits[0]["source"]["label"] == "a"
    assert all(h["source"]["label"] != "b" for h in hits)


def test_run_tool_rejects_unknown_tool_and_strips_unknown_args():
    assert "error" in asyncio.run(run_tool("drop_tables", {}, None, None))
    seen = {}

    async def fake(db, user, **kw):
        seen.update(kw)
        return {"sources": []}

    TOOLS["_probe"] = {"fn": fake, "description": "", "schema": {"properties": {"query": {}}}}
    try:
        asyncio.run(run_tool("_probe", {"query": "x" * 500, "user_id": 7}, None, None))
    finally:
        del TOOLS["_probe"]
    assert seen == {"query": "x" * 200}
