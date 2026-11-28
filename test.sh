#!/usr/bin/env bash
set -e
if [ -z "${PYTHON:-}" ]; then
  PYTHON=python3
  command -v python3 >/dev/null 2>&1 || PYTHON=python
fi
export PYTHON
root="$(cd "$(dirname "$0")" && pwd)"

cd "$root/backend"
bash ./cov.sh

cd "$root/web"
npm run build
npm run coverage

cd "$root/mastra"
npm run typecheck
npm run coverage

cd "$root/standalone"
bash ./cov.sh

cd "$root/standalone/mastra"
npm run build
npm run coverage

cd "$root/standalone/ui_tests"
npm run coverage

if command -v google-chrome >/dev/null 2>&1; then
  cd "$root/standalone/mastra"
  node --experimental-strip-types test/browser.ts
  cd "$root/standalone"
  "$PYTHON" tests/run_browser.py
else
  echo "Skipped the two browser click-throughs: google-chrome is not on the PATH."
fi
echo "ALL PASS"
