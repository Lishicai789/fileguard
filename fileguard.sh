#!/usr/bin/env bash
# fileguard launcher for Linux / macOS.
# ASCII only, LF endings only: CRLF makes the shebang fail
# ("bad interpreter: /bin/bash^M") and the script never starts.
set -u
cd "$(dirname "$0")" || exit 1
export PYTHONIOENCODING=utf-8

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "Python 3 was not found on this computer."
  echo "Download: https://www.python.org/downloads/"
  echo "Installation steps are not covered here - paste the URL into any AI assistant."
  echo
  echo "Press Enter to close."
  read -r _ || true
  exit 3
fi

"$PY" -m fileguard "$@"
rc=$?

if [ "$#" -eq 0 ]; then
  echo
  echo "Press Enter to close."
  read -r _ || true
fi
exit $rc
