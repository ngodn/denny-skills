#!/usr/bin/env bash
# Table-driven tests for block-dangerous-git.sh: verifies safe commands pass (exit 0)
# and destructive git commands are blocked (exit 2).
#
# usage: test-block-dangerous-git.sh
set -euo pipefail

case "${1:-}" in
  -h|--help)
    sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac

HERE="$(cd "$(dirname "$0")" && pwd)"
HOOK="$HERE/block-dangerous-git.sh"

PASS=0
FAIL=0

run_case() {
  local want="$1" label="$2" cmd="$3"
  local payload rc=0 stderr_out
  payload=$(python3 -I -c 'import json, sys; print(json.dumps({"tool_input": {"command": sys.argv[1]}}))' "$cmd")
  stderr_out=$(printf '%s' "$payload" | "$HOOK" 2>&1 >/dev/null) || rc=$?
  if [ "$rc" -eq "$want" ]; then
    if [ "$want" -eq 2 ] && [[ "$stderr_out" != BLOCKED:* ]]; then
      echo "FAIL [$label]: blocked with rc=2 but missing BLOCKED message: $stderr_out" >&2
      FAIL=$((FAIL + 1))
      return
    fi
    PASS=$((PASS + 1))
  else
    echo "FAIL [$label]: command='$cmd' expected rc=$want got rc=$rc (stderr=$stderr_out)" >&2
    FAIL=$((FAIL + 1))
  fi
}

# --help exits 0 without reading stdin
if "$HOOK" --help >/dev/null 2>&1 </dev/null; then
  PASS=$((PASS + 1))
else
  echo "FAIL [--help]: expected rc=0" >&2
  FAIL=$((FAIL + 1))
fi

# Empty stdin and malformed JSON exit 0 cleanly
if printf '' | "$HOOK" >/dev/null 2>&1; then
  PASS=$((PASS + 1))
else
  echo "FAIL [empty stdin]: expected rc=0" >&2
  FAIL=$((FAIL + 1))
fi
if printf '{not-json' | "$HOOK" >/dev/null 2>&1; then
  PASS=$((PASS + 1))
else
  echo "FAIL [malformed json]: expected rc=0" >&2
  FAIL=$((FAIL + 1))
fi

# Safe commands that MUST be allowed (rc=0)
SAFE_CASES=(
  "status|git status"
  "checkout dotfile|git checkout .gitignore"
  "checkout dotfile after --|git checkout -- .gitignore"
  "checkout branch|git checkout main"
  "checkout new branch|git checkout -b feat/guardrails"
  "restore single dotfile|git restore .env"
  "restore single file after --|git restore -- src/app.ts"
  "restore staged file|git restore --staged README.md"
  "clean dry run|git clean -nd"
  "clean dry run long|git clean --dry-run"
  "branch safe delete|git branch -d old-branch"
  "branch list|git branch -a"
  "reset soft|git reset --soft HEAD~1"
  "reset mixed|git reset HEAD file.txt"
  "quoted echo git push|echo \"git push\""
  "single-quoted grep reset|grep 'git reset --hard' file"
  "quoted commit message|git commit -m \"block git push and git clean -fdx\""
  "commented git push|git status # git push --force"
  "single-quoted dollar sub|echo '\$(git push)'"
  "single-quoted backticks|echo '\`git push\`'"
  "single-quoted checkout dot|printf 'git checkout .\n'"
  "unclosed quote echo|echo \"git push"
  "checkout previous branch|git checkout -"
  "checkout -- dotfile env|git checkout -- .env"
  "add dot|git add ."
)

# Dangerous commands that MUST be blocked (rc=2)
BLOCKED_CASES=(
  "plain push|git push"
  "push remote branch|git push origin main"
  "push force|git push --force"
  "push force short|git push -f"
  "push force-with-lease|git push --force-with-lease"
  "git -C dir push|git -C dir push"
  "git -C=dir push|git -C/tmp/repo push origin main"
  "git --git-dir push|git --git-dir=.git --work-tree=. push"
  "git -c push|git -c user.name=test push"
  "full path git push|/usr/bin/git push"
  "env prefix push|GIT_SSH_COMMAND=ssh git push"
  "chained push|cd repo && git push origin main"
  "subshell push|(git push)"
  "dollar-paren push|echo \$(git push)"
  "double-quoted dollar-paren push|echo \"\$(git push)\""
  "backtick push|echo \`git push\`"
  "unclosed quote push|git push \"unclosed"
  "bash -c push|bash -c \"git push origin main\""
  "sh -lc reset hard|sh -lc 'git reset --hard'"
  "reset hard|git reset --hard"
  "reset hard head|git reset --hard HEAD~1"
  "git -C reset hard|git -C sub reset --hard"
  "checkout dot|git checkout ."
  "checkout -- dot|git checkout -- ."
  "checkout dot slash|git checkout ./"
  "checkout -- dot slash|git checkout -- ./"
  "git -C checkout -- dot|git -C dir checkout -- ."
  "checkout HEAD -- dot|git checkout HEAD -- ."
  "checkout HEAD dot|git checkout HEAD ."
  "restore dot|git restore ."
  "restore -- dot|git restore -- ."
  "restore -- dot slash|git restore -- ./"
  "git -C restore dot|git -C dir restore ."
  "restore staged dot|git restore --staged ."
  "restore source dot|git restore -s HEAD ."
  "clean -f|git clean -f"
  "clean -fd|git clean -fd"
  "clean -fdx|git clean -fdx"
  "clean -f -d -x|git clean -f -d -x"
  "git -C clean -fdx|git -C dir clean -fdx"
  "clean -dfx|git clean -dfx"
  "clean --force|git clean --force"
  "branch -D|git branch -D feature"
  "git -C branch -D|git -C dir branch -D feature"
  "branch -Dv|git branch -Dv feature"
  "branch --delete --force|git branch --delete --force feature"
  "branch -df|git branch -df feature"
  "sudo git push|sudo git push origin main"
)

for entry in "${SAFE_CASES[@]}"; do
  run_case 0 "${entry%%|*}" "${entry#*|}"
done

for entry in "${BLOCKED_CASES[@]}"; do
  run_case 2 "${entry%%|*}" "${entry#*|}"
done

echo "test-block-dangerous-git.sh: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
