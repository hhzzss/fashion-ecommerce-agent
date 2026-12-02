"""可重复的离线 / 真实 Agent 任务评测，不把固定工作流分数当作模型分数。"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import config_data as config
from agent import AgentService
from database import ShopDatabase


def evaluate(mode="demo"):
    cases = json.loads((config.BASE_DIR / "eval_cases.json").read_text(encoding="utf-8"))
    work = config.BASE_DIR / "work"
    work.mkdir(exist_ok=True)
    rows = []
    with TemporaryDirectory(dir=work) as tmp:
        db = ShopDatabase("sqlite:///" + (Path(tmp) / "eval.db").as_posix())
        db.init_demo()
        service = AgentService(mode=mode, database=db, history_dir=Path(tmp) / "history")
        try:
            for case in cases:
                try:
                    for turn in case["turns"]:
                        result = service.run(turn, case["id"])
                    used = [step["tool"] for step in result["trace"]]
                    checks = {
                        "tools": set(case["tools"]) == set(used),
                        "content": all(part in result["answer"] for part in case["contains"]),
                        "no_forbidden": not any(part in result["answer"] for part in case.get("not_contains", [])),
                        "sources": bool(result["sources"]) == case["source"],
                        "tool_success": not any(step["result"].get("error") for step in result["trace"]),
                    }
                    rows.append({"id": case["id"], "passed": all(checks.values()), "checks": checks,
                                 "tools": used, "latency_ms": result["latency_ms"],
                                 "answer": result["answer"], "sources": result["sources"]})
                except Exception as exc:
                    rows.append({"id": case["id"], "passed": False, "error_type": type(exc).__name__})
        finally:
            db.engine.dispose()
    return {"mode": mode, "metric": "scenario_assertions (非人工语义质量评分)",
            "total": len(rows), "passed": sum(row["passed"] for row in rows), "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["demo", "llm"], default="demo")
    parser.add_argument("--output", type=Path, default=config.BASE_DIR / "outputs" / "evaluation-demo.json")
    args = parser.parse_args()
    report = evaluate(args.mode)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{report['mode']}: {report['passed']}/{report['total']}，报告 {args.output}")
    raise SystemExit(0 if report["passed"] == report["total"] else 1)
