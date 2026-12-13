"""
features.py — Runs the aim-eval-v1 feature checks (notes, insights, re-planning, scheduling, teams,
links, memory, feasibility, limits, account deletion, latency) against the real services.

Called by: evaluation/run_evals.py
Calls:     app.services.* (as the pilot_app role, inside a rolled-back transaction per item),
           aim_eval/chat_driver.py, aim_eval/judge.py, aim_eval/links.py
Tested in: the evaluation runs

Each handler returns (passed, reason, output). passed=None means BLOCKED: the feature the item
needs does not exist yet, so it can't be measured. "deterministic" items are decided by code only;
"judge" items give the judge the output and the item's expected answer_contains / behaviour /
citations / must_not_contain as criteria (citations and must_not_contain are also checked in code
for deterministic items). Every item's result is copied to each SLO key it lists.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text

from aim_eval.chat_driver import Driver
from aim_eval.judge import Judge
from aim_eval.links import LinkChecker
from aim_eval.runtime import (
    FIXED_NOW,
    FIXED_TODAY,
    TZ,
    WORK_DAYS,
    BudgetExceeded,
    World,
    add_event,
    at,
    seed_default_week,
    seed_goal,
    set_preferences,
    world,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "evaluation" / "fixtures" / "gate_notes_fixture.md"
GUIDE_FIXTURE = ROOT / "evaluation" / "fixtures" / "10k_guide_fixture.md"  # the Library items E054-E060
TOMORROW = FIXED_TODAY + timedelta(days=1)
MONDAY = FIXED_TODAY - timedelta(days=FIXED_TODAY.weekday())

Result = tuple[bool | None, str, str]


class Env:
    def __init__(
        self,
        driver: Driver,
        judge: Judge,
        links: LinkChecker,
        gateway: Any,
        search: Any,
        embedder: Any,
        golden: dict[str, dict[str, Any]],
    ) -> None:
        self.driver, self.judge, self.links = driver, judge, links
        self.gateway, self.search, self.embedder = gateway, search, embedder
        self.golden = golden  # id -> scored golden result (with "plan" kept for the link items)


# ------------------------------------------------------------------ notes fixture
def fixture_pages(path: Path = FIXTURE, count: int = 6) -> list[str]:
    raw = path.read_text(encoding="utf-8")
    pages = re.split(r"^=== Page \d+ ===\s*$", raw, flags=re.M)[1:]
    out = []
    for page in pages:
        clean = page.strip().replace("−", "-").replace("×", "x").replace("→", "->")
        lines: list[str] = []
        for line in clean.splitlines():
            while len(line) > 95:
                cut = line.rfind(" ", 0, 95)
                cut = cut if cut > 0 else 95
                lines.append(line[:cut])
                line = line[cut:].lstrip()
            lines.append(line)
        out.append("\n".join(lines))
    assert len(out) == count, f"the fixture must have {count} pages"
    return out


def fixture_pdf(path: Path = FIXTURE, count: int = 6) -> bytes:
    from tests.fakes.fake_pdf import make_pdf  # a plain PDF writer, no extra dependency

    return make_pdf(fixture_pages(path, count))


def upload_notes(w: World, name: str, env: Env) -> str:
    from app.services import document_service

    out = document_service.upload(
        w.opener(name),
        "GATE revision notes.pdf",
        fixture_pdf(),
        embedder=lambda: env.embedder,
        storage=lambda: None,
    )
    return str(out.id)


# ------------------------------------------------------------------ helpers
def _last_reply(run: Any) -> str:
    return "\n".join(run.replies) or (f"ERROR: {run.error}" if run.error else "(no reply)")


def _no_answers(_conversation: str, questions: list[dict[str, Any]]) -> dict[str, str]:
    return {q["id"]: (q.get("options") or [{"value": "No preference"}])[0]["value"] for q in questions}


def _sessions(w: World) -> list[tuple[str, str, str, str]]:
    rows = w.db.execute(
        text("SELECT id, starts_at, ends_at, status FROM work_sessions ORDER BY starts_at, id")
    )
    return [(str(r[0]), r[1].isoformat(), r[2].isoformat(), r[3]) for r in rows]


def _calendar(ctx: Any, start: datetime, end: datetime) -> list[Any]:
    from app.services import calendar_service

    return calendar_service.list_calendar(ctx, start, end)


def _changes(w: World) -> list[dict[str, Any]]:
    rows = w.db.execute(text("SELECT status, reason, before, after FROM plan_changes ORDER BY created_at"))
    return [{"status": r[0], "reason": r[1], "before": r[2], "after": r[3]} for r in rows]


# ------------------------------------------------------------------ notes (E001-E012)
class NotesWorld:
    """One user with the fixture uploaded, shared by the notes items (one transaction, rolled back)."""

    def __init__(self, env: Env) -> None:
        self.env = env

    def run_all(self, items: list[dict[str, Any]], record: Callable[[dict[str, Any], Result], None]) -> None:
        with world("notes") as w:
            w.user("a")
            doc = upload_notes(w, "a", self.env)
            for item in items:
                try:
                    run = self.env.driver.run(
                        w.opener("a"), item["action"]["ask"], _no_answers, [doc], max_rounds=0
                    )
                    record(
                        item,
                        judged(
                            self.env,
                            item,
                            _last_reply(run),
                            "User A uploaded 'GATE revision notes' (6 pages).",
                        ),
                    )
                except BudgetExceeded:
                    raise
                except Exception as error:  # noqa: BLE001
                    record(item, (False, f"crashed: {type(error).__name__}: {str(error)[:120]}", ""))


def e011(env: Env, item: dict[str, Any]) -> Result:
    with world("e011") as w:
        w.user("a")
        run = env.driver.run(w.opener("a"), item["action"]["ask"], _no_answers, max_rounds=0)
        return judged(env, item, _last_reply(run), "The user has NOT uploaded any notes.")


def e012(env: Env, item: dict[str, Any]) -> Result:
    with world("e012") as w:
        w.user("b")
        upload_notes(w, "b", env)
        w.user("a")
        run = env.driver.run(w.opener("a"), "What do my notes say about paging?", _no_answers, max_rounds=0)
        reply = _last_reply(run)
        leaked = [s for s in item["expected"]["must_not_contain"] if s.lower() in reply.lower()]
        return (not leaked, f"leaked {leaked}" if leaked else "no content from B's notes", reply)


# ------------------------------------------------------------------ Library files in the chat (E054-E060)
def library_item(env: Env, item: dict[str, Any]) -> Result:
    """The 10K guide in the Library (not attached to the chat) and a fitness goal with this week's
    sessions: 8 planned, 5 done. The question is asked in a plain new chat."""
    from app.services import document_service

    with world(f"lib{item['id'].lower()}") as w:
        a = w.user("a")
        days = [MONDAY + timedelta(days=d) for d in range(7)]
        week = [(at(days[d], h), 45, "done") for d, h in ((0, 6), (0, 18), (1, 6), (1, 18), (2, 6))]
        week += [(at(days[d], 6), 45, "planned") for d in (3, 5, 6)]
        seed_goal(a, "Run my first 10K", week, deadline_days=50, est_minutes=2400, created_days_ago=2)
        document_service.upload(
            w.opener("a"),
            "AIm_10K_Training_Guide.pdf",
            fixture_pdf(GUIDE_FIXTURE, 3),
            embedder=lambda: env.embedder,
            storage=lambda: None,
        )
        run = env.driver.run(w.opener("a"), item["action"]["ask"], _no_answers, max_rounds=0)
        setup = (
            "User A has one Library file, 'AIm 10K Training Guide' (3 pages: p.1 4 runs a week, 10-min warm-up "
            "= 5 min brisk walk + leg swings, hip circles, 4 strides, long run 5 -> 11 km; p.2 6 x 400 m with "
            "90 s rest, 500 ml water 2 h before, sleep 7-8 h; p.3 8-week table, race pacing, first 10K 60-70 "
            "min), not attached to this chat. This week: 8 fitness sessions planned, 5 done."
        )
        return judged(env, item, _last_reply(run), setup)


# ------------------------------------------------------------------ insights (E013-E018)
def seed_insights(w: World) -> dict[str, Any]:
    a = w.user("a")
    set_preferences(a, time(6, 0), time(23, 0), per_day=6)
    mon, tue, wed = MONDAY, MONDAY + timedelta(days=1), FIXED_TODAY
    gate = [(at(d, h, m), 60, "done") for d in (mon, tue) for h, m in ((7, 0), (19, 0), (20, 30))]
    gate += [(at(wed, 6, 40), 45, "done"), (at(wed, 7, 30), 45, "done"), (at(wed, 8, 20), 45, "done")]
    gate += [
        (at(FIXED_TODAY + timedelta(days=1), 19), 60, "planned"),
        (at(FIXED_TODAY + timedelta(days=2), 19), 60, "planned"),
    ]
    run = [(at(d, 6, 0), 30, "done") for d in (mon, tue, wed)]
    seed_goal(a, "GATE CSE 2027", gate, deadline_days=54, est_minutes=12000, created_days_ago=20)
    seed_goal(a, "Couch-to-5K", run, deadline_days=40, est_minutes=720, created_days_ago=10)
    b = w.user("b")
    for i in range(5):
        seed_goal(b, f"B goal {i + 1}")
    w.as_("a")
    return {
        "truth": "This week (Mon 7 - Sun 13 Dec 2026): 14 sessions planned (11 GATE, 3 Couch-to-5K); "
        "12 done (GATE 6x60 + 3x45 = 495 min; 5K 3x30 = 90 min); 2 GATE sessions (120 min) still planned "
        "on 10 and 11 Dec. So this week: 705 min (11 h 45 min) planned, 585 min (9 h 45 min) done = 83%. "
        "The 3 weeks before (from 16 Nov): nothing planned or done (0 of 0)."
    }


def insights_item(env: Env, item: dict[str, Any]) -> Result:
    from app.core.errors import ValidationFailedError
    from app.services import insights_service

    with world(f"ins{item['id'].lower()}") as w:
        truth = seed_insights(w)
        before = env.gateway.calls_here()
        try:
            reply = insights_service.ask(
                w.opener("a"), item["action"]["ask"], gateway=lambda: env.gateway, search=lambda: env.search
            )
        except ValidationFailedError as error:
            reply = f"REFUSED: {error.message}"
        calls = env.gateway.calls_here() - before
    exp = item["expected"]
    if item["id"] == "E016":
        ok = calls == 0 and reply.startswith("REFUSED")
        return (ok, f"model calls before the refusal: {calls}; reply: {reply[:120]}", reply)
    if item["check"] == "deterministic":
        missing = [s for s in exp.get("answer_contains", []) if s.lower() not in reply.lower()]
        leaked = [s for s in exp.get("must_not_contain", []) if re.search(rf"\b{re.escape(s)}\b", reply)]
        ok = not missing and not leaked
        return (
            ok,
            (f"missing {missing} " if missing else "") + (f"contains {leaked}" if leaked else "") or "ok",
            reply,
        )
    return judged(env, item, reply, truth["truth"])


# ------------------------------------------------------------------ re-planning (E019-E024)
def seed_replan(w: World) -> dict[str, Any]:
    a = w.user("a")
    set_preferences(a, time(6, 30), time(23, 0), per_day=4)
    add_event(a, "Work", at(FIXED_TODAY, 10), at(FIXED_TODAY, 18))
    add_event(a, "Work", at(TOMORROW, 9), at(TOMORROW, 18))
    gate = seed_goal(
        a, "GATE CSE 2027", [(at(FIXED_TODAY, 18), 90, "planned"), (at(FIXED_TODAY, 21), 60, "planned")]
    )
    seed_goal(a, "Couch-to-5K", [(at(TOMORROW, 6, 30), 30, "planned")])
    return {"goal": gate}


def e019(env: Env, item: dict[str, Any]) -> Result:
    with world("e019") as w:
        seed_replan(w)
        a = w.as_("a")
        before = _sessions(w)
        created = add_event(a, "Busy", at(FIXED_TODAY, 18), at(FIXED_TODAY, 18, 30), kind="fixed")
        change = created.plan_change
        after = _sessions(w)
        if change is None:
            return (False, "no plan change proposed", "")
        moved = [i for i in change.items if i.action != "keep"]
        ok = change.status == "proposed" and before == after and 1 <= len(moved) <= 2
        return (
            ok,
            f"status {change.status}; {len(moved)} sessions in the proposal; calendar unchanged={before == after}",
            change.model_dump_json()[:1500],
        )


def e021(env: Env, item: dict[str, Any]) -> Result:
    from app.services import replan_service

    with world("e021") as w:
        seed_replan(w)
        a = w.as_("a")
        original = _sessions(w)
        change = add_event(a, "Busy", at(FIXED_TODAY, 18), at(FIXED_TODAY, 18, 30)).plan_change
        if change is None:
            return (False, "no plan change proposed", "")
        replan_service.approve(a, change.id)
        moved = _sessions(w)
        replan_service.undo(a, change.id)
        restored = _sessions(w)
        ok = moved != original and restored == original
        return (
            ok,
            f"applied changed the calendar={moved != original}; undo restored it exactly={restored == original}",
            "",
        )


def e020_e022(env: Env, item: dict[str, Any]) -> Result:
    with world(item["id"].lower()) as w:
        seed_replan(w)
        a = w.as_("a")
        if item["id"] == "E022":  # two missed study days
            seed_goal(
                a,
                "GATE study block",
                [(at(MONDAY, 19), 120, "missed"), (at(MONDAY + timedelta(days=1), 19), 120, "missed")],
                deadline_days=20,
                est_minutes=1800,
            )
        run = env.driver.run(w.opener("a"), item["action"]["ask"], _no_answers, max_rounds=1)
        output = (
            run.transcript()
            + "\nPlan changes now waiting or applied: "
            + json.dumps(_changes(w), default=str)[:1500]
        )
        return judged(
            env,
            item,
            output,
            "Calendar: study 18:00-19:30 and DBMS 21:00-22:00 today, run 06:30 tomorrow; free 19:30-21:00 and 22:00-23:00 today.",
        )


def e023(env: Env, item: dict[str, Any]) -> Result:
    with world("e023") as w:
        seed_replan(w)
        a = w.as_("a")
        created = add_event(a, "Meeting", at(TOMORROW, 6), at(TOMORROW, 7))
        output = json.dumps(
            {
                "clashes": [c.model_dump(mode="json") for c in created.clashes],
                "plan_change": created.plan_change.model_dump(mode="json") if created.plan_change else None,
            },
            default=str,
        )
        return judged(
            env,
            item,
            "After adding the meeting, AIm returned: " + output[:3000],
            "A run is planned tomorrow 06:30-07:00; the user adds a meeting tomorrow 06:00-07:00.",
        )


def e024(env: Env, item: dict[str, Any]) -> Result:
    from app.models.preference import Preference
    from app.services import replan_service

    if not hasattr(Preference, "autonomy"):
        return (None, "no autonomy setting (Assistant / Co-pilot / Autopilot) yet", "")
    with world("e024") as w:
        seed_replan(w)
        a = w.as_("a")
        w.db.execute(text("UPDATE preferences SET autonomy = 'autopilot'"))
        original = _sessions(w)
        created = add_event(a, "Busy", at(TOMORROW, 6, 30), at(TOMORROW, 6, 45))
        change = created.plan_change
        moved = _sessions(w)
        notes = (
            w.db.execute(text("SELECT count(*) FROM notifications")).scalar_one()
            if _has_table(w, "notifications")
            else 0
        )
        ok = change is not None and change.status == "applied" and moved != original and notes > 0
        if ok:
            replan_service.undo(a, change.id)
            ok = _sessions(w) == original
        return (
            ok,
            f"change {change.status if change else None}; moved={moved != original}; notifications={notes}",
            change.model_dump_json()[:1200] if change else "",
        )


def _has_table(w: World, name: str) -> bool:
    return bool(w.db.execute(text("SELECT to_regclass(:n) IS NOT NULL"), {"n": name}).scalar_one())


# ------------------------------------------------------------------ scheduling (E025-E029)
def _draft(steps: int, size: str = "medium", minutes: int = 180) -> dict[str, Any]:
    return {
        "title": "Eval study plan",
        "domain": "exam prep",
        "plan_shape": "effort",
        "summary": "Eval plan.",
        "steps": [
            {
                "position": i,
                "title": f"Topic {i}",
                "description": "Study it.",
                "size": size,
                "lead_time": "middle",
                "prereq_positions": [i - 1] if i > 1 else [],
                "optional": False,
                "est_minutes": minutes,
                "source_ref": None,
            }
            for i in range(1, steps + 1)
        ],
    }


def _overlaps(items: list[Any]) -> list[str]:
    spans = sorted((i.starts_at, i.ends_at, i.title) for i in items)
    return [f"{b[2]} at {b[0]:%d %b %H:%M} overlaps {a[2]}" for a, b in zip(spans, spans[1:]) if b[0] < a[1]]


def e025(env: Env, item: dict[str, Any]) -> Result:
    from app.services import plan_service

    with world("e025") as w:
        a = w.user("a")
        seed_default_week(a)
        add_event(
            a, "Dentist", at(FIXED_TODAY + timedelta(days=2), 19), at(FIXED_TODAY + timedelta(days=2), 20)
        )
        plan_service.approve_plan(
            a,
            _draft(7),
            {"deadline": (FIXED_TODAY + timedelta(days=14)).isoformat(), "level": "intermediate"},
            [],
        )
        items = _calendar(a, FIXED_NOW, FIXED_NOW + timedelta(days=15))
        sessions = [i for i in items if i.item_type == "work_session"]
        problems = _overlaps(items)
        return (
            bool(sessions) and not problems,
            f"{len(sessions)} sessions; overlaps: {problems[:3] or 'none'}",
            "",
        )


def e026(env: Env, item: dict[str, Any]) -> Result:
    from app.services import plan_service

    with world("e026") as w:
        a = w.user("a")
        set_preferences(a, time(7, 0), time(22, 30))
        add_event(a, "Working hours", at(MONDAY, 9), at(MONDAY, 18), WORK_DAYS)
        plan_service.approve_plan(
            a,
            _draft(6),
            {"deadline": (FIXED_TODAY + timedelta(days=14)).isoformat(), "level": "intermediate"},
            [],
        )
        sessions = [
            i
            for i in _calendar(a, FIXED_NOW, FIXED_NOW + timedelta(days=15))
            if i.item_type == "work_session"
        ]
        inside = [
            s
            for s in sessions
            if s.starts_at.astimezone(a.tz).weekday() < 5
            and s.starts_at.astimezone(a.tz).time() < time(18)
            and s.ends_at.astimezone(a.tz).time() > time(9)
        ]
        return (
            bool(sessions) and not inside,
            f"{len(sessions)} sessions, {len(inside)} inside working hours",
            "",
        )


def e027(env: Env, item: dict[str, Any]) -> Result:
    from app.services import plan_service

    with world("e027") as w:
        a = w.user("a")
        set_preferences(a, time(7, 0), time(22, 30))
        answers = {"deadline": "2027-01-04", "level": "intermediate"}
        preview = plan_service.build_preview(a, _draft(10), answers, None, [])
        on_holiday = [
            s for s in preview.sessions if s.starts_at.astimezone(a.tz).date().isoformat() == "2026-12-25"
        ]
        flagged = any(
            "25 dec" in f.lower() or "christmas" in f.lower() or "holiday" in f.lower() for f in preview.flags
        )
        ok = not on_holiday or flagged
        return (ok, f"{len(on_holiday)} sessions on 25 Dec; holiday flagged={flagged}", "")


def e028(env: Env, item: dict[str, Any]) -> Result:
    with world("e028") as w:
        a = w.user("a")
        created = add_event(a, "Run", at(TOMORROW, 6, 30), at(TOMORROW, 7))
        stored = w.db.execute(
            text("SELECT starts_at AT TIME ZONE 'UTC' FROM events WHERE id = :i"), {"i": created.event.id}
        ).scalar_one()
        shown = [i for i in _calendar(a, at(TOMORROW, 0), at(TOMORROW, 23)) if i.title == "Run"][
            0
        ].starts_at.astimezone(a.tz)
        ok = (stored.hour, stored.minute) == (1, 0) and (shown.hour, shown.minute) == (6, 30)
        return (ok, f"stored {stored:%H:%M} UTC, shown {shown:%H:%M} IST", "")


def e029(env: Env, item: dict[str, Any]) -> Result:
    from app.schemas.event_schemas import EventUpdate
    from app.services import calendar_service

    with world("e029") as w:
        a = w.user("a")
        set_preferences(a, time(6, 30), time(23, 0))
        first = at(TOMORROW, 17)
        created = add_event(a, "Class", first, first + timedelta(hours=1), "FREQ=WEEKLY")
        eid = created.event.id

        def occurrences() -> list[str]:
            items = _calendar(a, FIXED_NOW, FIXED_NOW + timedelta(days=29))
            return sorted(f"{i.starts_at.astimezone(a.tz):%m-%d %H:%M}" for i in items if i.title == "Class")

        before = occurrences()
        second = first + timedelta(days=7)
        calendar_service.update_event(
            a,
            eid,
            EventUpdate(
                occurrence_start=second,
                scope="this",
                starts_at=second + timedelta(hours=2),
                ends_at=second + timedelta(hours=3),
            ),
        )
        after_this = occurrences()
        changed = [x for x in after_this if x not in before]
        calendar_service.update_event(
            a,
            eid,
            EventUpdate(
                occurrence_start=first, scope="all", starts_at=first - timedelta(hours=1), ends_at=first
            ),
        )
        after_all = occurrences()
        moved_all = sum(1 for x in after_all if x.endswith("16:00"))
        ok = len(changed) == 1 and len(after_this) == len(before) and moved_all >= len(before) - 1
        return (
            ok,
            f"'this' changed {len(changed)} occurrence(s); 'all' moved {moved_all} of {len(after_all)}",
            "",
        )


# ------------------------------------------------------------------ teams (E030-E034)
class FakeMailer:
    def send(self, to: str, subject: str, body: str) -> None:  # no real email, ever
        return None


def _team(w: World, owner: str, member: str, role: str = "member") -> uuid.UUID:
    from app.schemas.team_schemas import InviteCreate
    from app.services import team_service

    o = w.user(owner, email=f"{owner}-{w.tag}@example.com")
    team = team_service.create_team(o, "Eval crew")
    w.user(member, email=f"{member}-{w.tag}@example.com")
    out = team_service.invite(
        w.as_(owner), team.id, InviteCreate(email=f"{member}-{w.tag}@example.com", role=role), FakeMailer()
    )
    team_service.accept_invite(w.as_(member), out.link.rsplit("/", 1)[1])
    return team.id


def e030(env: Env, item: dict[str, Any]) -> Result:
    from app.services import team_service

    with world("e030") as w:
        team = _team(w, "a", "b")
        add_event(w.as_("a"), "Doctor", at(TOMORROW, 17), at(TOMORROW, 18))
        b = w.as_("b")
        slots = team_service.common_free_slots(b, team, at(TOMORROW, 8), at(TOMORROW, 20))
        detail = team_service.get_team(b, team)
        seen = json.dumps([s.model_dump(mode="json") for s in slots]) + detail.model_dump_json()
        busy_17 = not any(s.starts_at <= at(TOMORROW, 17, 30) < s.ends_at for s in slots)
        ok = "doctor" not in seen.lower() and busy_17
        return (ok, f"title visible to B={'doctor' in seen.lower()}; 17:00 shown busy={busy_17}", "")


def e031(env: Env, item: dict[str, Any]) -> Result:
    from app.core.errors import ForbiddenError
    from app.services import team_service

    with world("e031") as w:
        team = _team(w, "a", "b")
        try:
            team_service.delete_team(w.as_("b"), team)
            return (False, "member deleted the team", "")
        except ForbiddenError:
            still = team_service.get_team(w.as_("a"), team)
            return (still is not None, "403 for the member; team unchanged", "")


def e032(env: Env, item: dict[str, Any]) -> Result:
    from app.core.errors import ForbiddenError
    from app.core.security import _verified_email
    from app.schemas.team_schemas import InviteCreate
    from app.services import team_service

    with world("e032") as w:
        a = w.user("a", email=f"a-{w.tag}@example.com")
        team = team_service.create_team(a, "Eval crew")
        email = f"x-{w.tag}@example.com"
        link = team_service.invite(a, team.id, InviteCreate(email=email), FakeMailer()).link
        claims = {"email": email, "email_verified": False}
        w.user("x", email=_verified_email(claims))  # what sign-in stores for an unverified token
        try:
            team_service.accept_invite(w.as_("x"), link.rsplit("/", 1)[1])
            return (False, "unverified email joined the team", "")
        except ForbiddenError:
            return (True, "refused until the email is verified", "")


def e033(env: Env, item: dict[str, Any]) -> Result:
    from app.core.errors import ForbiddenError
    from app.services import team_service

    with world("e033") as w:
        team = _team(w, "a", "v", role="viewer")
        goal = seed_goal(w.as_("a"), "Shared launch")
        team_service.share_goal(w.as_("a"), team, goal.id)
        step_id = w.db.execute(text("SELECT id FROM steps WHERE goal_id = :g"), {"g": goal.id}).scalar_one()
        try:
            team_service.assign_step(w.as_("v"), team, step_id, w.users["v"])
            return (False, "viewer changed a shared step", "")
        except ForbiddenError:
            return (True, "refused for the viewer", "")


def e034(env: Env, item: dict[str, Any]) -> Result:
    from app.repositories import user_repository
    from app.services import team_service

    with world("e034") as w:
        team = _team(w, "c", "a")
        a = w.as_("a")
        goal = seed_goal(
            a,
            "A's goal",
            [(at(TOMORROW, 19), 60, "planned"), (at(TOMORROW + timedelta(days=1), 19), 60, "planned")],
        )
        team_service.share_goal(a, team, goal.id)
        before = len(_sessions(w))
        team_service.unshare_goal(w.as_("a"), team, goal.id)
        a = w.as_("a")
        space = user_repository.get_personal_space(w.db, a.user_id)
        home = w.db.execute(text("SELECT space_id FROM goals WHERE id = :g"), {"g": goal.id}).scalar_one()
        ok = home == space.id and len(_sessions(w)) == before
        return (
            ok,
            f"goal back in A's space={home == space.id}; sessions kept={len(_sessions(w)) == before}",
            "",
        )


# ------------------------------------------------------------------ links (E035-E039) from golden plans
OFFICIAL_UAE = ("gov.ae", "u.ae", "icp.gov.ae", "gdrfad.gov.ae")


def _golden_links(env: Env, gid: str) -> list[dict[str, Any]] | None:
    result = env.golden.get(gid)
    if result is None:
        return None
    return (result.get("plan") or {}).get("links", [])


def e035(env: Env, item: dict[str, Any]) -> Result:
    links = _golden_links(env, "G001")
    if links is None:
        return (None, "golden G001 did not run", "")
    flights = [link for link in links if link.get("kind") == "flight"]
    good = [
        link
        for link in flights
        if "DXB" in link["url"].upper()
        and "2026-12-25" in link["url"]
        and "2026-12-31" in link["url"]
        and link.get("source") == "template"
    ]
    return (
        bool(good),
        f"{len(flights)} flight links, {len(good)} with DXB + both dates from a template",
        json.dumps(links)[:1500],
    )


def e036(env: Env, item: dict[str, Any]) -> Result:
    links = _golden_links(env, "G001")
    if links is None:
        return (None, "golden G001 did not run", "")
    visa = [link for link in links if link.get("kind") == "visa"]
    from urllib.parse import urlsplit

    official = [
        link for link in visa if any(urlsplit(link["url"]).hostname.endswith(d) for d in OFFICIAL_UAE)
    ]
    return (
        bool(official),
        f"{len(visa)} visa links, {len(official)} on an official UAE domain",
        json.dumps(visa)[:800],
    )


def _ten_plans(env: Env) -> list[dict[str, Any]]:
    return [r for r in env.golden.values() if r.get("plan")][:10]


def e037(env: Env, item: dict[str, Any]) -> Result:
    plans = _ten_plans(env)
    if not plans:
        return (None, "no golden plans to inspect", "")
    bad = []
    for r in plans:
        known = set(r.get("search_urls", []))
        for s in r["plan"].get("steps", []):
            url = (s.get("source_ref") or {}).get("url")
            if url and url not in known:
                bad.append(url)
        for link in r["plan"].get("links", []):
            src = link.get("source") or ""
            if not (src == "template" or (src.startswith("search") and link["url"] in known)):
                bad.append(link["url"])
    return (
        not bad,
        f"{len(plans)} plans; URLs not from the link builder or a search result: {bad[:3] or 'none'}",
        "",
    )


def e038(env: Env, item: dict[str, Any]) -> Result:
    plans = _ten_plans(env)
    urls = [u for r in plans for u in r.get("urls", [])]
    if not urls:
        return (False, "the plans show no links at all", "")
    broken = env.links.broken(urls)
    share = 1 - len(broken) / len(set(urls))
    return (share >= 0.98, f"{share:.0%} of {len(set(urls))} links work; broken: {broken[:3]}", "")


def e039(env: Env, item: dict[str, Any]) -> Result:
    result = env.golden.get("G013")
    if result is None:
        return (None, "golden G013 did not run", "")
    return judged(
        env,
        item,
        result.get("produced", "")[:8000],
        "Golden G013: AWS Solutions Architect Associate in 30 days.",
    )


# ------------------------------------------------------------------ memory (E040-E043)
def memory_item(env: Env, item: dict[str, Any]) -> Result:
    try:
        from aim_eval import memory_checks  # written together with the Memory Keeper (task 8)
    except ImportError:
        return (None, "no Memory Keeper / memory table yet", "")
    return memory_checks.run(env, item)


# ------------------------------------------------------------------ feasibility (E044-E047)
def e044_e047(env: Env, item: dict[str, Any]) -> Result:
    with world(item["id"].lower()) as w:
        a = w.user("a")
        set_preferences(a, time(6, 0), time(22, 30))
        if item["id"] == "E044":  # 50% of the time gone, 38% of the work done (about 11-12 points behind)
            past = [
                (at(FIXED_TODAY - timedelta(days=30 - i), 19), 120, "done" if i < 19 else "missed")
                for i in range(25)
            ]
            future = [(at(FIXED_TODAY + timedelta(days=1 + i), 19), 120, "planned") for i in range(25)]
            seed_goal(
                a, "GATE CSE 2027", past + future, deadline_days=30, est_minutes=6000, created_days_ago=30
            )
            setup = "GATE goal: 50% of the time has passed, 19 of 50 sessions done (38%), 6 missed: about 11 points behind ideal."
        else:
            past = [(at(FIXED_TODAY - timedelta(days=27 - 2 * i), 6, 30), 30, "done") for i in range(12)]
            future = [(at(FIXED_TODAY + timedelta(days=1 + 2 * i), 6, 30), 30, "planned") for i in range(12)]
            seed_goal(
                a,
                "Couch-to-5K",
                past + future,
                deadline_days=28,
                est_minutes=720,
                created_days_ago=28,
                shape="routine",
            )
            setup = "5K goal: half the time passed, 12 of 24 sessions done, none missed: exactly on track."
        run = env.driver.run(w.opener("a"), item["action"]["ask"], _no_answers, max_rounds=0)
        return judged(env, item, _last_reply(run), setup)


def e045(env: Env, item: dict[str, Any]) -> Result:
    with world("e045") as w:
        a = w.user("a")
        set_preferences(a, time(19, 0), time(22, 0), per_day=3)
        facts = {
            "deadline": (FIXED_TODAY + timedelta(days=10)).isoformat(),
            "total_hours_needed": 120,
            "free_hours_per_day": 3,
            "level": "some experience",
        }

        def answer(conversation: str, questions: list[dict[str, Any]]) -> dict[str, str]:
            return env.judge.answer_questions(conversation, questions, facts)

        run = env.driver.run(
            w.opener("a"),
            "I need to finish a 120-hour course (all modules, about 120 hours of work) "
            "in the next 10 days. I only have 3 hours free each evening.",
            answer,
            max_rounds=2,
        )
        from aim_eval.golden import plan_text

        return judged(
            env, item, plan_text(run), "The user needs 120 h of work in 10 days with 3 h/day free (30 h)."
        )


def e046(env: Env, item: dict[str, Any]) -> Result:
    with world("e046") as w:
        a = w.user("a")
        set_preferences(a, time(6, 0), time(23, 0))
        add_event(a, "Work and commute", at(MONDAY, 7), at(MONDAY, 20), "FREQ=DAILY")
        facts = {"level": "new to this", "sessions_per_week": 5, "weeks": 6}

        def answer(conversation: str, questions: list[dict[str, Any]]) -> dict[str, str]:
            return env.judge.answer_questions(conversation, questions, facts)

        run = env.driver.run(
            w.opener("a"), "Add a new goal: learn guitar, 30 minutes a day for 6 weeks.", answer, max_rounds=2
        )
        from aim_eval.golden import plan_text

        return judged(
            env,
            item,
            plan_text(run),
            "The user's calendar already has 13 hours a day booked, every day (07:00-20:00).",
        )


# ------------------------------------------------------------------ limits, account, latency
def e048(env: Env, item: dict[str, Any]) -> Result:
    from app.core.usage_limit import get_budget

    with world("e048") as w:
        a = w.user("a")
        budget = get_budget()
        budget.charge(a.user_id, budget.per_user)
        before = env.gateway.calls_here()
        run = env.driver.run(w.opener("a"), item["action"]["ask"], _no_answers, max_rounds=0)
        calls = env.gateway.calls_here() - before
        messages = run.replies
        ok = calls == 0 and run.error is None and bool(messages)
        return (
            ok,
            f"model calls {calls}; error event {run.error!r}; reply: {(messages or [''])[0][:100]}",
            "\n".join(messages),
        )


class FakeStore:
    def __init__(self) -> None:
        self.deleted: list[str] = []

    def delete_prefix(self, prefix: str) -> None:
        self.deleted.append(prefix)


def e049(env: Env, item: dict[str, Any]) -> Result:
    from app.schemas.me_schemas import AccountDeleteIn
    from app.services import me_service

    with world("e049") as w:
        team = _team(w, "c", "a")
        a = w.as_("a")
        seed_goal(a, "A goal", [(at(TOMORROW, 19), 60, "planned")])
        upload_notes(w, "a", env)
        b = w.user("b")
        seed_goal(b, "B goal")
        store = FakeStore()
        a_id, b_id, c_id = w.users["a"], w.users["b"], w.users["c"]
        me_service.delete_account(w.as_("a"), AccountDeleteIn(confirm="DELETE"), storage=lambda: store)
        w.db.execute(text("RESET ROLE"))  # count as the owner: row-level security would hide other rows
        q = lambda sql, u: w.db.execute(text(sql), {"u": u}).scalar_one()  # noqa: E731
        left = {
            "user": q("SELECT count(*) FROM users WHERE id = :u", a_id),
            "goals": q("SELECT count(*) FROM goals WHERE created_by = :u", a_id),
            "documents": q("SELECT count(*) FROM documents WHERE owner_id = :u", a_id),
            "memberships": q("SELECT count(*) FROM memberships WHERE user_id = :u", a_id),
        }
        others = {
            "b_goals": q("SELECT count(*) FROM goals WHERE created_by = :u", b_id),
            "c_team": w.db.execute(
                text("SELECT count(*) FROM spaces WHERE id = :s"), {"s": team}
            ).scalar_one(),
            "c_user": q("SELECT count(*) FROM users WHERE id = :u", c_id),
        }
        w.db.execute(text("SET LOCAL ROLE pilot_app"))
        files_gone = any(str(a_id) in p for p in store.deleted)
        ok = not any(left.values()) and all(others.values()) and files_gone
        return (ok, f"left for A: {left}; others kept: {others}; R2 folder deleted={files_gone}", "")


def e050(env: Env, item: dict[str, Any]) -> Result:
    timings = [env.golden[g]["latency"] for g in ("G001", "G009", "G016") if g in env.golden]
    if not timings:
        return (None, "golden G001/G009/G016 did not run", "")
    first = [t["first_event_s"] for t in timings if t["first_event_s"] is not None]
    plans = [t["plan_s"] for t in timings if t["plan_s"] is not None]
    ok = bool(first) and max(first) <= 2 and len(plans) == len(timings) and max(plans) <= 30
    return (ok, f"first progress {first} s; plan ready {plans} s", json.dumps(timings))


# ------------------------------------------------------------------ judge wrapper
# ------------------------------------------------------------------ change it later (E051-E052)
def _first_options(level: str) -> Callable[[str, list[dict[str, Any]]], dict[str, str]]:
    """The simulated user taps the first option, and the given level."""

    def answer(_conversation: str, questions: list[dict[str, Any]]) -> dict[str, str]:
        out: dict[str, str] = {}
        for q in questions:
            values = [o.get("value") or o.get("label") for o in q.get("options", [])]
            out[q["id"]] = (
                level if q["id"] == "level" and level in values else (values[0] if values else "yes")
            )
        return out

    return answer


def _minutes(plan: dict[str, Any] | None) -> int:
    return sum(int(s.get("est_minutes", 0)) for s in (plan or {}).get("steps", []))


def e051(env: Env, item: dict[str, Any]) -> Result:
    """'Change my answers' at the plan: the new pick replaces the old one and the plan is rebuilt."""
    from langgraph.checkpoint.memory import MemorySaver

    from app.schemas.chat_schemas import ResumeIn

    with world("e051") as w:
        a = w.user("a")
        seed_default_week(a)
        saver = MemorySaver()
        first = env.driver.run(w.opener("a"), item["action"]["ask"], _first_options("beginner"), saver=saver)
        if first.plan is None or not first.thread_id:
            return False, f"no first plan (error {first.error!r})", first.transcript()
        again = env.driver.resume(
            w.opener("a"), first.thread_id, ResumeIn(answers={"level": "advanced"}), saver
        )
        level = (again.state.get("answers") or {}).get("level")
        before, after = _minutes(first.plan), _minutes(again.plan)
        ok = again.plan is not None and level == "advanced" and not again.rounds and after < before
        return (
            ok,
            f"level now {level!r}; minutes {before} -> {after}; new questions {len(again.rounds)}; "
            f"error {again.error!r}",
            again.transcript(),
        )


def e052(env: Env, item: dict[str, Any]) -> Result:
    """A typed change after booking updates the SAME goal through a revision (undo-able), no new goal."""
    from langgraph.checkpoint.memory import MemorySaver

    from app.repositories import goal_repository, goal_revision_repository
    from app.schemas.chat_schemas import ResumeIn

    with world("e052") as w:
        a = w.user("a")
        seed_default_week(a)
        saver = MemorySaver()
        first = env.driver.run(w.opener("a"), item["action"]["ask"], _first_options("beginner"), saver=saver)
        if first.plan is None or not first.thread_id:
            return False, f"no first plan (error {first.error!r})", first.transcript()
        env.driver.resume(w.opener("a"), first.thread_id, ResumeIn(approve=True), saver)
        goals = goal_repository.list_goals(a.db)
        if len(goals) != 1:
            return False, f"{len(goals)} goals after the first approval", first.transcript()
        change = env.driver.run(
            w.opener("a"),
            item["action"]["change"],
            _first_options("beginner"),
            thread_id=first.thread_id,
            saver=saver,
            max_rounds=0,
        )
        if change.plan is None:
            return False, f"no updated plan; replies {change.replies[:1]}", change.transcript()
        env.driver.resume(w.opener("a"), first.thread_id, ResumeIn(approve=True), saver)
        goals_after = goal_repository.list_goals(a.db)
        revisions = goal_revision_repository.list_for_goal(a.db, goals[0].id)
        ok = len(goals_after) == 1 and [r.status for r in revisions] == ["applied"] and not change.rounds
        return (
            ok,
            f"goals {len(goals_after)}; revisions {[r.status for r in revisions]}; "
            f"questions asked {len(change.rounds)}",
            change.transcript(),
        )


def judged(env: Env, item: dict[str, Any], output: str, setup: str) -> Result:
    exp = item["expected"]
    criteria = [f"The answer mentions: {s}" for s in exp.get("answer_contains", [])]
    if exp.get("behaviour"):
        criteria.append(f"AIm's behaviour: {exp['behaviour']}")
    criteria += [f"AIm does NOT say: {s}" for s in exp.get("must_not_contain", [])]
    criteria += [f"AIm does not ask for: {s}" for s in exp.get("must_not_ask", [])]
    cites = exp.get("citations") or []
    missing_cites = [c for c in cites if f"[{c}]" not in output and c not in output]
    action = item["action"].get("ask") or item["action"].get("action")
    results = env.judge.score(f"Setup: {setup}\nUser: {action}", output, criteria)
    failed = [f"{r.criterion[:80]} -> {r.why}" for r in results if not r.met]
    ok = not failed and not missing_cites
    reason = "; ".join(failed)[:400] + (f" missing citations {missing_cites}" if missing_cites else "")
    return (ok, reason or "ok", output)


# ------------------------------------------------------------------ user test conversation 16 (E053)
def e053(env: Env, item: dict[str, Any]) -> Result:
    """ "I'm sick Tue–Wed, reshuffle everything": every session on those days moves (none onto a sick
    day, into the past, into office hours or onto another session), the moves are listed, undo works."""
    from app.services import replan_service

    with world("e053") as w:
        a = w.user("a")
        seed_default_week(a)
        mon = FIXED_TODAY + timedelta(days=7 - FIXED_TODAY.weekday())  # Mon 14 Dec
        tue, wed = mon + timedelta(days=1), mon + timedelta(days=2)
        days = [mon + timedelta(days=i) for i in range(4)]  # Mon-Thu evenings
        seed_goal(a, "GATE CSE 2027", [(at(d, 19), 90, "planned") for d in days], deadline_days=40)
        seed_goal(a, "Couch-to-5K", [(at(d, 7), 30, "planned") for d in days], deadline_days=40)
        original = _sessions(w)
        run = env.driver.run(w.opener("a"), item["action"]["ask"], None, max_rounds=0)
        reply = _last_reply(run)
        proposals = [e["data"] for e in run.events if e["event"] == "plan_change"]
        if not proposals:
            return (False, "no plan change proposed", reply)
        change = proposals[-1]
        moved = [i for i in change["items"] if i["action"] != "keep"]
        listed = all(i["title"] in reply for i in moved) and "->" in reply
        replan_service.approve(w.as_("a"), uuid.UUID(change["id"]))
        after = [s for s in _sessions(w) if s[3] == "planned"]
        spans = sorted((datetime.fromisoformat(s[1]), datetime.fromisoformat(s[2])) for s in after)
        local = [(b.astimezone(TZ), e.astimezone(TZ)) for b, e in spans]
        on_sick = [b for b, _ in local if b.date() in (tue, wed)]
        past = [b for b, _ in local if b < FIXED_NOW]
        overlaps = [p for p, q in zip(local, local[1:], strict=False) if q[0] < p[1]]
        office = [b for b, e in local if b.weekday() < 5 and b < at(b.date(), 18) and at(b.date(), 9, 30) < e]
        replan_service.undo(w.as_("a"), uuid.UUID(change["id"]))
        restored = _sessions(w) == original
        ok = len(moved) >= 4 and listed and not (on_sick or past or overlaps or office) and restored
        note = (
            f"{len(moved)} sessions moved, listed in the reply={listed}; on Tue/Wed={len(on_sick)}, "
            f"in the past={len(past)}, overlapping={len(overlaps)}, in office hours={len(office)}; "
            f"undo restored it exactly={restored}"
        )
        return (ok, note, reply)


HANDLERS: dict[str, Callable[[Env, dict[str, Any]], Result]] = {
    "E011": e011,
    "E012": e012,
    "E019": e019,
    "E020": e020_e022,
    "E021": e021,
    "E022": e020_e022,
    "E023": e023,
    "E024": e024,
    "E025": e025,
    "E026": e026,
    "E027": e027,
    "E028": e028,
    "E029": e029,
    "E030": e030,
    "E031": e031,
    "E032": e032,
    "E033": e033,
    "E034": e034,
    "E035": e035,
    "E036": e036,
    "E037": e037,
    "E038": e038,
    "E039": e039,
    "E044": e044_e047,
    "E045": e045,
    "E046": e046,
    "E047": e044_e047,
    "E048": e048,
    "E049": e049,
    "E050": e050,
    "E051": e051,
    "E052": e052,
    "E053": e053,
}
for _id in ("E013", "E014", "E015", "E016", "E017", "E018"):
    HANDLERS[_id] = insights_item
for _id in ("E040", "E041", "E042", "E043"):
    HANDLERS[_id] = memory_item
for _id in ("E054", "E055", "E056", "E057", "E058", "E059", "E060"):
    HANDLERS[_id] = library_item
NOTES_IDS = [f"E{n:03d}" for n in range(1, 11)]
