#!/usr/bin/env python3
"""Fetch, validate, cache and attach normalized external match data."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from football_intelligence.external_enrichment import enrich_from_fotmob

def main():
    p = argparse.ArgumentParser(); p.add_argument('--artifact', required=True); p.add_argument('--metadata', required=True); p.add_argument('--source-url', required=True); p.add_argument('--cache-dir', required=True); p.add_argument('--output', required=True); a = p.parse_args()
    artifact = json.loads(Path(a.artifact).read_text(encoding='utf-8')); metadata = json.loads(Path(a.metadata).read_text(encoding='utf-8'))
    normalized, cache = enrich_from_fotmob(a.source_url, metadata, a.cache_dir)
    artifact['external_enrichment'] = normalized; artifact['external_enrichment_status'] = {'status': 'verified', 'cache_file': str(cache) if cache else None, 'match_identity': normalized['match_identity']['validation']}
    Path(a.output).write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'output': a.output, 'cache': str(cache), 'teams': [normalized['match_identity']['home_team'], normalized['match_identity']['away_team']], 'player_rows': len(normalized['player_statistics']), 'events': len(normalized['events'])}, ensure_ascii=False))
if __name__ == '__main__': main()
