#!/usr/bin/env python3
"""Pick /review lenses for a PR.

Usage:
  pick-lenses.py --repo owner/name --pr N [--lens slug ...] [--max 2] [--format json|prompt]

Reads lenses/index.json next to this skill. Forced lenses (--lens) are always
included. Auto-picked lenses score on repo weight, changed-path/title keyword
hits, and whether the person is a requested or past reviewer. The PR author is
never auto-picked. --format json (default) prints
{"lenses": [{"slug", "name", "area", "path", "reason"}]}. --format prompt prints the
review-guidance block for a child prompt: themes.md verbatim plus one lens pointer per pick.
Missing lens directory or index yields an empty list, not an error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(os.path.abspath(__file__)).parent.parent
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
    ap.add_argument("--format", choices=["json", "prompt"], default="json")
    args = ap.parse_args()

    index_file = LENS_DIR / "index.json"
    if not index_file.exists():
        emit([], args.format, f"no lens index at {index_file}")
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
        p["area"] = index[p["slug"]].get("area", "their areas")
        p["path"] = str(LENS_DIR / f"{p['slug']}.md")
    emit(picked, args.format)
    return 0


def emit(picked: list[dict], fmt: str, note: str | None = None) -> None:
    if fmt == "json":
        out = {"lenses": picked}
        if note:
            out["note"] = note
        print(json.dumps(out, indent=2))
        return
    lines = [(SKILL_DIR / "themes.md").read_text().rstrip(), ""]
    if picked:
        lines.append("### Reviewer lenses")
        lines.append("")
        for p in picked:
            lines.append(
                f"- For deeper context on how {p['name']} reviews {p['area']}, read "
                f"`{p['path']}` ({p['reason']})."
            )
        lines += [
            "",
            "Read each lens before reviewing and do an extra pass through its focus areas and",
            "checklist, using its severity calibration and voice for the findings it raises. Open a",
            "lens's evidence directory only when a finding needs provenance. Lenses are evidence-based",
            "approximations: never write as the person or imply they reviewed the PR. Tag lens-driven",
            "findings `(lens: <slug>)`.",
        ]
    names = ", ".join(p["slug"] for p in picked) or "none"
    lines += ["", f"Start your report with `Lenses applied: {names}`."]
    print("\n".join(lines))


if __name__ == "__main__":
    sys.exit(main())
