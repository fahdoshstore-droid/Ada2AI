#!/usr/bin/env bash
set -euo pipefail

# ====================================================================
# Ada2Physique -- Fix Cloud Run backend env vars
# Run from your Mac terminal:  bash fix-cloudrun-backend.sh
# ====================================================================

# -- Fix: Force gcloud to use a supported Python (3.10+) --
# The system Python 3.9 causes CommandLoadFailure crashes.
if [[ -z "${CLOUDSDK_PYTHON:-}" ]]; then
  for candidate in /opt/homebrew/bin/python3.11 /opt/homebrew/bin/python3.10 \
                   /usr/local/bin/python3.11 /usr/local/bin/python3.10 \
                   "$HOME/.local/bin/python3.11" "$HOME/.local/bin/python3.10"; do
    if [[ -x "$candidate" ]]; then
      export CLOUDSDK_PYTHON="$candidate"
      break
    fi
  done
fi
if [[ -z "${CLOUDSDK_PYTHON:-}" ]]; then
  echo "ERROR: No Python 3.10+ found. Install with: brew install python@3.10"
  exit 1
fi
echo "Using CLOUDSDK_PYTHON=$CLOUDSDK_PYTHON"
PY_VER=$("$CLOUDSDK_PYTHON" --version 2>&1)
echo "  $PY_VER"
echo ""

PROJECT="golden-toolbox-419402"
SERVICE="ada2physique-backend"
REGION="us-central1"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
HEALTH_URL="https://ada2physique-backend-668575231350.us-central1.run.app/physique/v1/health"

echo "========================================================"
echo "  Ada2Physique -- Cloud Run Backend Env Fix"
echo "  Project: $PROJECT"
echo "  Service: $SERVICE"
echo "  Region:  $REGION"
echo "========================================================"
echo ""

# -- 0. Verify gcloud is working --
echo "-- Step 0: Verify gcloud auth --"
if ! gcloud auth list --format='value(account)' 2>/dev/null | grep -q '@'; then
  echo "ERROR: gcloud is not authenticated."
  echo "  Run: gcloud auth login"
  exit 1
fi
ACTIVE_ACCT=$(gcloud config get-value account 2>/dev/null || echo "")
echo "[OK] gcloud authenticated as: $ACTIVE_ACCT"

# Ensure correct project
CURRENT_PROJ=$(gcloud config get-value project 2>/dev/null || echo "")
if [[ "$CURRENT_PROJ" != "$PROJECT" ]]; then
  echo "Setting project to $PROJECT ..."
  gcloud config set project "$PROJECT"
fi
echo ""

# -- 1. Show current Cloud Run env var NAMES (before) --
echo "-- Step 1: Current Cloud Run env vars (names only) --"
CURRENT_VARS=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).format(name)' 2>/dev/null || echo "")
if [[ -n "$CURRENT_VARS" ]]; then
  echo "$CURRENT_VARS" | tr ',' '\n' | sed 's/^/  - /'
else
  echo "  (could not read -- will proceed anyway)"
fi
echo ""

# -- 2. Read SUPABASE_URL and SUPABASE_ANON_KEY from local env files --
echo "-- Step 2: Read known values from local env files --"
SUPABASE_URL=""
SUPABASE_ANON_KEY=""

# Helper: extract value after KEY= (strip quotes, whitespace)
get_env_value() {
  local file="$1"
  local key="$2"
  if [[ -f "$file" ]]; then
    grep "^${key}=" "$file" 2>/dev/null | head -1 | sed "s/^${key}=//" | sed 's/^"//;s/"$//' | sed "s/^'//;s/'$//" | tr -d '\r\n'
  fi
}

# Try all possible env files: physique/.env.local, .env, backend/.env
ENV_FILES=(
  "$SCRIPT_DIR/physique/.env.local"
  "$SCRIPT_DIR/.env"
  "$SCRIPT_DIR/backend/.env"
)

