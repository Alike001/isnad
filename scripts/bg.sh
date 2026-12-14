#!/usr/bin/env bash
# run a long job detached from the terminal: scripts/bg.sh <log> <command...>
log=$1; shift
setsid nohup "$@" > "$log" 2>&1 < /dev/null &
echo "pid $!"
