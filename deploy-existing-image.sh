#!/usr/bin/env bash
set -euo pipefail

# ====================================================================
# Ada2Physique -- Deploy existing build image to Cloud Run
# No rebuild. No code changes. No env var changes.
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
IMAGE="gcr.io/${PROJECT}/${SERVICE}@sha256:16b78d066700c5755997a43979eee4593980fb7e4e7b9b078ce9edf80464ab13"
HEALTH_URL="https://ada2physique-backend-668575231350.us-central1.run.app/physique/v1/health"

echo "========================================================"
echo "  Ada2Physique -- Deploy Existing Image"
echo "  Image: $IMAGE"
echo "  No rebuild. No code changes. No env var changes."
echo "========================================================"
echo ""

# -- 1. Verify gcloud auth --
echo "-- Step 1: Verify gcloud auth --"
if ! gcloud auth list --format='value(account)' 2>/dev/null | grep -q '@'; then
  echo "ERROR: gcloud is not authenticated. Run: gcloud auth login"
  exit 1
fi
echo "[OK] Authenticated"
gcloud config set project "$PROJECT" 2>/dev/null || true
echo ""

# -- 2. Show current revision (before) --
echo "-- Step 2: Current revision (before deploy) --"
OLD_REV=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.latestReadyRevisionName)' 2>/dev/null || echo "?")
echo "  Current revision: $OLD_REV"
echo ""

# -- 3. Deploy the existing image --
echo "-- Step 3: Deploy existing image --"
echo "  gcloud run deploy $SERVICE --image <digest> ..."
echo ""

gcloud run deploy "$SERVICE" \
  --image "$IMAGE" \
  --region "$REGION" \
  --project "$PROJECT" \
  --platform managed \
  --allow-unauthenticated \
  --quiet

echo ""
echo "[OK] Deploy command completed"
echo ""

# -- 4. Wait for new revision --
echo "-- Step 4: Wait for new revision --"
sleep 15

NEW_REV=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.latestReadyRevisionName)' 2>/dev/null || echo "?")
echo "  New revision: $NEW_REV"
echo ""

# -- 5. Verify revision is Ready --
echo "-- Step 5: Revision conditions --"
gcloud run revisions describe "$NEW_REV" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.conditions).format(type,status)' 2>/dev/null | tr ',' '\n' | sed 's/^/  /' || echo "(could not read)"
echo ""

# -- 6. Verify 100% traffic --
echo "-- Step 6: Traffic split --"
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.traffic).format(revision_name,percent)' 2>/dev/null | tr ',' '\n' | sed 's/^/  /' || echo "(could not read)"
echo ""

# -- 7. Verify image on new revision --
echo "-- Step 7: Image on new revision --"
gcloud run revisions describe "$NEW_REV" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.containers[0].image)' 2>/dev/null | sed 's/^/  /' || echo "(could not read)"
echo ""

# -- 8. Health check --
echo "-- Step 8: Health check --"
HEALTH=$(curl -sS --max-time 20 "$HEALTH_URL" 2>&1 || echo "CURL_FAILED")
if [[ "$HEALTH" == "CURL_FAILED" || -z "$HEALTH" ]]; then
  echo "  FAILED to reach health endpoint"
  echo "  Recent logs:"
  gcloud logging read \
    'resource.type="cloud_run_revision" AND resource.labels.service_name="ada2physique-backend" AND severity>=ERROR' \
    --project="$PROJECT" --limit=10 --format="value(timestamp,severity,textPayload)" 2>/dev/null | sed 's/^/    /' || true
else
  echo "  Health response:"
  echo "$HEALTH" | python3 -m json.tool 2>/dev/null || echo "  $HEALTH"
fi
echo ""

# -- Summary --
echo "========================================================"
echo "  DEPLOYMENT SUMMARY"
echo "========================================================"
echo "  Previous revision: $OLD_REV"
echo "  New revision:      $NEW_REV"
echo "  Image:             $IMAGE"
echo "  Health:            see Step 8"
echo "========================================================"
