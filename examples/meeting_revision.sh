#!/bin/sh
# Local training fixture for DR-6.3. Requires Git and a POSIX shell.
set -eu

case "${1:-}" in
    branch|revision) ;;
    *) echo 'Usage: sh examples/meeting_revision.sh branch|revision' >&2; exit 2 ;;
esac

repo=$(mktemp -d)
trap 'rm -rf "$repo"' EXIT
cd "$repo"
git init -q -b main
git config user.email training@example.invalid
git config user.name 'Darkroom training'
git config commit.gpgSign false
printf '%s\n' 'Встреча. Бюджет — 300 рублей.' > meeting.txt
git add meeting.txt
git commit -qm R1
original_revision=$(git rev-parse HEAD)

# The old decision records its source before the correction arrives.
case "$1" in
    branch) source_ref=main ;;
    revision) source_ref=$original_revision ;;
esac
printf '%s:meeting.txt\n' "$source_ref" > decision-source
printf '%s\n' 'Встреча. Бюджет — 350 рублей.' > meeting.txt
git add meeting.txt
git commit -qm R2
printf 'R1 %s\nR2 %s\n' "$original_revision" "$(git rev-parse HEAD)"

current_quote=$(git show main:meeting.txt)
decision_quote=$(git show "$(cat decision-source)")
printf 'Текущая версия: %s\nЦитата из прежнего решения: %s\n' "$current_quote" "$decision_quote"
test "$current_quote" = 'Встреча. Бюджет — 350 рублей.'
test "$decision_quote" = 'Встреча. Бюджет — 300 рублей.'
