---
"denny-skills": patch
---

`git-guardrails-claude-code`: replace substring regexes in `scripts/block-dangerous-git.sh` with shell-aware token parsing so quoted strings (`echo "git push"`, `grep 'git reset --hard' file`) and dotfiles (`git checkout .gitignore`) pass while missed destructive forms (`git -C dir push`, `git checkout -- .`, `git restore .`, `git clean -fdx`, `git push --force-with-lease`, `git branch -D` / `--delete --force`, subshells, and `sh -c`) are blocked. Add `scripts/test-block-dangerous-git.sh`.
