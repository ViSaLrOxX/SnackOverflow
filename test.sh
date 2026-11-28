#!/usr/bin/env bash
set -e
PY=python3
command -v python3 >/dev/null 2>&1 || PY=python
root="$(cd "$(dirname "$0")" && pwd)"
cd "$root/backend"
"$PY" smoke_test.py
"$PY" auth_test.py
"$PY" merge_test.py
"$PY" consent_test.py
"$PY" signin_test.py
"$PY" features_test.py
"$PY" input_rules_test.py
"$PY" repro_oxygen_release_test.py
"$PY" negation_test.py
"$PY" negated_claim_test.py
"$PY" calibration_socratic_test.py
"$PY" concurrency_insight_test.py
"$PY" learning_test.py
"$PY" insights_test.py
"$PY" sharing_test.py
"$PY" orgs_test.py
"$PY" hardening_test.py
"$PY" language_test.py
cd "$root/web"
npm run build
cd "$root/mastra"
npm run typecheck
npm test
cd "$root/standalone"
python3 -m unittest discover -s tests -t .
python3 -m unittest discover -s tests_extra -t .
echo "ALL PASS"
