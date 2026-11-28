#!/bin/sh
set -e
cd "$(dirname "$0")"
python3 -m unittest discover -s tests -t .
python3 -m unittest discover -s tests_extra -t .
python3 tests/run_browser.py
if [ -d mastra/node_modules ]; then
  (cd mastra && npm test)
else
  echo "Skipping the TypeScript tests: run npm install inside mastra first."
fi
if [ -d ui_tests/node_modules ]; then
  (cd ui_tests && npm test)
else
  echo "Skipping the page script tests: run npm install inside ui_tests first."
fi
