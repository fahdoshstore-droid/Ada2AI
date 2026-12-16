#!/usr/bin/env bash
set -euo pipefail

# ====================================================================
# Ada2Physique -- Set ANTHROPIC_API_KEY on Cloud Run
# Run from your Mac terminal:  bash set-anthropic-key.sh
# Only touches ANTHROPIC_API_KEY. Preserves all other env vars.
# ====================================================================

# -- Force gcloud to use a supported Python (3.10+) --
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

PROJECT="golden-toolbox-419402"
SERVICE="ada2physique-backend"
REGION="us-central1"
HEALTH_URL="https://ada2physique-backend-668575231350.us-central1.run.app/physique/v1/health"

echo "========================================================"
echo "  Ada2Physique -- Set ANTHROPIC_API_KEY on Cloud Run"
echo "  Project: $PROJECT"
echo "  Service: $SERVICE"
echo "  Region:  $REGION"
echo "========================================================"
echo ""

# -- 1. Verify gcloud auth --
echo "-- Step 1: Verify gcloud auth --"
if ! gcloud auth list --format='value(account)' 2>/dev/null | grep -q '@'; then
  echo "ERROR: gcloud is not authenticated. Run: gcloud auth login"
  exit 1
fi
ACTIVE_ACCT=$(gcloud config get-value account 2>/dev/null || echo "")
echo "[OK] Authenticated as: $ACTIVE_ACCT"
gcloud config set project "$PROJECT" 2>/dev/null || true
echo ""

# -- 2. Inspect current Cloud Run env vars (names only) --
echo "-- Step 2: Current Cloud Run env vars (names only) --"
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).format(name)' 2>/dev/null | tr ',' '\n' | sed 's/^/  - /' || echo "  (could not read)"
echo ""

# -- 3. Check if ANTHROPIC_API_KEY is already set --
echo "-- Step 3: Check if ANTHROPIC_API_KEY is already set --"
HAS_KEY=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).filter(e:e.name=="ANTHROPIC_API_KEY").map(e:e.value)' 2>/dev/null || echo "")
if [[ -n "$HAS_KEY" && "$HAS_KEY" != "" ]]; then
  echo "  ANTHROPIC_API_KEY is already set (length ${#HAS_KEY})"
  echo "  Do you want to replace it? (y/N)"
  read -r REPLACE
  if [[ "$REPLACE" != "y" && "$REPLACE" != "Y" ]]; then
    echo "  Keeping existing key. Skipping update."
    ANTHROPIC_KEY="$HAS_KEY"
    SKIP_UPDATE=1
  else
    SKIP_UPDATE=0
  fi
else
  echo "  ANTHROPIC_API_KEY is NOT set on Cloud Run."
  SKIP_UPDATE=0
fi
echo ""

# -- 4. Check Secret Manager for an existing Anthropic secret --
if [[ "$SKIP_UPDATE" -eq 0 ]]; then
  echo "-- Step 4: Check Secret Manager for ANTHROPIC_API_KEY --"
  SM_KEY=$(gcloud secrets versions access latest --secret="ANTHROPIC_API_KEY" --project="$PROJECT" 2>/dev/null || true)
  if [[ -n "$SM_KEY" ]]; then
    echo "  [OK] Found ANTHROPIC_API_KEY in Secret Manager (length ${#SM_KEY})"
    ANTHROPIC_KEY="$SM_KEY"
  else
    echo "  [X] ANTHROPIC_API_KEY not in Secret Manager"
    # Also try common alternative names
    for alt_name in anthropic-api-key anthropic_key ANTHROPIC_KEY; do
      alt_val=$(gcloud secrets versions access latest --secret="$alt_name" --project="$PROJECT" 2>/dev/null || true)
      if [[ -n "$alt_val" ]]; then
        echo "  [OK] Found $alt_name in Secret Manager (length ${#alt_val})"
        ANTHROPIC_KEY="$alt_val"
        break
      fi
    done
    if [[ -z "${ANTHROPIC_KEY:-}" ]]; then
      echo ""
      echo "  Paste your Anthropic API key."
      echo "  Get it from: https://console.anthropic.com/settings/keys"
      read -rsp "  ANTHROPIC_API_KEY: " ANTHROPIC_KEY; echo
      if [[ -z "$ANTHROPIC_KEY" ]]; then
        echo "ERROR: No key provided. Cannot proceed."
        exit 1
      fi
    fi
  fi
  echo ""
fi

# -- 5. Update Cloud Run with ANTHROPIC_API_KEY only --
if [[ "$SKIP_UPDATE" -eq 0 ]]; then
  echo "-- Step 5: Update Cloud Run env var ANTHROPIC_API_KEY --"
  echo "  Using --update-env-vars to preserve all existing vars."
  echo "  Variables being updated:"
  echo "  - ANTHROPIC_API_KEY (length ${#ANTHROPIC_KEY})"
  echo ""

  gcloud run services update "$SERVICE" \
    --region "$REGION" \
    --project "$PROJECT" \
    --update-env-vars="ANTHROPIC_API_KEY=${ANTHROPIC_KEY}"
  echo ""
