#!/bin/sh
# Build, then run the tests a change can affect, in parallel. See tests/run.py for the options:
#   sh tests/run.sh            only what changed since origin/main can affect (plus the fast Node tests)
#   sh tests/run.sh --all      everything
#   sh tests/run.sh --list     say which tests that is, and why, without running them
#   sh tests/run.sh --map      run everything with code coverage and rebuild tests/affected-map.json
# Needs Python with playwright (its headless shell, or Google Chrome at /usr/bin/google-chrome) and Node.
cd "$(dirname "$0")/.." || exit 1
# python3 where it exists, else python (Git Bash on Windows has only python or py)
for py in python3 python py; do
  if command -v "$py" >/dev/null 2>&1; then exec "$py" tests/run.py "$@"; fi
done
echo "run.sh: no python3, python or py on PATH" >&2
exit 127
