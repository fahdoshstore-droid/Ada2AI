import os, sys
backend = "/Users/fahadalmuhanna/Ada2AI/backend"
os.chdir(backend)
sys.path.insert(0, backend)
os.environ.setdefault("PILOT_MODE", "disabled")
os.environ.setdefault("ADA2AI_LOCAL_ARTIFACT_DIR", "/Users/fahadalmuhanna/Ada2AI/reports/match-analysis/local-artifacts")
import uvicorn
uvicorn.run("main:app", host="127.0.0.1", port=8001)
