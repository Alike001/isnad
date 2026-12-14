#!/usr/bin/env bash
# run a long job outside this terminal session (survives the session ending): scripts/bg.sh <name> <log> <command...>
name=$1; log=$2; shift 2
systemctl --user stop "isnad-$name" >/dev/null 2>&1; systemctl --user reset-failed "isnad-$name" >/dev/null 2>&1
systemd-run --user --quiet --unit="isnad-$name" --working-directory="$PWD" \
  --setenv=GROQ_API_KEY="${GROQ_API_KEY:-}" --setenv=ISNAD_GRAPH="${ISNAD_GRAPH:-}" \
  sh -c 'exec "$@" > "$0" 2>&1' "$log" "$@"
echo "started isnad-$name"
