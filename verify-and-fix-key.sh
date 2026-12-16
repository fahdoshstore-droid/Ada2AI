#!/usr/bin/env bash
set -euo pipefail

# ====================================================================
# Ada2Physique -- Verify and fix ANTHROPIC_API_KEY on Cloud Run
# Properly checks both plain env vars AND Secret Manager references.
# Run from your Mac terminal:  bash verify-and-fix-key.sh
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
echo "  Ada2Physique -- Verify & Fix ANTHROPIC_API_KEY"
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

# -- 2. Show current revision --
echo "-- Step 2: Current revision --"
LATEST_REV=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.latestReadyRevisionName)' 2>/dev/null || echo "?")
echo "  Latest ready revision: $LATEST_REV"

TRAFFIC=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(status.traffic).format(revision_name,percent)' 2>/dev/null || echo "?")
echo "  Traffic: $TRAFFIC"
echo ""

# -- 3. Inspect ALL env vars in detail (names + whether plain or secret) --
echo "-- Step 3: Full env var inspection --"
echo "  Checking both plain env vars AND Secret Manager references..."
echo ""

# Method 1: Get the full env list in YAML format (shows both value and secret references)
echo "  === Env vars (YAML format) ==="
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='yaml(spec.template.spec.containers[0].env)' 2>/dev/null | grep -E 'name:|value:|valueFrom:|secretKeyRef:|name:.*secret' | sed 's/value:.*/value: <redacted>/; s/secretKeyRef:/secretKeyRef:/; s/key: /key: /' || echo "  (could not read)"
echo ""

# Method 2: Also check for Secret Manager volume mounts
echo "  === Secret Manager volume mounts (if any) ==="
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='yaml(spec.template.spec.containers[0].volumeMounts)' 2>/dev/null || echo "  (none)"
echo ""

# Method 3: Check env var names only (quick summary)
echo "  === Env var names ==="
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.containers[0].env).format(name)' 2>/dev/null | tr ',' '\n' | sed 's/^/  - /' || echo "  (could not read)"
echo ""

# -- 4. Specifically check ANTHROPIC_API_KEY --
echo "-- Step 4: Check ANTHROPIC_API_KEY specifically --"

# Check as plain env var
PLAIN_KEY=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='csv(spec.template.spec.containers[0].env)[no headers]' 2>/dev/null | \
  python3 -c "
import sys,csv
for row in csv.reader(sys.stdin):
    if len(row)>=2 and row[0]=='ANTHROPIC_API_KEY':
        print(row[1])
        break
" 2>/dev/null || echo "")

# Also try YAML approach to detect secret references
SECRET_REF=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='yaml(spec.template.spec.containers[0].env)' 2>/dev/null | \
  python3 -c "
import sys,yaml
data = yaml.safe_load(sys.stdin)
if data:
  for env in data:
    name = env.get('name','')
    if name == 'ANTHROPIC_API_KEY':
      if 'value' in env and env['value']:
        print(f'PLAIN: length={len(env[\"value\"])}')
      elif 'valueFrom' in env:
        vk = env.get('valueFrom',{}).get('secretKeyRef',{})
        print(f'SECRET_REF: secret={vk.get(\"name\",\"?\")}, key={vk.get(\"key\",\"?\")}')
      else:
        print('PRESENT_BUT_EMPTY')
      break
  else:
    print('NOT_FOUND')
else:
  print('NOT_FOUND')
" 2>/dev/null || echo "PARSE_FAILED")

echo "  Result: $SECRET_REF"

if [[ "$SECRET_REF" == "NOT_FOUND" || "$SECRET_REF" == "PRESENT_BUT_EMPTY" ]]; then
  echo "  [X] ANTHROPIC_API_KEY is NOT configured on the running revision"
  NEEDS_UPDATE=1
elif [[ "$SECRET_REF" == PLAIN* ]]; then
  echo "  [OK] ANTHROPIC_API_KEY is configured as plain env var"
  NEEDS_UPDATE=0
elif [[ "$SECRET_REF" == SECRET_REF* ]]; then
  echo "  [OK] ANTHROPIC_API_KEY is configured via Secret Manager reference"
  NEEDS_UPDATE=0
