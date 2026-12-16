#!/usr/bin/env bash
set -euo pipefail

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
echo "  Ada2Physique -- Deployment Status Check"
echo "========================================================"
echo ""

# -- 1. Latest Cloud Build jobs --
echo "-- 1. Latest Cloud Build jobs (last 5) --"
gcloud builds list \
  --project="$PROJECT" \
  --limit=5 \
  --format="table(id,createTime,status,source.storageSource.object,results.images.name)" 2>/dev/null || echo "(could not read)"
echo ""

# -- 2. Current Cloud Run revision --
echo "-- 2. Current Cloud Run revision --"
LATEST_REV=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.latestReadyRevisionName)' 2>/dev/null || echo "?")
echo "  Latest ready revision: $LATEST_REV"
echo ""

# -- 3. Traffic --
echo "-- 3. Traffic split --"
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.traffic).format(revision_name,percent)' 2>/dev/null | tr ',' '\n' | sed 's/^/  /' || echo "(could not read)"
echo ""

# -- 4. Container image currently serving --
echo "-- 4. Container image on latest revision --"
gcloud run revisions describe "$LATEST_REV" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.containers[0].image)' 2>/dev/null | sed 's/^/  /' || echo "(could not read)"
echo ""

# -- 5. Env var names on running revision --
echo "-- 5. Env vars on running revision (names only) --"
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).format(name)' 2>/dev/null | tr ',' '\n' | sed 's/^/  - /' || echo "(could not read)"
echo ""

# -- 6. Health check --
echo "-- 6. Health endpoint --"
HEALTH=$(curl -sS --max-time 15 "$HEALTH_URL" 2>&1 || echo "CURL_FAILED")
if [[ "$HEALTH" == "CURL_FAILED" ]]; then
  echo "  FAILED to reach health endpoint"
else
  echo "$HEALTH" | python3 -m json.tool 2>/dev/null || echo "  $HEALTH"
fi
echo ""

# -- 7. Check if new code is deployed (look for ProviderError in logs) --
echo "-- 7. Check for new code (ProviderError pattern in logs) --"
LOGS=$(gcloud logging read \
  'resource.type="cloud_run_revision" AND resource.labels.service_name="ada2physique-backend" AND (textPayload~"ProviderError" OR textPayload~"provider error" OR textPayload~"AI provider error")' \
  --project="$PROJECT" --limit=5 --format="value(timestamp,severity,textPayload)" 2>/dev/null || echo "")
if [[ -n "$LOGS" ]]; then
  echo "  [FOUND] New code appears deployed (ProviderError pattern in logs):"
  echo "$LOGS" | sed 's/^/    /'
else
  echo "  [NOT FOUND] No ProviderError logs found."
  echo "  The new code may not be deployed yet, or no /programs/generate"
  echo "  request has been made since the deploy."
fi
echo ""

# -- 8. Recent errors in Cloud Run --
echo "-- 8. Recent ERROR logs --"
gcloud logging read \
  'resource.type="cloud_run_revision" AND resource.labels.service_name="ada2physique-backend" AND severity>=ERROR' \
  --project="$PROJECT" --limit=10 --format="value(timestamp,severity,textPayload)" 2>/dev/null | sed 's/^/  /' || echo "(no errors or could not read)"
echo ""

echo "========================================================"
echo "  Status check complete."
echo "========================================================"
