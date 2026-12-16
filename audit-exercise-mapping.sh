#!/usr/bin/env bash
set -euo pipefail

# ====================================================================
# Ada2Physique -- Audit exercise mapping for active athlete program
# Run from your Mac terminal:  bash audit-exercise-mapping.sh
# Queries live Supabase to map program exercises to exercise library.
# ====================================================================

echo "========================================================"
echo "  Ada2Physique -- Exercise Mapping Audit"
echo "========================================================"
echo ""

# Read Supabase config from env files
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SUPABASE_URL=""
SUPABASE_ANON_KEY=""

for f in "$SCRIPT_DIR/physique/.env.local" "$SCRIPT_DIR/.env" "$SCRIPT_DIR/backend/.env"; do
  if [[ -f "$f" ]]; then
    if [[ -z "$SUPABASE_URL" ]]; then
      SUPABASE_URL=$(grep '^VITE_SUPABASE_URL=' "$f" 2>/dev/null | head -1 | sed 's/^VITE_SUPABASE_URL=//' || true)
      [[ -z "$SUPABASE_URL" ]] && SUPABASE_URL=$(grep '^SUPABASE_URL=' "$f" 2>/dev/null | head -1 | sed 's/^SUPABASE_URL=//' || true)
    fi
    if [[ -z "$SUPABASE_ANON_KEY" ]]; then
      SUPABASE_ANON_KEY=$(grep '^VITE_SUPABASE_ANON_KEY=' "$f" 2>/dev/null | head -1 | sed 's/^VITE_SUPABASE_ANON_KEY=//' || true)
      [[ -z "$SUPABASE_ANON_KEY" ]] && SUPABASE_ANON_KEY=$(grep '^SUPABASE_ANON_KEY=' "$f" 2>/dev/null | head -1 | sed 's/^SUPABASE_ANON_KEY=//' || true)
    fi
  fi
done

if [[ -z "$SUPABASE_URL" || -z "$SUPABASE_ANON_KEY" ]]; then
  echo "ERROR: Could not read Supabase URL/ANON_KEY from env files"
  exit 1
fi

echo "Supabase URL: $SUPABASE_URL"
echo ""

# 1. List all exercise library entries
echo "-- 1. Exercise library entries --"
EXERCISES=$(curl -sS --max-time 15 \
  -H "apikey: $SUPABASE_ANON_KEY" \
  "${SUPABASE_URL}/rest/v1/physique_exercise_library?select=id,name,name_ar,category,instructions,video_demo_url,image_url&order=name.asc" 2>&1)

echo "$EXERCISES" | python3 -c "
import json,sys
try:
  data=json.load(sys.stdin)
  if isinstance(data, list):
    print(f'  Total exercises in library: {len(data)}')
    print()
    for e in data:
      name = e.get('name','?')
      has_instr = 'Y' if e.get('instructions') else 'N'
      has_video = 'Y' if e.get('video_demo_url') else 'N'
      has_image = 'Y' if e.get('image_url') else 'N'
      print(f'  - {name}: instructions={has_instr} video={has_video} image={has_image}')
  else:
    print(f'  Error: {data}')
except Exception as ex:
  print(f'  Parse error: {ex}')
  print(f'  Raw: {sys.stdin.read()[:200]}')
" 2>&1
echo ""

# 2. List all active programs
echo "-- 2. Active programs --"
PROGRAMS=$(curl -sS --max-time 15 \
  -H "apikey: $SUPABASE_ANON_KEY" \
  -H "Authorization: Bearer $SUPABASE_ANON_KEY" \
  "${SUPABASE_URL}/rest/v1/physique_programs?select=id,name,goal,status,duration_weeks&order=created_at.desc&limit=10" 2>&1)

echo "$PROGRAMS" | python3 -c "
import json,sys
try:
  data=json.load(sys.stdin)
  if isinstance(data, list):
    print(f'  Programs found: {len(data)}')
    for p in data:
      print(f'  - {p.get(\"name\",\"?\")} (id={p.get(\"id\",\"?\")[:8]}...) status={p.get(\"status\",\"?\")} goal={p.get(\"goal\",\"?\")}')
  else:
    print(f'  Note: {data.get(\"message\",\"need auth token to see programs\")}')
except:
  print('  (need authenticated session to see programs)')
" 2>&1
echo ""

# 3. List all program blocks with exercise names
echo "-- 3. All distinct exercise names in program blocks --"
BLOCKS=$(curl -sS --max-time 15 \
  -H "apikey: $SUPABASE_ANON_KEY" \
  "${SUPABASE_URL}/rest/v1/physique_program_blocks?select=exercise_name,exercise_id,sets,reps&order=exercise_name.asc" 2>&1)

echo "$BLOCKS" | python3 -c "
import json,sys
try:
  data=json.load(sys.stdin)
  if isinstance(data, list):
    names = {}
    for b in data:
      name = b.get('exercise_name','?')
      if name not in names:
        names[name] = {'count': 0, 'has_id': False}
      names[name]['count'] += 1
      if b.get('exercise_id'):
        names[name]['has_id'] = True

    print(f'  Distinct exercises in program blocks: {len(names)}')
    print()
    mapped = [n for n,v in names.items() if v['has_id']]
    unmapped = [n for n,v in names.items() if not v['has_id']]
    print(f'  MAPPED (have exercise_id): {len(mapped)}')
    for n in sorted(mapped):
      print(f'    [OK] {n} (used {names[n][\"count\"]}x)')
    print()
    print(f'  UNMAPPED (no exercise_id): {len(unmapped)}')
    for n in sorted(unmapped):
      print(f'    [MISSING] {n} (used {names[n][\"count\"]}x)')
  else:
    print(f'  Note: {data.get(\"message\",\"need auth token\")}')
except:
  print('  (need authenticated session)')
" 2>&1
echo ""

echo "========================================================"
echo "  Audit complete. Use the UNMAPPED list to create"
echo "  missing exercise library entries."
echo "========================================================"
