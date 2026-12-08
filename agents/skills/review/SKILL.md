---
name: review
description: Run a private PR code review through /newtask in capped "reviews" tabs of the current Herdr workspace, applying shared review themes plus per-person reviewer lenses (auto-picked by repo, area, and reviewers, or forced with --lens <person>, e.g. "review like Andrew" is --lens barba). The child reports findings plus token and dollar cost with /backtoparent; the parent includes cost in its summary and cleans up the pane. Never posts, approves, or requests changes.
---

# review: PR review in a Herdr pane

Invocation:

```text
/review [--panel | --model <provider/model> | --models <model-a,model-b,...>] [--lens <person>]... [--no-lens] [--dry-run] [--instructions <path-to-markdown-file>] <PR URL, owner/repo#N, or #N>
```

Reviews are private. Neither the parent nor any child ever posts GitHub comments, submits a review,
approves, requests changes, merges, or pushes, even when asked to "leave a review". Findings go to
the user only.

`--panel` is the standard multi-model review. It means `--models` with the exact model IDs listed one per
line in `/Users/mehulkar/.agents/skills/review/panel-models.txt`. That file is the single source of truth
for the panel; read it at invocation time and never hardcode the models elsewhere. Every other workflow
that wants the standard review (`/prtask`, EM review triage) must use `--panel`.

If `--model` is supplied, remove it from the PR arguments and pass it to `/newtask`; never silently
substitute the default model. If `--models` is supplied, split its comma-separated exact model IDs and
launch one review child per model. This is one `/review` orchestration even though it fans out to several
children. Never invoke `/review` again for that PR just to add another model. Every review child reports
its findings with `/backtoparent`. The invoking agent aggregates callbacks and closes each child pane.

If `--instructions <path>` is supplied, remove it from the PR arguments, read the markdown file, and
append its full contents to every child's review prompt (see section 3).

`--dry-run` does sections 1-3 up to the launch: resolve the PR, pick lenses, and print each child's
full prompt and name to the user. It allocates no panes and launches nothing.

### Themes and lenses

`themes.md` is the distilled "what reviewers here look for" section, grouped by theme from all the
person lenses (under 300 words). Every child prompt includes it inline. On top of that,
`lenses/<person>.md` files carry one reviewer's distinct priorities, calibration,
and voice, with raw GitHub/Slack evidence under `lenses/<person>/`. `lenses/` is a symlink into the
internal mehul-agent repo
(`mehul-agent/skills/review/lenses/`); never copy lens content into this public repo. Lenses:
`barba` (Andrew Barba), `binshtok` (Matthew Binshtok), `gengelbach` (Jay Gengelbach), `gowrie`
(Casey Gowrie), `jarneson` (Jeffrey Arneson), `matheus` (Matheus Fernandes), `mehul` (Mehul Kar).
"Review like <first name>" means `--lens <slug>`.

- `--lens <person>` (repeatable) forces those lenses, plus up to 2 auto-picked ones.
- `--no-lens` skips auto-picking; only forced lenses apply.
- Otherwise pick with `scripts/pick-lenses.py` (section 2). It scores repo, changed-path and title
  areas, and requested/past reviewers; the PR author is never auto-picked. Zero lenses is fine.

Use the same lens set for every child of one orchestration.

## No contact with other humans (MKAR-1125, hard rule)

A review is private: never post, comment, approve, request changes, request reviewers, @mention, or
message the PR author, reviewers, or anyone else, in any medium, unless Mehul explicitly asked for
that specific contact. Lenses describe how someone reviews; they are never a reason to contact that
person. Findings go only to the parent pane.

## 1. Capture and refresh the parent identity

`HERDR_WORKSPACE_ID` and `HERDR_TAB_ID` can be stale if this pane was moved.
Treat the current pane as authoritative: inspect it, compare its workspace and
tab IDs with the environment, and replace the variables when they differ.

