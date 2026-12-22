"""Compare day_cycle receipts with two OpenAI cost exports. Reads local files only."""

import argparse
import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

MODEL = "gpt-6-luna"
TRANSCRIBE = "gpt-transcribe"
SEARCH = "web search tool calls"


def units(row):
    usage = row["usage"]
    if row["kind"] == "stt":
        if row["model"] != TRANSCRIBE or usage.get("type") != "duration":
            raise ValueError("Expected a duration receipt")
        return Counter({TRANSCRIBE: usage["seconds"]})
    if not row["model"].startswith(MODEL):
        raise ValueError("Unexpected reply model")
    details = usage["input_tokens_details"]
    cached = details["cached_tokens"]
    writes = details.get("cache_write_tokens", 0)
    extended = details.get("cache_write_tokens_details", {}).get("ttl_12h_tokens", 0)
    # 캐시 읽기와 쓰기는 입력에 포함돼요. 추론 토큰도 출력에 이미 들어 있어요.
    counts = Counter({
        f"{MODEL}, input": usage["input_tokens"] - cached - writes,
        f"{MODEL}, cached input": cached,
        f"{MODEL}, cache writes": writes - extended,
        f"{MODEL}, cache writes - 12hr": extended,
        f"{MODEL}, output": usage["output_tokens"],
        SEARCH: row["actions"].count("search"),
    })
    if min(counts.values()) < 0:
        raise ValueError("Inconsistent token counts")
    return counts


def expected(rows, *, earlier=False):
    if not rows or not rows[0].get("live") or (not earlier and rows[-1]["event"] != "done"):
        raise ValueError("Expected a live log ending in a completed run")
    if sum(row["event"] == "ready" for row in rows) != 1:
        raise ValueError("Pass each log separately")
    counts, days, seen, pending = Counter(), set(), set(), set()
    for row in rows:
        if row["event"] not in ("send", "receipt"):
            continue
        key = row["session"], row["step"], row["kind"]
        days.add(row["utc"][:10])
        if row["event"] == "send":
            if key in seen:
                raise ValueError("Duplicate request")
            seen.add(key)
            pending.add(key)
        else:
            if key not in pending:
                raise ValueError("Unmatched receipt")
            pending.remove(key)
            counts.update(units(row))
    if not seen or pending or (rows[-1]["event"] == "done" and rows[-1]["calls"] != len(seen)):
        raise ValueError("Missing receipts. Do not replay paid requests.")
    return days, counts


def export(path, days):
    amounts, counts = Counter(), Counter()
    projects, covered = set(), set()
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            date = row["start_time_iso"][:10]
            covered.add(date)
            if not row["amount_value"]:
                continue
            projects.add((row["organization_id"], row["project_id"]))
            if not row["line_item"] or row["amount_currency"].lower() != "usd":
                raise ValueError("Choose cost data grouped by line item, in USD")
            if date in days:
                counts[row["line_item"]] += Decimal(row["quantity"])
                amounts[row["line_item"]] += Decimal(row["amount_value"])
    if days - covered or len(projects) > 1 or any(not org or not pid for org, pid in projects):
        raise ValueError("Check UTC dates and single-project scope")
    return projects, amounts, counts


def compare(rows, before, after, previous=()):
    days, usage = expected(rows)
    sessions = {r["session"] for r in rows if r["event"] == "send"}
    for part in previous:
        # 중단된 검사도 이미 청구된 요청은 포함하고, 반복 실행은 따로 살펴봐요.
        prior_days, prior_usage = expected(part, earlier=True)
        prior_sessions = {r["session"] for r in part if r["event"] == "send"}
        if sessions & prior_sessions:
            raise ValueError("Overlapping sessions. Check for repeated requests.")
        sessions.update(prior_sessions)
        days.update(prior_days)
        usage.update(prior_usage)
    old, amounts0, counts0 = export(before, days)
    new, amounts, counts = export(after, days)
    if not new or (old and old != new):
        raise ValueError("Check project selection in the two exports")
    # 일반 뺄셈은 음수 차이를 버리므로 subtract로 감소한 항목도 확인해요.
    amounts.subtract(amounts0)
    counts.subtract(counts0)
    if counts != usage or any(value < 0 or (value and not usage[name]) for name, value in amounts.items()):
        raise ValueError("Usage differs. Check billing lag, concurrent activity and export filters.")
    return {key: (qty, amounts[key]) for key, qty in usage.items() if qty}


def read_log(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("log", type=Path)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--previous", type=Path, action="append", default=[],
                        help="Earlier log with distinct sessions and a receipt for every request")
    args = parser.parse_args()
    result = compare(read_log(args.log), args.before, args.after, map(read_log, args.previous))
    for name, (qty, value) in result.items():
        print(f"{name:34} {qty:>9}  USD {value:.10f}")
    print(f"Total USD {sum(amount for _, amount in result.values()):.10f}")


if __name__ == "__main__":
    main()