for f in "${ENV_FILES[@]}"; do
  if [[ -f "$f" ]]; then
    echo "  Checking: $f"
    if [[ -z "$SUPABASE_URL" ]]; then
      SUPABASE_URL=$(get_env_value "$f" "VITE_SUPABASE_URL" || true)
    fi
    if [[ -z "$SUPABASE_URL" ]]; then
      SUPABASE_URL=$(get_env_value "$f" "SUPABASE_URL" || true)
    fi
    if [[ -z "$SUPABASE_ANON_KEY" ]]; then
      SUPABASE_ANON_KEY=$(get_env_value "$f" "VITE_SUPABASE_ANON_KEY" || true)
    fi
    if [[ -z "$SUPABASE_ANON_KEY" ]]; then
      SUPABASE_ANON_KEY=$(get_env_value "$f" "SUPABASE_ANON_KEY" || true)
    fi
  fi
done

if [[ -z "$SUPABASE_URL" ]]; then
  SUPABASE_URL="https://ujjmhqpyehymaavkawiv.supabase.co"
  echo "  (SUPABASE_URL not in env files -- using default: $SUPABASE_URL)"
else
  echo "  [OK] SUPABASE_URL: $SUPABASE_URL"
fi

if [[ -z "$SUPABASE_ANON_KEY" ]]; then
  echo "  [X] SUPABASE_ANON_KEY not found in local env files"
  read -rsp "  Paste SUPABASE_ANON_KEY: " SUPABASE_ANON_KEY; echo
else
  echo "  [OK] SUPABASE_ANON_KEY: found (length ${#SUPABASE_ANON_KEY})"
fi
echo ""

# -- 3. Check Secret Manager for existing secrets --
echo "-- Step 3: Check Secret Manager for existing secrets --"
SERVICE_KEY=""
JWT_SECRET=""
ANTHROPIC_KEY=""
OPENAI_KEY=""

for secret_name in SUPABASE_SERVICE_ROLE_KEY SUPABASE_JWT_SECRET ANTHROPIC_API_KEY OPENAI_API_KEY; do
  val=$(gcloud secrets versions access latest --secret="$secret_name" --project="$PROJECT" 2>/dev/null || true)
  if [[ -n "$val" ]]; then
    echo "  [OK] Found $secret_name in Secret Manager"
    case "$secret_name" in
      SUPABASE_SERVICE_ROLE_KEY) SERVICE_KEY="$val" ;;
      SUPABASE_JWT_SECRET)       JWT_SECRET="$val" ;;
      ANTHROPIC_API_KEY)         ANTHROPIC_KEY="$val" ;;
      OPENAI_API_KEY)            OPENAI_KEY="$val" ;;
    esac
  else
    echo "  [X] $secret_name not in Secret Manager"
  fi
done
echo ""

# -- 4. Prompt for any secrets not found --
echo "-- Step 4: Collect missing secrets --"
echo "  Get Supabase secrets from:"
echo "    https://supabase.com/dashboard/project/ujjmhqpyehymaavkawiv/settings/api"
echo "  Get Anthropic key from:"
echo "    https://console.anthropic.com/settings/keys"
echo ""

if [[ -z "$SERVICE_KEY" ]]; then
  read -rsp "  Paste SUPABASE_SERVICE_ROLE_KEY (service_role): " SERVICE_KEY; echo
fi
if [[ -z "$JWT_SECRET" ]]; then
  read -rsp "  Paste SUPABASE_JWT_SECRET (JWT Secret): " JWT_SECRET; echo
fi
if [[ -z "$ANTHROPIC_KEY" && -z "$OPENAI_KEY" ]]; then
  echo "  An AI provider key is REQUIRED for Program Generation."
  read -rsp "  Paste ANTHROPIC_API_KEY (or Enter to use OpenAI instead): " ANTHROPIC_KEY; echo
  if [[ -z "$ANTHROPIC_KEY" ]]; then
    read -rsp "  Paste OPENAI_API_KEY: " OPENAI_KEY; echo
  fi
