#!/usr/bin/env bash
set -euo pipefail

# ====================================================================
# Ada2Physique -- Diagnose actual AI provider error from Cloud Run
# Run from your Mac terminal:  bash diagnose-ai-error.sh
# ====================================================================

# -- Fix: Force gcloud to use a supported Python (3.10+) --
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
echo "  Ada2Physique -- AI Error Diagnostic"
echo "========================================================"
echo ""

# -- 1. Check health endpoint --
echo "-- Step 1: Health endpoint --"
HEALTH=$(curl -sS --max-time 15 "$HEALTH_URL" 2>&1 || echo "FAILED")
echo "$HEALTH" | python3 -m json.tool 2>/dev/null || echo "$HEALTH"
echo ""

# -- 2. Check current Cloud Run env var NAMES --
echo "-- Step 2: Current Cloud Run env vars (names only) --"
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).format(name)' 2>/dev/null | tr ',' '\n' | sed 's/^/  - /' || echo "  (could not read)"
echo ""

# -- 3. Check current revision --
echo "-- Step 3: Current revision --"
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.latestReadyRevisionName)' 2>/dev/null || echo "(could not read)"
echo ""

# -- 4. Pull recent Cloud Run logs (WARNING and above) --
echo "-- Step 4: Recent Cloud Run logs (WARNING+, last 50) --"
echo "  Looking for Anthropic errors and /programs/generate failures..."
echo ""
gcloud logging read \
  'resource.type="cloud_run_revision" AND resource.labels.service_name="ada2physique-backend" AND severity>=WARNING' \
  --project="$PROJECT" \
  --limit=50 \
  --format="value(timestamp,severity,textPayload)" 2>/dev/null || echo "(could not read logs)"
echo ""

# -- 5. Pull ALL recent logs (including INFO) for /programs/generate --
echo "-- Step 5: Recent logs mentioning programs/generate or Anthropic --"
gcloud logging read \
  'resource.type="cloud_run_revision" AND resource.labels.service_name="ada2physique-backend" AND (textPayload~"programs/generate" OR textPayload~"Anthropic" OR textPayload~"Ollama" OR textPayload~"provider" OR textPayload~"error" OR jsonPayload.message~"Anthropic")' \
  --project="$PROJECT" \
  --limit=50 \
  --format="value(timestamp,severity,textPayload,jsonPayload.message)" 2>/dev/null || echo "(could not read logs)"
echo ""

# -- 6. Test Anthropic API directly (without exposing the key) --
echo "-- Step 6: Direct Anthropic API test (key not shown) --"
echo "  Getting ANTHROPIC_API_KEY from Cloud Run..."
AI_KEY=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).filter(e:e.name=="ANTHROPIC_API_KEY").map(e:e.value)' 2>/dev/null || echo "")

AI_MODEL=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).filter(e:e.name=="ANTHROPIC_MODEL").map(e:e.value)' 2>/dev/null || echo "")

if [[ -n "$AI_KEY" && "$AI_KEY" != "" ]]; then
  echo "  ANTHROPIC_API_KEY: set (length ${#AI_KEY})"
  echo "  ANTHROPIC_MODEL: ${AI_MODEL:-<not set, using code default>}"
  echo ""
  echo "  Testing API call to Anthropic..."
  ANTHROPIC_RESP=$(curl -sS --max-time 30 \
    -H "x-api-key: $AI_KEY" \
    -H "anthropic-version: 2023-06-01" \
    -H "content-type: application/json" \
    -d "{\"model\":\"${AI_MODEL:-claude-sonnet-4-5}\",\"max_tokens\":16,\"messages\":[{\"role\":\"user\",\"content\":\"Say hello\"}]}" \
    "https://api.anthropic.com/v1/messages" 2>&1)
  ANTHROPIC_STATUS=$(echo "$ANTHROPIC_RESP" | python3 -c "
import json,sys
try:
  d=json.load(sys.stdin)
  if 'error' in d:
    print(f\"ERROR {d['error'].get('type','?')}: {d['error'].get('message','?')[:300]}\")
  elif 'content' in d:
    print(f\"OK: model={d.get('model','?')}, content_len={len(d.get('content',[]))}\")
  else:
    print(f\"UNKNOWN: {str(d)[:300]}\")
except:
  print(f\"RAW: {sys.stdin.read()[:300]}\")
" 2>&1)
  echo "  Result: $ANTHROPIC_STATUS"
else
  echo "  ANTHROPIC_API_KEY: NOT SET on Cloud Run"
  echo "  This is the root cause -- the AI key is missing."
fi
echo ""

echo "========================================================"
echo "  Diagnostic complete."
echo "  The WARNING logs in Step 4 show the REAL Anthropic error."
echo "  The direct test in Step 6 confirms if the key/model works."
echo "========================================================"
