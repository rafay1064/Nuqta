#!/bin/sh
# Run Nuqta on macOS or Linux:  ./start.sh
# The first start installs what it needs and takes a few minutes.
set -e
cd "$(dirname "$0")"
python=$(command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3 || true)
if [ -z "$python" ] || ! "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "Nuqta needs Python 3.11 or newer: https://www.python.org/downloads/"
  exit 1
fi
if [ ! -f .venv/ready ]; then
  echo "Setting up Nuqta for the first time..."
  "$python" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -e .
  echo done > .venv/ready
fi
exec .venv/bin/python -m nuqta "$@"
