#!/usr/bin/env bash
# Integrated Developer Loop script for Personal API Hub ecosystem
# Syncs Android assets, checks database status, runs verification suite, and starts local server.

set -euo pipefail

echo "========================================================"
echo "🚀 Starting Pixel Workstation Integrated Development Loop"
echo "========================================================"

# 1. Normalize PATH
export PATH="/usr/local/bin:/usr/bin:/bin:/root/.local/bin:/root/bin:${PATH:-}"

# 2. Sync Android Python sources
echo "📱 Syncing python sources to Android Chaquopy bundle..."
cp personal_api_hub/server.py android-app/app/src/main/python/personal_api_hub/server.py
cp personal_api_hub/enrichment.py android-app/app/src/main/python/personal_api_hub/enrichment.py

# 3. Run validation gate
echo "🧪 Running full CI verification gate (tests + smoke checks)..."
python3 -m py_compile personal_api_hub/*.py tests/*.py
python3 -m unittest discover -s tests

# 4. Check database connection & summary
echo "📊 Checking central SQLite database status..."
if [ -f "/root/vibe_coding.db" ]; then
    python3 -c "import sqlite3; con=sqlite3.connect('/root/vibe_coding.db'); print('   Open tasks in DB:', con.execute(\"SELECT COUNT(*) FROM tasks WHERE status != 'Completed'\").fetchone()[0])"
fi

echo "========================================================"
echo "✅ All checks passed! Workstation ready."
echo "========================================================"
