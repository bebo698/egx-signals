#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بيضيف سطر لـlog_tail في data/last_run.json — عشان مسار نشر الداتا يبان من غير لوج Actions."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
p = ROOT / 'data' / 'last_run.json'
line = ' '.join(sys.argv[1:]).strip()
if not line:
    sys.exit(0)
try:
    d = json.loads(p.read_text(encoding='utf-8'))
except Exception:
    d = {}
tail = list(d.get('log_tail') or [])
tail.append(line)
d['log_tail'] = tail[-30:]
p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