else
  echo "-- Step 5: Skipped (keeping existing key) --"
  echo ""
fi

# -- 6. Wait for new revision --
echo "-- Step 6: Waiting for new revision --"
echo "  (20s wait for rollout...)"
sleep 20

# Show latest revision
LATEST_REV=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.latestReadyRevisionName)' 2>/dev/null || echo "?")
echo "  Latest ready revision: $LATEST_REV"

# Check traffic
TRAFFIC=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.traffic).format(revision_name,percent)' 2>/dev/null || echo "?")
echo "  Traffic: $TRAFFIC"
echo ""

# -- 7. Verify health --
echo "-- Step 7: Health check --"
HEALTH_RESPONSE=$(curl -sS --max-time 20 "$HEALTH_URL" 2>&1 || echo "CURL_FAILED")
if [[ "$HEALTH_RESPONSE" == "CURL_FAILED" || -z "$HEALTH_RESPONSE" ]]; then
  echo "  Health check FAILED"
  echo "  Checking service status..."
  gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT" \
    --format='value(status.conditions)' 2>/dev/null || true
  echo ""
  echo "  Recent logs:"
  gcloud logging read \
    'resource.type="cloud_run_revision" AND resource.labels.service_name="ada2physique-backend" AND severity>=ERROR' \
    --project="$PROJECT" --limit=10 --format="value(timestamp,severity,textPayload)" 2>/dev/null || true
else
  echo "  Health response:"
  echo "$HEALTH_RESPONSE" | python3 -m json.tool 2>/dev/null || echo "$HEALTH_RESPONSE"
fi
echo ""

# -- 8. Verify ANTHROPIC_API_KEY is configured (without printing value) --
echo "-- Step 8: Verify ANTHROPIC_API_KEY is configured --"
VERIFY_KEY=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).filter(e:e.name=="ANTHROPIC_API_KEY").map(e:e.value)' 2>/dev/null || echo "")
if [[ -n "$VERIFY_KEY" && "$VERIFY_KEY" != "" ]]; then
  echo "  [OK] ANTHROPIC_API_KEY is configured (length ${#VERIFY_KEY})"
else
  echo "  [FAIL] ANTHROPIC_API_KEY is NOT configured after update"
fi
echo ""

# -- 9. Direct Anthropic API test (without exposing key) --
echo "-- Step 9: Direct Anthropic API test --"
AI_MODEL=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).filter(e:e.name=="ANTHROPIC_MODEL").map(e:e.value)' 2>/dev/null || echo "")
if [[ -z "$AI_MODEL" ]]; then
  AI_MODEL="claude-sonnet-4-5"
fi
echo "  Model: $AI_MODEL"
echo "  Testing API call (key not shown)..."

ANTHROPIC_RESP=$(curl -sS --max-time 30 \
  -H "x-api-key: ${VERIFY_KEY:-$ANTHROPIC_KEY}" \
  -H "anthropic-version: 2023-06-01" \
  -H "content-type: application/json" \
  -d "{\"model\":\"$AI_MODEL\",\"max_tokens\":16,\"messages\":[{\"role\":\"user\",\"content\":\"Say hello in one word\"}]}" \
  "https://api.anthropic.com/v1/messages" 2>&1)

ANTHROPIC_RESULT=$(echo "$ANTHROPIC_RESP" | python3 -c "
import json,sys
try:
  d=json.load(sys.stdin)
  if 'error' in d:
    etype=d['error'].get('type','?')
    emsg=d['error'].get('message','?')[:200]
    print(f'ERROR: {etype} -- {emsg}')
  elif 'content' in d:
    text=d['content'][0].get('text','')[:100] if d.get('content') else ''
    print(f'OK: model={d.get(\"model\",\"?\")}, response=\"{text}\"')
  else:
    print(f'UNKNOWN: {str(d)[:200]}')
except:
  print(f'RAW: {sys.stdin.read()[:200]}')
" 2>&1)
echo "  Result: $ANTHROPIC_RESULT"
echo ""

# -- 10. Backend Generate Program test (if we can get a token) --
echo "-- Step 10: Backend /programs/generate test --"
echo "  To test Generate Program, you need a valid coach JWT."
echo "  Get it from: Browser DevTools > Application > Local Storage > sb-*-auth-token > access_token"
echo "  (Do NOT paste it here -- test manually in the production UI)"
echo ""
echo "  Instead, testing via direct Anthropic API (Step 9) confirms the key works."
echo ""

echo "========================================================"
echo "  FINAL STATUS"
echo "  Revision: $LATEST_REV"
if [[ -n "$VERIFY_KEY" && "$VERIFY_KEY" != "" ]]; then
  echo "  ANTHROPIC_API_KEY: configured (length ${#VERIFY_KEY})"
else
  echo "  ANTHROPIC_API_KEY: NOT configured"
fi
echo "  Anthropic API test: $ANTHROPIC_RESULT"
echo "  Health: see Step 7 above"
echo ""
if [[ "$ANTHROPIC_RESULT" == OK* ]]; then
  echo "  Generate Program should now work."
else
  echo "  Generate Program will still fail until the Anthropic error is resolved."
fi
echo "========================================================"