```sh
PARENT_PANE_ID="${HERDR_PANE_ID:?review must run inside Herdr or Rex}"
PARENT_AGENT_ID="${PI_SESSION_ID:?parent Pi agent ID is unavailable}"
PARENT_PANE_JSON="$(mux pane get "$PARENT_PANE_ID")"
CURRENT_WORKSPACE_ID="$(jq -r '.result.pane.workspace_id' <<<"$PARENT_PANE_JSON")"
CURRENT_TAB_ID="$(jq -r '.result.pane.tab_id' <<<"$PARENT_PANE_JSON")"

if [[ "${HERDR_WORKSPACE_ID:-}" != "$CURRENT_WORKSPACE_ID" ]]; then
  export HERDR_WORKSPACE_ID="$CURRENT_WORKSPACE_ID"
fi
if [[ "${HERDR_TAB_ID:-}" != "$CURRENT_TAB_ID" ]]; then
  export HERDR_TAB_ID="$CURRENT_TAB_ID"
fi

PARENT_WORKSPACE_ID="$CURRENT_WORKSPACE_ID"
PARENT_TAB_ID="$CURRENT_TAB_ID"
```

Use only these refreshed `PARENT_WORKSPACE_ID` and `PARENT_TAB_ID` values for
tab creation, `/newtask`, and the child callback prompt.

## 2. Resolve the PR

The arguments identify the PR as a URL, `owner/repo#N`, or `#N`/`N`. Resolve
an omitted repository from context, then read metadata from EM's cache (title, head SHA, branch;
no GitHub call when EM tracks the PR):

```sh
python3 /Users/mehulkar/dev/vercel/vercel-core/.agents/skills/em/scripts/pr_state.py <owner/repo>#<N> --json
python3 /Users/mehulkar/.agents/skills/review/scripts/pick-lenses.py --repo <owner/repo> --pr <N> \
  [--lens <person>]... [--max 0 if --no-lens] --format prompt
```

The output is the review-guidance block for section 3. Drop `--format prompt` to see the picks as
JSON with their scoring reasons. If the lens directory is missing (dotfiles cloned without
mehul-agent), the picker emits the themes with no lenses; proceed. Fail on an unknown `--lens` slug.

## 3. Allocate review panes, then launch with /newtask

Reviews live in capped tabs labeled `reviews`, `reviews (2)`, `reviews (3)`, ... in the parent's current
workspace, with at most 4 panes per tab arranged as a grid. Never create review tabs or split panes by
hand. Allocate one pane per review child with the shared helper, which keeps one fan-out in a single tab
when it fits and opens the next numbered tab on overflow:

```sh
SLOTS="$(python3 /Users/mehulkar/.agents/skills/review/scripts/review-slots.py \
  --workspace "$PARENT_WORKSPACE_ID" --count <number of review children>)"
# {"panes": [{"pane_id": "...", "tab_id": "..."}, ...]}
```

Invoke `/newtask` once per review child, passing one allocated pane each:

```text
/newtask [--model <REVIEW_MODEL>] --workspace <PARENT_WORKSPACE_ID> --tab <SLOT_TAB_ID> --pane <SLOT_PANE_ID> <REVIEW PROMPT>
```

Name each child `rv-<repo>-<N>-<short-model>` so concurrent reviewers are distinguishable, where
`<short-model>` is a brief model tag (e.g. `opus`, `gpt`, `kimi`). Without a model, use `rv-<repo>-<N>`.
Herdr agent names are capped at 32 characters and allow only `[a-z0-9_-]` (no dots), so never include
the owner, full provider path, or version numbers; truncate `<repo>` if the name would still exceed 32.
Do not create a new workspace, use `mux agent start`
directly, or monitor children.

Use this self-contained review prompt with every placeholder replaced:

