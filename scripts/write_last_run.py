#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بيكتب data/last_run.json — حالة آخر تشغيل + آخر ٢٥ سطر من اللوج.

    python3 scripts/write_last_run.py
"""
import datetime
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

log = ''
try:
    log = pathlib.Path('/tmp/run.log').read_text(encoding='utf-8', errors='ignore')[-2500:]
except Exception:
    pass

publish_lines = []
try:
    publish_lines = pathlib.Path('/tmp/publish_status.txt').read_text(encoding='utf-8').splitlines()
except Exception:
    pass

out = dict(
    event=os.environ.get('EVENT_NAME'),
    mode=os.environ.get('MODE'),
    engine_outcome=os.environ.get('ENGINE_OUTCOME'),
    run_id=os.environ.get('RUN_ID'),
    sha=(os.environ.get('SHA') or '')[:7],
    finished_utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    log_tail=(log.strip().splitlines()[-25:] + publish_lines)[-30:],
)

p = ROOT / 'data' / 'last_run.json'
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print('wrote', p)
