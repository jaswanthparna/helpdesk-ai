"""
Ask the live agent the ten test questions and record what
it really answers, including failures.

    python -m evaluation.run_questions            all questions
    python -m evaluation.run_questions 3 8        only these
    python -m evaluation.run_questions --report   rebuild reports
"""

import argparse
import json
import os
import re

from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv


FOLDER = Path(__file__).resolve().parent

README = FOLDER.parent / "README.md"

RESULTS = FOLDER / "results.json"

START = "<!-- test-results:start -->"
END = "<!-- test-results:end -->"


def check(case: dict, result: dict) -> list[str]:
    """Return the reasons why a result is not as expected."""

    problems = []

    if result["status"] != case["status"]:

        problems.append(
            f"status {result['status']}, "
            f"expected {case['status']}"
        )

    for text in case.get("contains", []):

        if text.lower() not in result["answer"].lower():

            problems.append(f"missing '{text}'")

    for text in case.get("excludes", []):

        if text.lower() in result["answer"].lower():

            problems.append(f"must not contain '{text}'")

    if "source" in case and not any(
        source.startswith(case["source"])
        for source in result["sources"]
    ):

        problems.append(f"missing source '{case['source']}'")

    if "tool" in case and case["tool"] not in result["tools"]:

        problems.append(f"missing tool '{case['tool']}'")

    return problems


def ask(cases: list[dict]) -> dict[int, dict]:

    from src.helpdesk.agent.runtime import (
        create_helpdesk_runtime,
    )
    from src.helpdesk.security.sessions import (
        login_employee,
        logout_employee,
    )

    token = login_employee("E102", os.environ["DEMO_PASSWORD"])

    results = {}

    try:

        runtime = create_helpdesk_runtime(token)

        for case in cases:

            # Each question stands on its own.

            runtime.clear_memory()

            turn = runtime.ask(case["question"])

            result = {
                "id": case["id"],
                "intent": turn.intent,
                "status": turn.response.status,
                "answer": turn.response.answer,
                "sources": list(turn.response.sources),
                "tools": list(turn.response.tools_used),
                "seconds": round(turn.latency_seconds, 1),
                "model": os.getenv("GEMINI_CHAT_MODEL"),
                "asked_at": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M UTC"
                ),
            }

            result["problems"] = check(case, result)

            results[case["id"]] = result

            print(
                f"{case['id']:>2} "
                f"{'FAIL' if result['problems'] else 'pass'} "
                f"{result['status']} {result['seconds']}s "
                f"{'; '.join(result['problems'])}"
            )

    finally:

        logout_employee(token)

    return results


def cell(text: str) -> str:

    # Citation IDs are listed by name in the source column.

    text = re.sub(r"\s*\[[A-Z-]+:v\d+:c\d+\]", "", text)

    text = text.replace("|", "\\|").replace("<", "&lt;")

    return re.sub(r"\n+", "<br>", text.strip())


def report(cases: list[dict], results: dict[int, dict]) -> str:

    passed = sum(
        not results[case["id"]]["problems"] for case in cases
    )

    lines = [
        f"**{passed} of {len(cases)} answered as expected.** "
        f"Signed in as E102, using "
        f"`{results[cases[0]['id']]['model']}`. "
        f"Last run {max(r['asked_at'] for r in results.values())}.",
        "",
        "| # | Type | Question | Agent's answer "
        "| Source or MCP tool | Time | Result |",
        "|---|---|---|---|---|---|---|",
    ]

    for case in cases:

        result = results[case["id"]]

        evidence = [
            *result["sources"],
            *(f"`{tool}`" for tool in result["tools"]),
        ]

        outcome = (
            "Failed: " + "; ".join(result["problems"])
            if result["problems"]
            else "Pass"
        )

        lines.append(
            f"| {case['id']} | {case['type']} "
            f"| {cell(case['question'])} "
            f"| {cell(result['answer'])} "
            f"| {'<br>'.join(evidence) or '-'} "
            f"| {result['seconds']} s | {cell(outcome)} |"
        )

    return "\n".join(lines)


def main() -> None:

    parser = argparse.ArgumentParser()

    parser.add_argument("ids", nargs="*", type=int)

    parser.add_argument("--report", action="store_true")

    arguments = parser.parse_args()

    load_dotenv()

    cases = json.loads(
        (FOLDER / "questions.json").read_text("utf-8")
    )

    results = {}

    if RESULTS.exists():

        results = {
            item["id"]: item
            for item in json.loads(RESULTS.read_text("utf-8"))
        }

    if not arguments.report:

        results.update(
            ask(
                [
                    case
                    for case in cases
                    if not arguments.ids
                    or case["id"] in arguments.ids
                ]
            )
        )

        RESULTS.write_text(
            json.dumps(
                [results[key] for key in sorted(results)],
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
            newline="\n",
        )

    if any(case["id"] not in results for case in cases):

        print("Some questions have no result yet.")

        return

    table = report(cases, results)

    if README.exists():

        text = README.read_text("utf-8")

        if START in text and END in text:

            before, rest = text.split(START, 1)

            after = rest.split(END, 1)[1]

            README.write_text(
                f"{before}{START}\n\n{table}\n\n{END}{after}",
                encoding="utf-8",
                newline="\n",
            )

    print(table.splitlines()[0])


if __name__ == "__main__":

    main()
