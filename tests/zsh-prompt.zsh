#!/usr/bin/env zsh
# Run with: zsh -df tests/zsh-prompt.zsh <fresh scratch directory>
setopt err_exit no_unset
unset GIT_DIR GIT_WORK_TREE
local_root=${0:A:h:h}
scratch=${1:A}
[[ ! -e $scratch ]]
mkdir -p "$scratch/repo/.git/worktrees/wt" "$scratch/repo/subdir" \
  "$scratch/outside" "$scratch/wt" "$scratch/absolute-wt" \
  "$scratch/bare/objects" "$scratch/bare/refs"
print -r -- 'ref: refs/heads/main' > "$scratch/repo/.git/HEAD"
print -r -- 'ref: refs/heads/feature/worktree' > "$scratch/repo/.git/worktrees/wt/HEAD"
print -r -- 'gitdir: ../repo/.git/worktrees/wt' > "$scratch/wt/.git"
print -r -- "gitdir: $scratch/repo/.git/worktrees/wt" > "$scratch/absolute-wt/.git"
print -r -- 'ref: refs/heads/bare-branch' > "$scratch/bare/HEAD"

builtin cd "$scratch/outside"
source "$local_root/essentials/zsh-prompt"
[[ $PROMPT != *magenta* && -z $RPROMPT && ! -o prompt_subst ]]
builtin cd "$scratch/repo/subdir"
_prompt_update
[[ $PROMPT == *'main%f'* ]]
# An external checkout is reflected by reading HEAD again, without another cd.
print -r -- 'ref: refs/heads/feature/100%done' > "$scratch/repo/.git/HEAD"
_prompt_update
[[ $PROMPT == *'feature/100%%done'* ]]
print -r -- '0123456789abcdef0123456789abcdef01234567' > "$scratch/repo/.git/HEAD"
_prompt_update
[[ $PROMPT == *'01234567 (detached)'* ]]
for dir in wt absolute-wt; do
  builtin cd "$scratch/$dir"
  _prompt_update
  [[ $PROMPT == *'feature/worktree'* ]]
done
builtin cd "$scratch/bare"
_prompt_update
[[ $PROMPT == *bare-branch* ]]
builtin cd "$scratch/outside"
_prompt_update
[[ $PROMPT != *magenta* ]]
# Discover a repository created after the previous prompt.
mkdir "$scratch/outside/.git"
print -r -- 'ref: refs/heads/new-repo' > "$scratch/outside/.git/HEAD"
_prompt_update
[[ $PROMPT == *new-repo* ]]
# Detect GIT_DIR changes even if the working directory stays the same.
export GIT_DIR="$scratch/repo/.git/worktrees/wt"
_prompt_update
[[ $PROMPT == *'feature/worktree'* ]]
unset GIT_DIR
_prompt_update
[[ $PROMPT == *new-repo* ]]
# A nested repository takes precedence over the cached parent repository.
builtin cd "$scratch/repo/subdir"
mkdir .git
print -r -- 'ref: refs/heads/nested' > .git/HEAD
_prompt_update
[[ $PROMPT == *nested* ]]
source "$local_root/essentials/zsh-prompt"
[[ ${#${(M)precmd_functions:#_prompt_update}} == 1 ]]
[[ ${#${(M)chpwd_functions:#_prompt_find_git_dir}} == 1 ]]
print -r -- 'Branch, external checkout, escaping, detached HEAD, worktrees, bare repo, discovery, GIT_DIR, and reload tests passed.'
