#!/bin/sh
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
"$PY" -m coverage erase
"$PY" -m coverage run -m unittest discover -s tests -t .
"$PY" -m coverage run -m unittest discover -s tests_extra -t .
"$PY" -m coverage combine
"$PY" -m coverage report
