"""
Supabase Client for Ada2AI Backend — NO hardcoded credentials.
"""
import os
from supabase import create_client

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
# Backend writes require the service role in the deployed RLS-protected
# project. Keep anon-key fallback for local/read-only environments.
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "") or os.getenv("SUPABASE_ANON_KEY", "")
USING_SERVICE_ROLE = bool(os.getenv("SUPABASE_SERVICE_ROLE_KEY", ""))

if not SUPABASE_URL or not SUPABASE_KEY:
    print("[Supabase] WARNING: SUPABASE_URL or SUPABASE_ANON_KEY not set. Client disabled.")
    supabase = None
else:
    try:
        supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
        mode = "service role/write" if USING_SERVICE_ROLE else "anon/read-only"
        print(f"[Supabase] Connected to {SUPABASE_URL} ({mode})")
    except Exception as e:
        print(f"[Supabase] Connection failed: {e}")
        supabase = None