else
  echo "  [?] Could not determine status ($SECRET_REF)"
  echo "  Proceeding with update to be safe."
  NEEDS_UPDATE=1
fi
echo ""

# -- 5. If key is missing, update it --
if [[ "$NEEDS_UPDATE" -eq 1 ]]; then
  echo "-- Step 5: Update ANTHROPIC_API_KEY --"

  # Check Secret Manager first
  SM_KEY=$(gcloud secrets versions access latest --secret="ANTHROPIC_API_KEY" --project="$PROJECT" 2>/dev/null || true)
  if [[ -n "$SM_KEY" ]]; then
    echo "  [OK] Found ANTHROPIC_API_KEY in Secret Manager (length ${#SM_KEY})"
    ANTHROPIC_KEY="$SM_KEY"
  else
    # Try alternative names
    for alt in anthropic-api-key anthropic_key ANTHROPIC_KEY; do
      alt_val=$(gcloud secrets versions access latest --secret="$alt" --project="$PROJECT" 2>/dev/null || true)
      if [[ -n "$alt_val" ]]; then
        echo "  [OK] Found $alt in Secret Manager (length ${#alt_val})"
        ANTHROPIC_KEY="$alt_val"
        break
      fi
    done

    if [[ -z "${ANTHROPIC_KEY:-}" ]]; then
      echo "  [X] Not in Secret Manager"
      echo "  Paste your Anthropic API key (hidden input)."
      echo "  Get it from: https://console.anthropic.com/settings/keys"
      read -rsp "  ANTHROPIC_API_KEY: " ANTHROPIC_KEY; echo
      if [[ -z "$ANTHROPIC_KEY" ]]; then
        echo "ERROR: No key provided. Cannot proceed."
        exit 1
      fi
    fi
  fi
  echo ""
  echo "  Updating Cloud Run with --update-env-vars (preserves all other vars)..."
  gcloud run services update "$SERVICE" \
    --region "$REGION" \
    --project "$PROJECT" \
    --update-env-vars="ANTHROPIC_API_KEY=${ANTHROPIC_KEY}"
  echo ""
  echo "  Waiting 20s for new revision..."
  sleep 20

  # Show new revision
  LATEST_REV=$(gcloud run services describe "$SERVICE" \
    --region "$REGION" --project "$PROJECT" \
    --format='value(status.latestReadyRevisionName)' 2>/dev/null || echo "?")
  echo "  New revision: $LATEST_REV"

  TRAFFIC=$(gcloud run services describe "$SERVICE" \
    --region "$REGION" --project "$PROJECT" \
    --format='value(status.traffic).format(revision_name,percent)' 2>/dev/null || echo "?")
  echo "  Traffic: $TRAFFIC"
  echo ""
else
  echo "-- Step 5: Skipped (key already configured) --"
  echo ""
fi

# -- 6. Re-verify ANTHROPIC_API_KEY on the running revision --
echo "-- Step 6: Re-verify ANTHROPIC_API_KEY on running revision --"
REVERIFY=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='yaml(spec.template.spec.containers[0].env)' 2>/dev/null | \
  python3 -c "
import sys,yaml
data = yaml.safe_load(sys.stdin)
if data:
  for env in data:
    name = env.get('name','')
    if name == 'ANTHROPIC_API_KEY':
      if 'value' in env and env['value']:
        print(f'PLAIN: length={len(env[\"value\"])}')
      elif 'valueFrom' in env:
        vk = env.get('valueFrom',{}).get('secretKeyRef',{})
        print(f'SECRET_REF: secret={vk.get(\"name\",\"?\")}, key={vk.get(\"key\",\"?\")}')
      else:
        print('PRESENT_BUT_EMPTY')
      break
  else:
    print('NOT_FOUND')
else:
  print('NOT_FOUND')
" 2>/dev/null || echo "PARSE_FAILED")
echo "  $REVERIFY"
echo ""

