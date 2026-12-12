"""
run_evals.py — Runs AIm's evaluation sets, records them in Langfuse and writes the SLO report.

Called by: a person, from backend/:   uv run python ../evaluation/run_evals.py --run-name baseline
Calls:     aim_eval/* (runtime, chat_driver, golden, features, judge, links, slo), langfuse
Tested in: backend/tests/unit/evals/test_eval_scoring.py (scoring rules); the runs themselves

What one run does:
  1. uploads evaluation/datasets/aim_golden_v1.jsonl and aim_eval_v1.jsonl to Langfuse as datasets
     aim-golden-v1 and aim-eval-v1 (item id = "<dataset>-<item id>", so re-running updates, never duplicates);
  2. calibrates the judge (aim_eval/judge.py CALIBRATION);
  3. runs every golden item through the real chat path (fixed clock 2026-12-09 10:00 IST, fresh test
     users on the Neon DEV branch, rolled back afterwards), then every feature item;
  4. scores them (code assertions for "deterministic", the calibrated judge for "judge"),
  5. records a Langfuse experiment run per dataset with one score per SLO key and item;
  6. writes evaluation/reports/<run>.json (everything) and backend/app/reports/slo_latest.json
     (also stored in the eval_reports table of the DEV database, migration 0019)
     (the SLO table only, read by GET /api/v1/admin/slo-report).

Spend: REAL OpenAI calls (LLM_MODEL_* for AIm, gpt-5.4-nano for the judge). --cap (USD) is a hard stop:
items that would pass it are recorded as "skipped: budget". The default test run never runs this.
Only the Neon DEV database is accepted; nothing is committed to it.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path[:0] = [str(BACKEND), str(Path(__file__).resolve().parent)]
# Process-only settings for the run (the .env file is never changed):
os.environ.setdefault("AI_CALLS_PER_DAY", "1000000")  # the eval makes many calls; the $ cap guards spend
os.environ.setdefault("AI_CALLS_PER_USER_PER_DAY", "150")
os.environ["R2_ENABLED"] = "false"  # never touch Cloudflare R2 from an evaluation
# the .env limits are for one person; the eval runs 4 chats at once (Tavily allows far more)
os.environ.setdefault("PROVIDER_REQUESTS_PER_MINUTE", "60")
os.environ.setdefault("OPEN_WEB_SEARCHES_PER_MINUTE", "40")
os.environ["REDIS_ENABLED"] = "false"  # nor Upstash
os.environ.setdefault("LOG_LEVEL", "WARNING")

DATASETS = {
    "aim-golden-v1": ROOT / "evaluation/datasets/aim_golden_v1.jsonl",
    "aim-eval-v1": ROOT / "evaluation/datasets/aim_eval_v1.jsonl",
}
REPORTS = ROOT / "evaluation" / "reports"
APP_REPORT = BACKEND / "app" / "reports" / "slo_latest.json"


def load(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


# ------------------------------------------------------------------ Langfuse
def langfuse_client(settings: Any) -> Any:
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    from langfuse import Langfuse

    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        base_url=settings.langfuse_base_url,
        environment="development",
    )


def upload_datasets(lf: Any, data: dict[str, list[dict[str, Any]]]) -> None:
    for name, items in data.items():
        lf.create_dataset(
            name=name,
            description=f"AIm evaluation set ({len(items)} items), see evaluation/README.md",
            metadata={"source": f"evaluation/datasets/{DATASETS[name].name}"},
        )
        for item in items:
            payload = {k: v for k, v in item.items() if k not in ("expected",)}
            lf.create_dataset_item(
                dataset_name=name,
                id=f"{name}-{item['id']}",
                input=payload,
                expected_output=item.get("expected"),
                metadata={
                    "id": item["id"],
                    "slo": item.get("slo", []),
                    "check": item.get("check", "judge+code"),
                },
            )
        log(f"Langfuse dataset {name}: {len(items)} items up to date")


def record_run(
    lf: Any, name: str, run_name: str, results: dict[str, dict[str, Any]], meta: dict[str, str]
) -> str | None:
    """A Langfuse experiment run over the dataset: the task returns the result computed above
    (the run already happened), the evaluator turns each SLO result into a score."""
    from langfuse import Evaluation

    dataset = lf.get_dataset(name)

    def task(*, item: Any, **_: Any) -> Any:
        result = results.get((item.metadata or {}).get("id", ""), {})
        return {k: v for k, v in result.items() if k not in ("plan", "produced")}

    def evaluator(*, output: Any, **_: Any) -> list[Any]:
        out = []
        for key, r in (output or {}).get("slo", {}).items():
            if r.get("pass") is None:
                continue
            out.append(
                Evaluation(name=key, value=1.0 if r["pass"] else 0.0, comment=str(r.get("reason", ""))[:500])
            )
        return out

    result = dataset.run_experiment(
        name=f"AIm SLO eval {name}",
        run_name=run_name,
        task=task,
        evaluators=[evaluator],
        max_concurrency=8,
        metadata=meta,
    )
    return getattr(result, "experiment_id", None)


# ------------------------------------------------------------------ main
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--run-name", default=f"run-{datetime.now():%Y%m%d-%H%M}")
    parser.add_argument("--cap", type=float, default=3.5, help="hard spend cap for this run, USD")
    parser.add_argument("--only", choices=["golden", "eval", "both"], default="both")
    parser.add_argument("--ids", default="", help="comma-separated item ids (a quick partial run)")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--transcripts", default="", help="folder: write each golden chat as <id>.txt")
    parser.add_argument("--no-langfuse", action="store_true")
    args = parser.parse_args()

    from aim_eval import features, golden, slo
    from aim_eval.chat_driver import Driver
    from aim_eval.judge import Judge, calibrate
    from aim_eval.links import LinkChecker
    from aim_eval.runtime import (
        JUDGE_MODEL,
        BudgetExceeded,
        CostMeter,
        CountingEmbedder,
        EvalGateway,
        UsageCallback,
        cleanup_leftovers,
        engine,
        metered_openai_gateway,
        owner_url,
    )

    from app.core.config import get_settings
    from app.integrations.web_search import build_web_search
    from app.rag.embedder import OpenAIEmbedder

    settings = get_settings()
    from app.core.network import force_ipv4

    force_ipv4(settings.net_force_ipv4)  # NET_FORCE_IPV4: broken-IPv6 networks
    owner_url()  # stops here unless DB_MIGRATION_URL is the Neon DEV branch
    if not settings.openai_api_key:
        log("OPENAI_API_KEY is not set: nothing to run")
        return 2
    wanted = {i.strip() for i in args.ids.split(",") if i.strip()}
    data = {name: load(path) for name, path in DATASETS.items()}
    golden_items = (
        [i for i in data["aim-golden-v1"] if not wanted or i["id"] in wanted] if args.only != "eval" else []
    )
    eval_items = (
        [i for i in data["aim-eval-v1"] if not wanted or i["id"] in wanted] if args.only != "golden" else []
    )

    lf = None if args.no_langfuse else langfuse_client(settings)
    callbacks: list[Any] = []
    if lf is not None:
        upload_datasets(lf, data)
        from langfuse.langchain import CallbackHandler

        callbacks.append(CallbackHandler(public_key=settings.langfuse_public_key))
    meter = CostMeter(cap_usd=args.cap)
    usage = UsageCallback(meter, settings.llm_model_smart)
    gateway = EvalGateway(metered_openai_gateway(settings, callbacks, usage), meter)
    search = build_web_search(settings)
    embedder = CountingEmbedder(OpenAIEmbedder(settings), meter)
    judge = Judge(settings, meter, callbacks)
    links = LinkChecker()
    driver = Driver(gateway, search, embedder)
    started = time.time()
    # the code under test is the code loaded NOW (commits made while the run goes on don't count)
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT
    ).stdout.strip()

    log("Calibrating the judge")
    calibration = calibrate(judge)
    log(f"Judge agreement {calibration['agreement']:.0%} on {calibration['cases']} labelled cases")

    def safe(fn: Any, item: dict[str, Any]) -> dict[str, Any]:
        try:
            meter.guard(reserve_usd=0.03)
            return fn(item)
        except BudgetExceeded as error:
            return {
                "id": item["id"],
                "error": f"skipped: budget ({error})",
                "slo": {k: {"pass": None, "reason": "skipped: budget"} for k in item["slo"]},
            }
        except Exception as error:  # noqa: BLE001 - a crash is a failure of that item, reported with its type
            traceback.print_exc()
            return {
                "id": item["id"],
                "error": f"crashed: {type(error).__name__}: {str(error)[:200]}",
                "slo": {
                    k: {"pass": False, "reason": f"crashed: {type(error).__name__}"} for k in item["slo"]
                },
            }

    golden_results: dict[str, dict[str, Any]] = {}
    if golden_items:
        log(f"Golden set: {len(golden_items)} items, {args.workers} at a time")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {
                i["id"]: pool.submit(safe, lambda it: golden.run_item(it, driver, judge, links), i)
                for i in golden_items
            }
            for gid, fut in futures.items():
                golden_results[gid] = fut.result()
                r = golden_results[gid]
                transcript = r.pop("transcript", "")
                if args.transcripts and transcript:
                    folder = Path(args.transcripts)
                    folder.mkdir(parents=True, exist_ok=True)
                    (folder / f"{gid}.txt").write_text(transcript, encoding="utf-8")
                fails = [k for k, v in r.get("slo", {}).items() if v.get("pass") is False]
                log(
                    f"  {gid}: {'ERROR ' + r['error'] if r.get('error') else ('fail ' + ','.join(fails) if fails else 'pass')}  (${meter.spent_usd:.3f})"
                )

    eval_results: dict[str, dict[str, Any]] = {}
    if eval_items:
        env = features.Env(driver, judge, links, gateway, search, embedder, golden_results)

        def as_result(item: dict[str, Any], res: tuple[bool | None, str, str]) -> dict[str, Any]:
            passed, reason, output = res
            return {
                "id": item["id"],
                "feature": item.get("feature"),
                "check": item.get("check"),
                "slo": {k: {"pass": passed, "reason": reason} for k in item["slo"]},
                "output": output[:1500],
            }

        notes = [i for i in eval_items if i["id"] in features.NOTES_IDS]
        if notes:
            log(f"Notes items: {len(notes)}")

            def record(item: dict[str, Any], res: tuple[bool | None, str, str]) -> None:
                eval_results[item["id"]] = as_result(item, res)

            try:
                meter.guard(reserve_usd=0.05)
                features.NotesWorld(env).run_all(notes, record)
            except BudgetExceeded:
                pass
            except Exception as error:  # noqa: BLE001
                traceback.print_exc()
                for item in notes:
                    eval_results.setdefault(
                        item["id"], as_result(item, (False, f"crashed: {type(error).__name__}", ""))
                    )
            for item in notes:
                eval_results.setdefault(item["id"], as_result(item, (None, "skipped: budget", "")))
        others = [i for i in eval_items if i["id"] not in features.NOTES_IDS]
        log(f"Feature items: {len(others)}")

        def one(item: dict[str, Any]) -> dict[str, Any]:
            return safe(lambda it: as_result(it, features.HANDLERS[it["id"]](env, it)), item)

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for item, res in zip(others, pool.map(one, others)):
                eval_results[item["id"]] = res
        for iid in sorted(eval_results):
            r = eval_results[iid]
            states = {v.get("pass") for v in r.get("slo", {}).values()}
            label = "BLOCKED" if states == {None} else ("pass" if states == {True} else "FAIL")
            log(
                f"  {iid}: {label} - {r.get('error') or next(iter(r.get('slo', {}).values()), {}).get('reason', '')[:110]}"
            )

    items = list(golden_results.values()) + list(eval_results.values())
    latencies = {
        "first": [
            r["latency"]["first_event_s"]
            for r in golden_results.values()
            if (r.get("latency") or {}).get("first_event_s") is not None
        ],
        "plan": [
            r["latency"]["plan_s"]
            for r in golden_results.values()
            if (r.get("latency") or {}).get("plan_s") is not None
        ],
    }
    table = slo.compute(items, latencies)
    if calibration["agreement"] < 0.8:
        for row in table.values():
            row["note"] = (row.get("note", "") + " judge not calibrated").strip()
    report = {
        "run": args.run_name,
        "started": datetime.fromtimestamp(started, UTC).isoformat(),
        "finished": datetime.now(UTC).isoformat(),
        "minutes": round((time.time() - started) / 60, 1),
        "commit": commit,
        "clock": "2026-12-09T10:00:00+05:30",
        "models": {"aim": settings.llm_model_smart, "judge": JUDGE_MODEL},
        "judge_calibration": calibration,
        "cost": meter.summary(),
        "slo": table,
        "counts": {
            s: sum(1 for r in table.values() if r["status"] == s)
            for s in ("PASS", "LIMITED", "FAIL", "BLOCKED")
        },
        "worst": slo.worst(items),
        "items": [{k: v for k, v in r.items() if k not in ("plan", "produced")} for r in items],
        "links_checked": links.checked(),
        "leftover_test_users": cleanup_leftovers(),
    }
    if lf is not None:
        meta = {"run": args.run_name, "commit": commit}
        try:
            for name, results in (("aim-golden-v1", golden_results), ("aim-eval-v1", eval_results)):
                if results:
                    report.setdefault("langfuse", {})[name] = record_run(
                        lf, name, args.run_name, results, meta
                    )
            lf.flush()
        except Exception as error:  # noqa: BLE001 - the local report is still written
            report["langfuse_error"] = f"{type(error).__name__}: {str(error)[:200]}"
            traceback.print_exc()
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / f"{args.run_name}.json").write_text(
        json.dumps(report, indent=2, default=str, ensure_ascii=False), encoding="utf-8"
    )
    if not wanted and args.only == "both":
        APP_REPORT.parent.mkdir(parents=True, exist_ok=True)
        summary = {
            k: report[k] for k in ("run", "finished", "commit", "models", "cost", "slo", "counts", "worst")
        }
        summary["judge_agreement"] = calibration["agreement"]
        APP_REPORT.write_text(
            json.dumps(summary, indent=2, default=str, ensure_ascii=False), encoding="utf-8"
        )
        try:  # Operations reads the newest report from the database too (migration 0019)
            from sqlalchemy.orm import Session

            from app.repositories import eval_report_repository

            with Session(engine()) as db, db.begin():
                eval_report_repository.add(db, summary)
        except Exception as error:  # noqa: BLE001 - the file is still written
            log(f"SLO report not stored in the database: {type(error).__name__}")
    log(
        f"Done: {report['counts']}  spent ${meter.spent_usd:.3f} of ${args.cap:.2f}  -> evaluation/reports/{args.run_name}.json"
    )
    for key, row in table.items():
        log(
            f"  {row['status']:8} {key:28} {row.get('display', '-')}  (target {row['target']}, measured {row.get('measured')})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
