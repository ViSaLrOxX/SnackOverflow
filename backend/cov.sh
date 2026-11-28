#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
rm -f .coverage .coverage.*
for t in smoke auth merge consent signin features input_rules repro_oxygen_release negation negated_claim \
         calibration_socratic concurrency_insight learning insights sharing orgs hardening language; do
  "$PY" -m coverage run "${t}_test.py"
done
"$PY" -m coverage run -m pytest -q
"$PY" -m coverage combine -q
"$PY" -m coverage report
