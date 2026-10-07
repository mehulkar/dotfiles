#!/usr/bin/env python3
"""Record (or summarize) the cost of one completed /review child in the review cost ledger.

Record, once per review child after its callback (idempotent per child session):

    record-review-cost.py --pr <full PR URL> --session <child session JSONL> [--model <provider/model>]

Summarize:

    record-review-cost.py --summary [--by pr|author|model|day]

Ledger: ~/.config/herdr/review-costs.jsonl, one JSON object per review child:
{recorded_at, pr_url, repository, number, author, title, model, session_id, tokens{...}, total_tokens, cost}
"""

import argparse
import fcntl
import json
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

LEDGER = Path.home() / ".config/herdr/review-costs.jsonl"
TOKEN_FIELDS = ("input", "output", "cacheRead", "cacheWrite")


def session_usage(path):
    totals = {field: 0 for field in TOKEN_FIELDS}
    cost = 0.0
    model = None
    for line in Path(path).expanduser().open():
        if not line.strip():
            continue
        entry = json.loads(line)
        usages = []
        if entry.get("type") == "message":
            message = entry.get("message") or {}
            if message.get("role") == "assistant" and message.get("model"):
                provider = message.get("provider")
                model = f"{provider}/{message['model']}" if provider else message["model"]
            if message.get("usage"):
                usages.append(message["usage"])
        elif entry.get("type") in {"compaction", "branch_summary"} and entry.get("usage"):
            usages.append(entry["usage"])
        for usage in usages:
            for field in TOKEN_FIELDS:
                totals[field] += int(usage.get(field) or 0)
            cost += float((usage.get("cost") or {}).get("total") or 0)
    return totals, round(cost, 4), model


def pr_details(url):
    match = re.match(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)", url)
    if not match:
        raise SystemExit(f"--pr must be a full GitHub PR URL: {url}")
    result = subprocess.run(["gh", "pr", "view", url, "--json", "author,title"], capture_output=True, text=True)
    data = json.loads(result.stdout) if result.returncode == 0 else {}
    return match.group(1), int(match.group(2)), (data.get("author") or {}).get("login"), data.get("title")


def read_ledger():
    if not LEDGER.exists():
        return []
    return [json.loads(line) for line in LEDGER.read_text().splitlines() if line.strip()]


def record(args):
    session_id = Path(args.session).stem.rsplit("_", 1)[-1]
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.with_suffix(".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if any(entry.get("session_id") == session_id for entry in read_ledger()):
            print(f"already recorded: {session_id}")
            return
        tokens, cost, model = session_usage(args.session)
        repository, number, author, title = pr_details(args.pr)
        entry = {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "pr_url": args.pr,
            "repository": repository,
            "number": number,
            "author": author,
            "title": title,
            "model": args.model or model,
            "session_id": session_id,
            "tokens": tokens,
            "total_tokens": sum(tokens.values()),
            "cost": cost,
        }
        with LEDGER.open("a") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
    print(json.dumps(entry, sort_keys=True))


def summary(args):
    groups = defaultdict(lambda: {"reviews": 0, "cost": 0.0, "tokens": 0})
    for entry in read_ledger():
        key = {
            "pr": entry["pr_url"],
            "author": entry.get("author") or "unknown",
            "model": entry.get("model") or "unknown",
            "day": entry["recorded_at"][:10],
        }[args.by]
        groups[key]["reviews"] += 1
        groups[key]["cost"] += entry.get("cost") or 0
        groups[key]["tokens"] += entry.get("total_tokens") or 0
    total = sum(group["cost"] for group in groups.values())
    for key, group in sorted(groups.items(), key=lambda item: -item[1]["cost"]):
        print(f"${group['cost']:8.2f}  {group['reviews']:4d} reviews  {group['tokens']:>12,} tokens  {key}")
    print(f"${total:8.2f}  total")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pr")
    parser.add_argument("--session")
    parser.add_argument("--model")
    parser.add_argument("--summary", action="store_true")
    parser.add_argument("--by", choices=["pr", "author", "model", "day"], default="pr")
    args = parser.parse_args()
    if args.summary:
        summary(args)
    elif args.pr and args.session:
        record(args)
    else:
        parser.error("use --pr and --session to record, or --summary")


if __name__ == "__main__":
    sys.exit(main())
