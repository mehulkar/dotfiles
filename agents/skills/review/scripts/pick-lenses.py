#!/usr/bin/env python3
"""Pick /review lenses for a PR.

Usage:
  pick-lenses.py --repo owner/name --pr N [--lens slug ...] [--max 2]

Reads lenses/index.json next to this skill. Forced lenses (--lens) are always
included. Auto-picked lenses score on repo weight, changed-path/title keyword
hits, and whether the person is a requested or past reviewer. The PR author is
never auto-picked. Prints JSON: {"lenses": [{"slug", "name", "path", "reason"}]}.
Missing lens directory or index yields an empty list, not an error.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
LENS_DIR = SKILL_DIR / "lenses"
THRESHOLD = 3
REVIEWER_BONUS = 10
KEYWORD_CAP = 4


def gh_pr(repo: str, pr: str) -> dict:
    out = subprocess.run(
        [
            "gh", "pr", "view", pr, "--repo", repo, "--json",
            "title,author,files,reviewRequests,reviews,latestReviews",
        ],
        check=True, capture_output=True, text=True,
    ).stdout
    return json.loads(out)


def tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", text.lower()) if t}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--pr", required=True)
    ap.add_argument("--lens", action="append", default=[])
    ap.add_argument("--max", type=int, default=2, help="max auto-picked lenses")
    args = ap.parse_args()

    index_file = LENS_DIR / "index.json"
    if not index_file.exists():
        print(json.dumps({"lenses": [], "note": f"no lens index at {index_file}"}))
        return 0
    index = {k: v for k, v in json.loads(index_file.read_text()).items() if not k.startswith("_")}

    unknown = [s for s in args.lens if s not in index]
    if unknown:
        print(f"unknown lens(es): {', '.join(unknown)}; known: {', '.join(sorted(index))}", file=sys.stderr)
        return 2

    pr = gh_pr(args.repo, args.pr)
    repo_name = args.repo.split("/")[-1]
    author = (pr.get("author") or {}).get("login", "").lower()
    reviewers = {
        (r.get("login") or "").lower()
        for r in pr.get("reviewRequests") or []
    } | {
        ((r.get("author") or {}).get("login") or "").lower()
        for r in (pr.get("reviews") or []) + (pr.get("latestReviews") or [])
    }
    toks = tokens(pr.get("title", ""))
    for f in pr.get("files") or []:
        toks |= tokens(f.get("path", ""))

    picked = []
    for slug in dict.fromkeys(args.lens):
        picked.append({"slug": slug, "reason": "forced with --lens"})

    scored = []
    for slug, meta in index.items():
        if slug in args.lens:
            continue
        login = meta["login"].lower()
        if login == author:
            continue
        reasons, score = [], 0
        repo_w = meta.get("repos", {}).get(repo_name, 0)
        if repo_w:
            score += repo_w
            reasons.append(f"repo {repo_name} (+{repo_w})")
        hits = sorted(set(meta.get("keywords", [])) & toks)
        if hits:
            score += min(len(hits), KEYWORD_CAP)
            reasons.append("areas: " + ", ".join(hits[:6]))
        if login in reviewers:
            score += REVIEWER_BONUS
            reasons.append(f"{meta['login']} is a requested or past reviewer")
        if score >= THRESHOLD:
            scored.append((score, slug, "; ".join(reasons)))

    scored.sort(key=lambda x: (-x[0], x[1]))
    for score, slug, reason in scored[: args.max]:
        picked.append({"slug": slug, "reason": f"auto (score {score}): {reason}"})

    for p in picked:
        p["name"] = index[p["slug"]]["name"]
        p["path"] = str(LENS_DIR / f"{p['slug']}.md")
    print(json.dumps({"lenses": picked}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
