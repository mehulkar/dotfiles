---
name: backtoparent
description: Send a message or final report from a child Pi task back to its parent Herdr pane using the parent pane and workspace IDs supplied at launch. Always identifies the child pane, tab, workspace, and agent.
---

# backtoparent: communicate with the parent task

Use the parent Herdr identity included in the child's initial prompt:

- parent pane ID
- parent workspace ID
- parent agent ID

The text passed to `/backtoparent` is the message to send. If no text was passed,
send a concise summary of the child's result, current status, or blocker.

A PM-launched research child may end its completed report with the exact cleanup request supplied in
its initial prompt. It must remain idle for follow-up questions and must not close its own pane.

Do not send PR ownership started/ended messages; parents read PR ownership from the EM registry.

## Final reports: delete your worktree first

Research and other read-only tasks never create worktrees or check out branches: they read main
checkouts or `origin/main` directly (`git -C <repo> fetch origin main`, then
`git -C <repo> show origin/main:<path>` / `grep <pattern> origin/main` / `log origin/main`) and write
only under `~/dev/vercel/vercel-core/_projects/` or `_tmp/`, so they have nothing to delete.

Before sending a final report for other non-PR work (dotfiles direct pushes, baselines), delete every
worktree you created once it is no longer needed:

1. Verify the push: check its exit status and that `git -C <worktree> rev-list --count HEAD --not
   --remotes` prints `0` (or, for a local-only commit such as dotfiles `main`, that the commit is on
   the target branch).
2. Confirm `git -C <worktree> status --porcelain` prints nothing.
3. Delete it with `/wt-delete` and list the deleted path in the report.

If the tree is dirty or holds unpushed work, keep it and name the path and the reason in the report.
A child that owns a PR finishes with `/child-is-done` instead, which runs this cleanup through
`/shutdown`.

## Final reports: record your session cost

Before sending a final report (research done, cleanup requested), record this session in the session-cost
ledger. It is idempotent; the parent's `session_cost.py close --pane` records the final total when it
closes this pane:

```sh
python3 /Users/mehulkar/dev/vercel/vercel-core/.agents/skills/em/scripts/session_cost.py record
```

## Recipe

Capture the child's current identity. Herdr renumbers a pane that moves to another tab or workspace,
and Pi's `HERDR_*` env vars keep the old ids, so read the live ones (they fall back to the env):

```sh
LIVE=/Users/mehulkar/dev/vercel/vercel-core/.agents/skills/safe-herdr-message/scripts/live_pane.py
eval "$(python3 "$LIVE" --shell)"
CHILD_PANE_ID="${HERDR_PANE_ID:?backtoparent must run inside Herdr or Rex}"
CHILD_TAB_ID="${HERDR_TAB_ID:?child tab ID is unavailable}"
CHILD_WORKSPACE_ID="${HERDR_WORKSPACE_ID:?child workspace ID is unavailable}"
CHILD_AGENT_ID="${PI_SESSION_ID:?child Pi agent ID is unavailable}"
```

`send.py` also replaces a leading identity block with the live one.

Build every message with this identity block at the very beginning, before the
report text:

```text
Source Herdr identity:
- pane id: <CHILD_PANE_ID>
- tab id: <CHILD_TAB_ID>
- workspace id: <CHILD_WORKSPACE_ID>
- agent id: <CHILD_AGENT_ID>

<message or final report>
```

Send with the shared `safe-herdr-message` helper. It verifies the parent
workspace and posts to the parent's board inbox without waiting; the parent
reads it when its run settles, or EM's board relay wakes it if idle.

Send the completed message:

```sh
PARENT_PANE_ID='<parent pane id from the initial prompt>'
PARENT_WORKSPACE_ID='<parent workspace id from the initial prompt>'
MESSAGE='<identity-prefixed message or final report>'

python3 /Users/mehulkar/dev/vercel/vercel-core/.agents/skills/safe-herdr-message/scripts/send.py \
  --pane "$PARENT_PANE_ID" \
  --workspace "$PARENT_WORKSPACE_ID" \
  --message "$MESSAGE"

# Exit 0 posted, 4 queued in the local outbox (board down; do not resend),
# 2 the parent pane is gone or changed workspace. Do not bypass the helper.
```

If send.py exits 2, the parent's pane may have moved. Look it up by the parent agent id from the
initial prompt: `python3 "$LIVE" --session-id <parent agent id> --json` prints its live pane and
workspace (exit 1 when no pane runs it); send there. Otherwise do not guess another target. Report
locally that the parent could not be reached.

## Rules

- Put the child's current pane, tab, workspace, and agent IDs at the beginning of every message.
- Use the exact parent pane and workspace IDs from the initial prompt.
- Use the shared safe-herdr-message helper; it verifies the parent workspace and posts without waiting.
- Send one concise, self-contained message.
- Do not use `mux agent prompt` or raw terminal input directly.
- Never request or suggest pane cleanup unless the initial PM research prompt explicitly supplied the
  cleanup-request handshake. In that case, include the exact requested line and remain idle for follow-ups.
  Pane lifecycle is always controlled by the parent, which closes Pi panes with `session_cost.py close
  --pane <pane>` (records the session's cost, then closes).
- Do not close the parent pane or child pane.
