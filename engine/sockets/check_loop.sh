#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
dir=$(mktemp -d)
trap 'rm -f -- "$dir/loop" "$dir/log" && rmdir -- "$dir"' EXIT
cc -std=c99 -O2 -Wall -Wextra -Werror test_poll.c -o "$dir/loop"
reject() {
    local rc=0
    "$dir/loop" "$1" 2>"$dir/log" || rc=$?
    [[ $rc == 3 && $(cat "$dir/log") == "$2" ]]
}
"$dir/loop" ok
reject send "send lookup"
reject close "socket events"
reject disconnect "read lookup"
reject cancel "wrong result"
reject wrong "wrong result"
reject twice "wrong result"
reject missing "missing result"
reject busy "missing result"
"$dir/loop" ok
echo "Checked reversed replies, interrupted waits, partial reads, eight errors and a restart"
