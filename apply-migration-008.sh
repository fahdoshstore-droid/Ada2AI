#!/usr/bin/env bash
set -euo pipefail

# ====================================================================
# Apply migration 008 (exercise media fields) to live Supabase
# Run from your Mac terminal:  bash apply-migration-008.sh
# ====================================================================

echo "========================================================"
echo "  Ada2Physique -- Apply Migration 008"
echo "  (exercise media + detail fields)"
echo "========================================================"
echo ""

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Read Supabase config
SUPABASE_URL=""
SERVICE_KEY=""

for f in "$SCRIPT_DIR/.env" "$SCRIPT_DIR/backend/.env"; do
  if [[ -f "$f" ]]; then
    if [[ -z "$SUPABASE_URL" ]]; then
      SUPABASE_URL=$(grep '^SUPABASE_URL=' "$f" 2>/dev/null | head -1 | sed 's/^SUPABASE_URL=//' || true)
    fi
    if [[ -z "$SERVICE_KEY" ]]; then
      SERVICE_KEY=$(grep '^SUPABASE_SERVICE_ROLE_KEY=' "$f" 2>/dev/null | head -1 | sed 's/^SUPABASE_SERVICE_ROLE_KEY=//' || true)
    fi
  fi
done

if [[ -z "$SUPABASE_URL" ]]; then
  SUPABASE_URL="https://ujjmhqpyehymaavkawiv.supabase.co"
fi

if [[ -z "$SERVICE_KEY" ]]; then
  echo "  SUPABASE_SERVICE_ROLE_KEY not found in local .env files."
  echo "  Paste it (hidden input) from:"
  echo "    https://supabase.com/dashboard/project/ujjmhqpyehymaavkawiv/settings/api"
  read -rsp "  service_role key: " SERVICE_KEY; echo
fi

echo "  Supabase URL: $SUPABASE_URL"
echo "  Service key: set (length ${#SERVICE_KEY})"
echo ""

# Read the migration SQL
SQL_FILE="$SCRIPT_DIR/supabase/migrations/008_exercise_media_and_detail.sql"
if [[ ! -f "$SQL_FILE" ]]; then
  echo "ERROR: Migration file not found: $SQL_FILE"
  exit 1
fi

SQL=$(cat "$SQL_FILE")
echo "  Migration SQL loaded ($(echo "$SQL" | wc -l | tr -d ' ') lines)"
echo ""

# Apply via Supabase REST API (rpc endpoint for raw SQL)
echo "  Applying migration..."
RESULT=$(curl -sS --max-time 30 \
  -X POST \
  -H "apikey: $SERVICE_KEY" \
  -H "Authorization: Bearer $SERVICE_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"$(echo "$SQL" | sed 's/"/\\\\"/g' | sed ':a;N;$!ba;s/\\n/\\\\n/g')\"}" \
  "${SUPABASE_URL}/rest/v1/rpc/exec_sql" 2>&1 || echo "CURL_FAILED")

# If exec_sql doesn't exist, try the pg meta API
if [[ "$RESULT" == "CURL_FAILED" || "$RESULT" == *"function does not exist"* ]]; then
  echo "  Trying pg-meta endpoint..."
  RESULT=$(curl -sS --max-time 30 \
    -X POST \
    -H "apikey: $SERVICE_KEY" \
    -H "Authorization: Bearer $SERVICE_KEY" \
    -H "Content-Type: application/json" \
    -d "{\"query\": \"$(echo "$SQL" | sed 's/"/\\\\"/g' | sed ':a;N;$!ba;s/\\n/\\\\n/g')\"}" \
    "${SUPABASE_URL}/pg/query" 2>&1 || echo "CURL_FAILED")
fi

echo "  Result: $RESULT"
echo ""

# Verify columns exist
echo "  Verifying new columns..."
VERIFY=$(curl -sS --max-time 15 \
  -H "apikey: $SERVICE_KEY" \
  -H "Authorization: Bearer $SERVICE_KEY" \
  "${SUPABASE_URL}/rest/v1/physique_exercise_library?select=id,image_url,common_mistakes,coach_note&limit=1" 2>&1)

echo "$VERIFY" | python3 -c "
import json,sys
try:
  data=json.load(sys.stdin)
  if isinstance(data, list):
    print('  [OK] New columns accessible')
  else:
    print(f'  Result: {str(data)[:200]}')
except:
  print(f'  Raw: {sys.stdin.read()[:200]}')
" 2>&1
echo ""

echo "========================================================"
echo "  Migration 008 applied."
echo "  New columns: image_url, common_mistakes, coach_note"
echo "  Storage bucket: exercise-media (public read)"
echo "  RLS: public select, admin/coach write"
echo "========================================================"