fi

# Validate ALL required secrets are present
if [[ -z "$SERVICE_KEY" ]]; then
  echo "ERROR: SUPABASE_SERVICE_ROLE_KEY is required. Cannot proceed."
  exit 1
fi
if [[ -z "$JWT_SECRET" ]]; then
  echo "ERROR: SUPABASE_JWT_SECRET is required. Cannot proceed."
  exit 1
fi
if [[ -z "$ANTHROPIC_KEY" && -z "$OPENAI_KEY" ]]; then
  echo "ERROR: An AI provider key (ANTHROPIC_API_KEY or OPENAI_API_KEY) is required."
  echo "  Without it, /programs/generate will return 503."
  echo "  Cannot proceed without an AI key."
  exit 1
fi

AI_PROVIDER=""
if [[ -n "$ANTHROPIC_KEY" ]]; then
  AI_PROVIDER="anthropic"
elif [[ -n "$OPENAI_KEY" ]]; then
  AI_PROVIDER="openai"
fi
echo "  [OK] AI provider: $AI_PROVIDER"
echo ""

# -- 5. Build the env var string (--update-env-vars preserves existing) --
echo "-- Step 5: Update Cloud Run env vars (preserving existing) --"
VARS="SUPABASE_URL=${SUPABASE_URL},SUPABASE_ANON_KEY=${SUPABASE_ANON_KEY},SUPABASE_SERVICE_ROLE_KEY=${SERVICE_KEY},SUPABASE_JWT_SECRET=${JWT_SECRET},ANTHROPIC_MODEL=claude-sonnet-4-5"

if [[ -n "$ANTHROPIC_KEY" ]]; then
  VARS="${VARS},ANTHROPIC_API_KEY=${ANTHROPIC_KEY}"
elif [[ -n "$OPENAI_KEY" ]]; then
  VARS="${VARS},OPENAI_API_KEY=${OPENAI_KEY}"
fi

echo "  Variables to update:"
echo "  - SUPABASE_URL"
echo "  - SUPABASE_ANON_KEY"
echo "  - SUPABASE_SERVICE_ROLE_KEY"
echo "  - SUPABASE_JWT_SECRET"
  echo "  - ANTHROPIC_MODEL"
if [[ -n "$ANTHROPIC_KEY" ]]; then
  echo "  - ANTHROPIC_API_KEY"
elif [[ -n "$OPENAI_KEY" ]]; then
  echo "  - OPENAI_API_KEY"
fi
echo ""

gcloud run services update "$SERVICE" \
  --region "$REGION" \
  --project "$PROJECT" \
  --update-env-vars="$VARS"
echo ""

# -- 6. Wait for new revision and verify health --
echo "-- Step 6: Waiting for new revision to become ready --"
echo "  (Waiting 20s for revision rollout...)"
sleep 20
echo "  Health check: $HEALTH_URL"
echo ""

HEALTH_RESPONSE=$(curl -sS --max-time 20 "$HEALTH_URL" 2>&1 || echo "CURL_FAILED")
if [[ "$HEALTH_RESPONSE" == "CURL_FAILED" || -z "$HEALTH_RESPONSE" ]]; then
  echo "  Health check failed -- checking service status..."
  gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT" \
    --format='value(status.conditions)' 2>/dev/null || true
  echo ""
  echo "  Recent logs:"
  gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=$SERVICE" \
    --project "$PROJECT" --limit=5 --format='value(textPayload)' 2>/dev/null || true
else
  echo "  Health response:"
  echo "$HEALTH_RESPONSE" | python3 -m json.tool 2>/dev/null || echo "$HEALTH_RESPONSE"
fi
echo ""

echo "========================================================"
echo "  Done."
echo "  If health shows status=ok and ai.primary=$AI_PROVIDER,"
echo "  Generate Program should now work."
echo "========================================================"