# -- 7. Health check --
echo "-- Step 7: Health check --"
HEALTH_RESPONSE=$(curl -sS --max-time 20 "$HEALTH_URL" 2>&1 || echo "CURL_FAILED")
if [[ "$HEALTH_RESPONSE" == "CURL_FAILED" || -z "$HEALTH_RESPONSE" ]]; then
  echo "  FAILED to reach health endpoint"
else
  echo "$HEALTH_RESPONSE" | python3 -m json.tool 2>/dev/null || echo "$HEALTH_RESPONSE"
fi
echo ""

# -- 8. Extract key from Cloud Run and test Anthropic API directly --
echo "-- Step 8: Direct Anthropic API test (using key FROM Cloud Run) --"
# Get the actual key value from Cloud Run (not from local input)
CR_KEY=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='yaml(spec.template.spec.containers[0].env)' 2>/dev/null | \
  python3 -c "
import sys,yaml
data = yaml.safe_load(sys.stdin)
if data:
  for env in data:
    if env.get('name')=='ANTHROPIC_API_KEY' and 'value' in env:
      print(env['value'])
      break
" 2>/dev/null || echo "")

CR_MODEL=$(gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT" \
  --format='yaml(spec.template.spec.containers[0].env)' 2>/dev/null | \
  python3 -c "
import sys,yaml
data = yaml.safe_load(sys.stdin)
if data:
  for env in data:
    if env.get('name')=='ANTHROPIC_MODEL' and 'value' in env:
      print(env['value'])
      break
" 2>/dev/null || echo "")

if [[ -n "$CR_KEY" ]]; then
  MODEL_TO_USE="${CR_MODEL:-claude-sonnet-4-5}"
  echo "  Key source: Cloud Run (length ${#CR_KEY})"
  echo "  Model: $MODEL_TO_USE"
  echo "  Testing API call..."
  ANTHROPIC_RESP=$(curl -sS --max-time 30 \
    -H "x-api-key: $CR_KEY" \
    -H "anthropic-version: 2023-06-01" \
    -H "content-type: application/json" \
    -d "{\"model\":\"$MODEL_TO_USE\",\"max_tokens\":16,\"messages\":[{\"role\":\"user\",\"content\":\"Say hello\"}]}" \
    "https://api.anthropic.com/v1/messages" 2>&1)
  RESULT=$(echo "$ANTHROPIC_RESP" | python3 -c "
import json,sys
try:
  d=json.load(sys.stdin)
  if 'error' in d:
    print(f'ERROR: {d[\"error\"].get(\"type\",\"?\")} -- {d[\"error\"].get(\"message\",\"?\")[:200]}')
  elif 'content' in d:
    txt=d['content'][0].get('text','')[:80] if d.get('content') else ''
    print(f'OK: model={d.get(\"model\",\"?\")}, response=\"{txt}\"')
  else:
    print(f'UNKNOWN: {str(d)[:200]}')
except:
  print(f'RAW: {sys.stdin.read()[:200]}')
" 2>&1)
  echo "  Result: $RESULT"
else
  echo "  [X] Could not extract key from Cloud Run"
  echo "  If Secret Manager reference is used, the key value is not visible via gcloud describe."
  echo "  Testing with health endpoint instead..."
  RESULT="SKIP_NO_KEY"
fi
echo ""

# -- 9. Summary --
echo "========================================================"
echo "  FINAL REPORT"
echo "========================================================"
echo "  Revision: $LATEST_REV"
echo "  Traffic: $TRAFFIC"
echo "  ANTHROPIC_API_KEY: $REVERIFY"
echo "  Health: see Step 7"
echo "  Anthropic API test: $RESULT"
echo ""
if [[ "$REVERIFY" == PLAIN* || "$REVERIFY" == SECRET_REF* ]]; then
  if [[ "$RESULT" == OK* ]]; then
    echo "  Generate Program: key is configured and Anthropic API accepts it."
    echo "  The production /programs/generate should work."
  else
    echo "  Generate Program: key is configured but Anthropic API test failed."
    echo "  Remaining blocker: $RESULT"
  fi
else
  echo "  Generate Program: ANTHROPIC_API_KEY is NOT properly configured."
  echo "  Remaining blocker: key not on running revision"
fi
echo "========================================================"