> Review PR `<owner/repo>#<N>`, "<title>", head `<headRefOid>`. Run `gh pr diff <N> --repo
> <owner/repo>` to inspect it, and `python3 /Users/mehulkar/dev/vercel/vercel-core/.agents/skills/em/scripts/pr_state.py <owner/repo>#<N> --checks --reviews --comments` for
> its state, checks, and review comments (EM's cache; never `gh pr view` or `gh pr checks`, which spend
> Mehul's GitHub quota). Do a read-only review covering correctness, error handling, security,
> tests, performance, naming/style, and API or behavior changes. Do not edit
> files. The review is private: never post GitHub comments, submit a review, approve, request
> changes, merge, or push; report only through `/backtoparent`. If you need the PR's code locally, do not create branches or worktrees:
> `git -C <repo checkout> fetch origin +pull/<N>/head:refs/review/pr-<N>-<model-slug>` (or pin the
> head SHA `<headRefOid>` above) and read it through that ref, never `FETCH_HEAD`,
> which concurrent reviewers overwrite (`git diff origin/main...<ref>`, `git show <ref>:<path>`). If you do create
> a branch or worktree anyway, delete it before reporting. Before reviewing, read the repo's AGENTS.md
> (`git -C <repo checkout> fetch origin main`, then `git -C <repo checkout> show origin/main:AGENTS.md`) and any nested
> AGENTS.md or CLAUDE.md above the changed paths; review against those rules too, and every lens applies on top of
> them. Check the title and commit subjects with `python3 ~/dev/vercel/vercel-core/mehul-agent/skills/prtask/scripts/check-title.py
> <repo> '<title>' --commits --ref refs/review/pr-<N>-<model-slug> -C <repo checkout>` after fetching that ref; a
> failing title is a `major` finding. Produce a one-line summary, file-by-file findings tagged `blocker`,
> `major`, or `nit`, and a merge recommendation of approve, request changes, or
> comment.
>
> <REVIEW GUIDANCE: the verbatim stdout of `pick-lenses.py --repo <owner/repo> --pr <N>
> [--lens <person>]... [--max 0 if --no-lens] --format prompt` from section 2: themes.md inline,
> one "For deeper context on how <person> reviews <area>, read lenses/<person>.md" pointer per
> picked lens, and the `Lenses applied:` instruction. Never paraphrase or hand-write it.>
>
> (Only with `--instructions`) Additional review instructions (required):
>
> <full contents of the instructions file, verbatim>
>
> Include a dedicated "Additional review instructions" section in your report that answers each of
> these instructions.
>
> When the review is finished, first run:
>
> ```sh
> python3 /Users/mehulkar/.agents/skills/review/scripts/session-cost.py
> ```
>
> Invoke `/backtoparent` with the full review and the helper's complete `Review cost:` line. Put the
> cost line after the merge recommendation. Explicitly say the task is complete and ready for cleanup,
> and instruct the parent to shut down this review agent and close its Herdr pane. `/backtoparent` will
> prefix your current pane, tab, workspace, and agent IDs so the parent can identify the correct child
> safely. Never estimate tokens or dollars from the footer; the helper's session JSONL totals are
> authoritative.
>
> Parent Herdr identity for `/backtoparent`:
> - pane ID: `<PARENT_PANE_ID>`
> - workspace ID: `<PARENT_WORKSPACE_ID>`
> - tab ID: `<PARENT_TAB_ID>`
> - agent ID: `<PARENT_AGENT_ID>`

Return immediately after launching all selected review children. Their callbacks are the completion
mechanism. For `--models`, collect every callback before producing one aggregate recommendation and cost.

## 4. Handle /backtoparent and clean up

When the callback arrives:

1. Read the child pane, tab, workspace, and agent IDs from the identity block at the beginning of the
   message. Resolve the child's session path and recompute its final cost after the callback:

   ```sh
   CHILD_SESSION_FILE="$(mux agent get "<child-pane-id>" | jq -r '.result.agent.agent_session.value')"
   python3 /Users/mehulkar/.agents/skills/review/scripts/session-cost.py "$CHILD_SESSION_FILE"
   ```

2. Record the review in the cost ledger (idempotent per child session):

   ```sh
   python3 /Users/mehulkar/.agents/skills/review/scripts/record-review-cost.py \
     --pr "<full PR URL>" --session "$CHILD_SESSION_FILE" --model "<REVIEW_MODEL>"
   ```

   It appends PR URL, PR author, title, model, tokens, and dollars to
   `~/.config/herdr/review-costs.jsonl`. Summaries: `record-review-cost.py --summary --by pr|author|model|day`.
   Never write review costs, findings, or model names into the PR body.
3. Relay the review findings and the `Lenses applied:` line to the user with the recomputed `Review cost:` line. This post-callback
   value supersedes the cost line embedded by the child.
   - For one review, show that review's token total, token-category breakdown, and dollar cost.
   - When summarizing multiple reviewer callbacks, show each review's cost and a final aggregate row
     summing all four token categories, total tokens, and dollars. Do not omit cached tokens.
   - If session resolution fails, use the callback's cost line. If both are unavailable, report
     `cost unavailable` rather than estimating it.
4. Verify the pane still belongs to the supplied workspace and tab:

   ```sh
   mux pane get "<child-pane-id>"
   ```

5. Shut down the review agent and pane. The helper records the child's session in the session-cost
   ledger, then closes the pane; never use bare `mux pane close`:

   ```sh
   python3 /Users/mehulkar/dev/vercel/vercel-core/.agents/skills/em/scripts/session_cost.py close \
     --pane "<child-pane-id>" --kind review --pr "<full PR URL>"
   ```

Closing the pane terminates the interactive review agent. A review tab closes on its own when its last
pane closes. Do not close the parent pane.

6. Delete what the review left behind in the PR's repository checkout
   (`~/dev/vercel/vercel-core/<repo>`): local branches and `refs/review/pr-<N>-*` refs named for this PR (`pr-<N>`, `pr-<N>-review`,
   `pr-<N>-*`) and any worktree a reviewer created for it. These are only copies of the PR head, so
   nothing is lost. Skip a branch that is checked out in a worktree you did not just create, and never
   touch the PR's real head branch.

   ```sh
   REPO=~/dev/vercel/vercel-core/<repo>
   for wt in $(git -C "$REPO" worktree list --porcelain | awk '/^worktree /{print $2}' | grep -E "pr-<N>(-|$)"); do
     bash ~/dev/vercel/vercel-core/.agents/skills/wt-delete/delete-worktree.sh "$wt"
   done
   git -C "$REPO" for-each-ref --format='%(refname:short)' "refs/heads/pr-<N>" "refs/heads/pr-<N>-*" |
     xargs -r -n1 git -C "$REPO" branch -D
   git -C "$REPO" for-each-ref --format='%(refname)' "refs/review/pr-<N>-*" |
     xargs -r -n1 git -C "$REPO" update-ref -d
   ```

   For a `--panel` or `--models` run, do this once, after the last callback.

If IDs changed because another pane or tab closed, list panes only in the
supplied child workspace and match the stable agent/session identity. Never
guess from a positional pane ID.

## Rules

- Before creating a tab, call `mux pane get "$HERDR_PANE_ID"` and refresh stale `HERDR_WORKSPACE_ID` and `HERDR_TAB_ID` values from the result.
- Allocate review panes only with `scripts/review-slots.py`: at most 4 panes per `reviews` tab, overflow
  into `reviews (2)`, `reviews (3)`, and so on.
- Never create or switch to a separate review workspace.
- Always launch reviews through `/newtask` with `--workspace`, `--tab`, and the allocated `--pane`.
- When invoked with `--panel`, `--model`, or `--models`, pass every exact provider/model to `/newtask` and include
  the model in each child name and callback summary.
- Treat one `--panel` or `--models` invocation as the sole `/review` orchestration for that PR; do not
  rerun it.
- Always require the child to report through `/backtoparent`.
- With `--instructions`, read the file at invocation time and append its full contents under
  "Additional review instructions (required)" in every child's prompt (including `--panel`/`--models`);
  each child's report must include a dedicated section answering them. Fail if the file is unreadable.
- Reviews stay private: never post, comment, approve, request changes, merge, or push for the PR.
- Every child prompt embeds the `pick-lenses.py --format prompt` output: themes inline plus pointers
  to the selected `lenses/<person>.md` files. Run it once per orchestration and reuse it for every
  child; never pick lenses by guesswork.
- Keep lens content in mehul-agent `skills/review/lenses/` (internal); this skill only links to it.
- Every child prompt tells the reviewer to read the repo's AGENTS.md (and nested ones on the changed
  paths) from origin/main and run `check-title.py`; lenses apply on top of the repo's rules (MKAR-1209).
- Every completed review callback must include the output of `scripts/session-cost.py`.
- Every completed review child must be recorded with `scripts/record-review-cost.py` before its pane closes,
  and closed with `session_cost.py close` (the session-cost ledger, MKAR-959).
- Every user-facing review summary must show token and dollar cost; multi-review summaries must also
  show aggregate cost.
- A completed review must ask the parent to shut down its agent and pane.
- Do not poll, wait for, or read the child pane after launching it.
- Target cleanup by the identity supplied by `/backtoparent`, not by an
  ambiguous `rv-*` name.
