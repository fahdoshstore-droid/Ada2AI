# Ada2AI Football Intelligence Platform — Documentation

## Overview

Ada2AI is a football intelligence platform that turns real match video into structured weekly football intelligence reports. The system uses YOLO computer vision, heuristic event extraction, and provenance-labeled intelligence modules to produce analysis without fabricating data.

## Architecture

```
REAL MATCH VIDEO
    ↓
VIDEO INGESTION (yt-dlp / file upload)
    ↓
YOLO / COMPUTER VISION (YOLO11n + ByteTrack)
    ↓
PLAYER + BALL DETECTION
    ↓
PLAYER TRACKING (ByteTrack)
    ↓
EVENT EXTRACTION (heuristic: pass, sprint, shot, pressure, transition)
    ↓
EVENT PROVENANCE ENRICHMENT (VERIFIED / DERIVED / HEURISTIC / NOT_AVAILABLE)
    ↓
PLAYER INTELLIGENCE (physical, technical, tactical metrics with provenance)
    ↓
TEAM INTELLIGENCE (scoring with documented formulas, confidence, provenance)
    ↓
LINE / UNIT ANALYSIS (defense, midfield, attack)
    ↓
COACH INTELLIGENCE (formation, substitutions, impact assessment)
    ↓
SEASON INTELLIGENCE (historical trends across multiple matches)
    ↓
AI RECONSTRUCTION (counterfactual scenarios — labeled SIMULATION / COUNTERFACTUAL)
    ↓
EDITORIAL ENGINE (story selection + weekly script)
    ↓
GRAPHICS DATA (structured JSON for broadcast graphics)
    ↓
DASHBOARD (MatchIntelligence.tsx)
```

## Modules

### Backend (`backend/football_intelligence/`)

| Module | File | Description |
|--------|------|-------------|
| Event Provenance | `event_provenance.py` | Classifies every event by evidence level |
| Player Intelligence | `player_intelligence.py` | Player metrics + evidence-based insights |
| Team Intelligence | `team_intelligence.py` | Team scoring with documented formulas |
| Line Analysis | `line_analysis.py` | Defense/midfield/attack unit analysis |
| Coach Intelligence | `coach_intelligence.py` | Formation, substitutions, impact assessment |
| Season Intelligence | `season_intelligence.py` | Historical multi-match analysis |
| AI Reconstruction | `ai_reconstruction.py` | Counterfactual event reconstruction |
| Editorial Engine | `editorial_engine.py` | Story selection + weekly script generation |
| Graphics Data | `graphics_data.py` | Structured JSON for broadcast graphics |
| Player Identity | `player_identity.py` | Track-to-player identity framework |
| Orchestrator | `match_intelligence.py` | Single entry point for all modules |

### Calibration (`backend/calibration/`)

| Module | File | Description |
|--------|------|-------------|
| Pitch Calibrator | `calibrator.py` | Manual homography + uncalibrated fallback |

### Backend (`backend/ingest_video.py`)

| Module | File | Description |
|--------|------|-------------|
| Video Ingestion | `ingest_video.py` | yt-dlp wrapper with metadata recording |

## API Endpoints

### Match Intelligence

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/intelligence/match/analyze` | Full match intelligence pipeline |
| GET | `/intelligence/match/{id}/players` | Player intelligence for a match |
| GET | `/intelligence/match/{id}/teams` | Team intelligence for a match |
| GET | `/intelligence/match/{id}/lines` | Line/unit analysis for a match |
| GET | `/intelligence/match/{id}/coach` | Coach intelligence for a match |
| GET | `/intelligence/match/{id}/editorial` | Weekly editorial (stories + script) |
| GET | `/intelligence/match/{id}/graphics` | Graphics data for a match |

### Season Intelligence

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/season/intelligence` | Season summary |
| GET | `/season/intelligence?query=X` | Specific season query |

### Calibration

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/calibration/manual` | Set manual pitch calibration |

### Player Identity

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/identity/roster/{team_id}` | Set team roster |
| POST | `/identity/confirm` | Human confirms track→player mapping |
| POST | `/identity/reject/{track_id}` | Human rejects AI suggestion |
| GET | `/identity/report` | Identity status report |

### Existing Endpoints (unchanged)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/analyze/full` | Full YOLO analysis (now includes match_intelligence) |
| GET | `/matches` | List matches for analysis linking |
| GET | `/analysis/match/{id}` | Get persisted analysis |
| GET | `/health` | Health check |

## Frontend

### Match Intelligence Dashboard

Route: `/match-intelligence`

File: `client/src/pages/MatchIntelligence.tsx`

Sections:
1. **Match Overview** — teams summary, event provenance, data quality
2. **Players** — player cards with physical/technical/tactical metrics, provenance tags
3. **Teams** — team scores with components, formulas, provenance
4. **Coach** — formation, substitutions, impact assessment
5. **Weekly Program** — story cards, weekly script, AI reconstructions

## Provenance System

Every metric, event, and score carries a provenance tag:

| Level | Description |
|-------|-------------|
| `verified` | Supported by reliable evidence |
| `derived` | Calculated from CV data |
| `heuristic` | Estimated by rules |
| `llm_interpretation` | Generated by language reasoning |
| `not_available` | Cannot be determined from current pipeline |

## Critical Rules

1. **Never fake data** — if a metric can't be measured, return `NOT_AVAILABLE`
2. **track_id ≠ player_id** — ByteTrack IDs are blob IDs, not real players
3. **No new Supabase tables** — use deployed `video_analyses.analysis_data` JSONB
4. **Provenance on everything** — every metric, event, score has provenance + confidence
5. **Counterfactuals labeled** — AI reconstructions are `SIMULATION / COUNTERFACTUAL`

## Testing

```bash
cd backend
set -a && source ../.env && source .env && set +a
export PILOT_MODE=disabled
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest tests/ -v
```

34 tests total (23 football intelligence + 11 pilot pipeline). All passing.

## Deployment

### Backend (Docker)

```bash
cd backend
docker-compose up -d
```

### Frontend (Vercel)

```bash
cd client
npm run build
# Deploy to Vercel with vercel.json configuration
```

### Environment Variables

```env
SUPABASE_URL=...
SUPABASE_ANON_KEY=...
SUPABASE_SERVICE_ROLE_KEY=...  # backend persistence only; never expose client-side
CORS_ORIGIN=https://ada2ai.com
PILOT_MODE=disabled  # or "closed" for production
VITE_YOLO_API_URL=https://api.ada2ai.com  # for frontend
```
