#!/usr/bin/env bash
# Runs the three quality checks and prints each command with its exit code.
# Usage: ./run-checks.sh            (from the crate folder)
#        ./run-checks.sh > evidence/some-file.txt 2>&1
cd "$(dirname "$0")"
status=0
for cmd in "cargo fmt --check" "cargo clippy --all-targets -- -D warnings" "cargo test"; do
  echo "\$ $cmd"
  $cmd 2>&1
  code=$?
  echo "[exit code: $code]"
  echo
  [ $code -ne 0 ] && status=1
done
exit $status
