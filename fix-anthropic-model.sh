#!/usr/bin/env bash
set -euo pipefail

# ====================================================================
# Ada2Physique -- Fix invalid Anthropic model name on Cloud Run
# This is a config-only fix, no code rebuild required.
# Run from your Mac terminal:  bash fix-anthropic-model.sh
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
echo "  Ada2Physique -- Fix Anthropic Model Name"
echo "  Changing: claude-sonnet-4-5-20250914 (INVALID)"
echo "  To:       claude-sonnet-4-5 (VALID)"
echo "========================================================"
echo ""

echo "-- Updating Cloud Run env var ANTHROPIC_MODEL --"
gcloud run services update "$SERVICE" \
  --region "$REGION" \
  --project "$PROJECT" \
  --update-env-vars="ANTHROPIC_MODEL=claude-sonnet-4-5"
echo ""

echo "-- Waiting 15s for revision rollout --"
sleep 15

echo "-- Health check --"
HEALTH_RESPONSE=$(curl -sS --max-time 20 "$HEALTH_URL" 2>&1 || echo "CURL_FAILED")
if [[ "$HEALTH_RESPONSE" == "CURL_FAILED" || -z "$HEALTH_RESPONSE" ]]; then
  echo "  Health check failed -- check Cloud Run logs"
  gcloud run services logs read "$SERVICE" --region "$REGION" --project "$PROJECT" --limit=10 2>/dev/null || true
else
  echo "  Health response:"
  echo "$HEALTH_RESPONSE" | python3 -m json.tool 2>/dev/null || echo "$HEALTH_RESPONSE"
fi
echo ""

echo "========================================================"
echo "  Done. The model should now show claude-sonnet-4-5."
echo "  Try Generate Program again."
echo "========================================================"
