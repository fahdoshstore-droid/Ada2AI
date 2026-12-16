#!/usr/bin/env bash
set -euo pipefail

# ====================================================================
# Ada2Physique -- Deploy backend to Cloud Run
# Builds the Docker image, deploys, and verifies.
# Run from your Mac terminal:  bash deploy-physique-backend.sh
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
IMAGE="gcr.io/${PROJECT}/${SERVICE}"
HEALTH_URL="https://ada2physique-backend-668575231350.us-central1.run.app/physique/v1/health"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "========================================================"
echo "  Ada2Physique -- Deploy Backend to Cloud Run"
echo "  Project: $PROJECT"
echo "  Service: $SERVICE"
echo "  Region:  $REGION"
echo "  Image:   $IMAGE"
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

# -- 2. Verify Docker auth for GCR --
echo "-- Step 2: Verify Docker auth --"
gcloud auth configure-docker --quiet 2>/dev/null || true
echo "[OK] Docker auth configured"
echo ""

# -- 3. Build the Docker image --
echo "-- Step 3: Build Docker image --"
echo "  Building from: $SCRIPT_DIR/backend/"
echo "  Dockerfile: backend/Dockerfile"
echo "  Tag: $IMAGE"
echo ""
gcloud builds submit "$SCRIPT_DIR/backend/" \
  --tag "$IMAGE" \
  --project "$PROJECT" \
  --quiet
echo ""
echo "[OK] Image built and pushed: $IMAGE"
echo ""

# -- 4. Deploy to Cloud Run --
echo "-- Step 4: Deploy to Cloud Run --"
echo "  Updating service with new image (env vars preserved)..."
echo ""
gcloud run deploy "$SERVICE" \
  --image "$IMAGE" \
  --region "$REGION" \
  --project "$PROJECT" \
  --platform managed \
  --allow-unauthenticated \
  --quiet
echo ""
echo "[OK] Deployed to Cloud Run"
echo ""

# -- 5. Show new revision --
echo "-- Step 5: New revision info --"
LATEST_REV=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.latestReadyRevisionName)' 2>/dev/null || echo "?")
echo "  Latest ready revision: $LATEST_REV"

TRAFFIC=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.traffic).format(revision_name,percent)' 2>/dev/null || echo "?")
echo "  Traffic: $TRAFFIC"
echo ""

# -- 6. Wait and verify health --
echo "-- Step 6: Health check --"
echo "  Waiting 15s for revision to serve..."
sleep 15
HEALTH_RESPONSE=$(curl -sS --max-time 20 "$HEALTH_URL" 2>&1 || echo "CURL_FAILED")
if [[ "$HEALTH_RESPONSE" == "CURL_FAILED" || -z "$HEALTH_RESPONSE" ]]; then
  echo "  Health check FAILED"
  echo "  Recent logs:"
  gcloud logging read \
    'resource.type="cloud_run_revision" AND resource.labels.service_name="ada2physique-backend" AND severity>=ERROR' \
    --project="$PROJECT" --limit=10 --format="value(timestamp,severity,textPayload)" 2>/dev/null || true
else
  echo "  Health response:"
  echo "$HEALTH_RESPONSE" | python3 -m json.tool 2>/dev/null || echo "$HEALTH_RESPONSE"
fi
echo ""

# -- 7. Show Cloud Run logs (any AI errors) --
echo "-- Step 7: Recent AI-related logs --"
gcloud logging read \
  'resource.type="cloud_run_revision" AND resource.labels.service_name="ada2physique-backend" AND (textPayload~"Anthropic" OR textPayload~"provider" OR textPayload~"error" OR jsonPayload.message~"Anthropic")' \
  --project="$PROJECT" --limit=20 --format="value(timestamp,severity,textPayload)" 2>/dev/null || echo "(no logs or could not read)"
echo ""

# -- 8. Test Generate Program via curl (if we can get a token) --
echo "-- Step 8: Generate Program test --"
echo "  To test /programs/generate, you need a coach JWT."
echo "  Option A: Test from the production UI (https://physique-three.vercel.app)"
echo "  Option B: Get a token from DevTools and run:"
echo "    curl -sS -X POST \\"
echo "      -H 'Authorization: Bearer <COACH_JWT>' \\"
echo "      -H 'Content-Type: application/json' \\"
echo "      -d '{\"athlete_id\":\"<ID>\",\"goal\":\"muscle\",\"experience_level\":\"intermediate\",\"equipment\":[\"gym\"],\"weak_body_parts\":[\"chest\"],\"training_frequency\":4}' \\"
echo "      $HEALTH_URL/../programs/generate"
echo ""
echo "  The 503 response will now contain the REAL Anthropic error:"
echo '    {"detail":"AI provider error: anthropic <error_type> (<status>) -- <message>"}'
echo ""

echo "========================================================"
echo "  DEPLOYMENT COMPLETE"
echo "  Revision: $LATEST_REV"
echo "  Health: see Step 6"
echo "  Logs: see Step 7"
echo ""
echo "  NEXT: Try Generate Program from the production UI."
echo "  The error message will now show the real Anthropic failure"
echo "  instead of a generic 'AI provider unavailable' message."
echo "========================================================"
