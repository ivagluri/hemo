#!/bin/sh
# Builds the test window, drives it once, and prints the report. usage: run-auto.sh OUT_DIR [SECTIONS] [CHARS_PER_SECOND]
set -eu
cd "$(dirname "$0")/.."
mkdir -p "$1"
blood build spike.main -o build/spike
./build/spike --auto "$1" --sections "${2:-12}" --cps "${3:-4000}" & pid=$!
( sleep 55; kill "$pid" ) >/dev/null 2>&1 & guard=$!
rc=0; wait "$pid" || rc=$?
kill "$guard" 2>/dev/null || true
wait "$guard" 2>/dev/null || true
[ "$rc" -eq 0 ] && cat "$1/report.txt"
exit "$rc"
