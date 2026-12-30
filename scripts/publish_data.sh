#!/usr/bin/env bash
# نشر الداتا: ريبو الداتا العام أولاً، ولو فشل → commit على ريبو الموقع بحد أقصى
# (daily: مرة كل رن · intraday: ٣ نقاط تفتيش) عشان السايت ما يبقى على أرقام قديمة بصمت.
set -uo pipefail

note() { python3 scripts/note_publish_path.py "$*" >/dev/null 2>&1 || true; echo "$*"; }

MODE="${MODE:-unknown}"
FILES="live.json last_run.json signal.json history.json review_v7.json spike_research.json spike_candidates.json lessons.json card_rows.json corporate_events.json"

repo_ok=0
if [ -n "${DATA_REPO_TOKEN:-}" ]; then
  rm -rf /tmp/datarepo
  if git clone "https://x-access-token:${DATA_REPO_TOKEN}@github.com/bebo698/egx-signals-data.git" /tmp/datarepo 2>&1 | tail -2; then
    mkdir -p /tmp/datarepo/lessons
    for f in $FILES; do
      [ -f "data/$f" ] && [ "$f" != "last_run.json" ] && cp "data/$f" "/tmp/datarepo/$f"
    done
    if [ -d data/lessons ]; then cp data/lessons/*.png /tmp/datarepo/lessons/ 2>/dev/null || true; fi
    # prebreak_candidates.json بيتدمج جوه spike_candidates.json كمفتاح prebreak — ملف واحد مش ملفين
    if [ -f data/prebreak_candidates.json ] && [ -f /tmp/datarepo/spike_candidates.json ]; then
      python3 - <<'PYMERGE'
import json
sc = json.load(open('/tmp/datarepo/spike_candidates.json', encoding='utf-8'))
pb = json.load(open('data/prebreak_candidates.json', encoding='utf-8'))
sc['prebreak'] = pb
json.dump(sc, open('/tmp/datarepo/spike_candidates.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('merged prebreak into spike_candidates.json')
PYMERGE
    fi
    note "DATA PATH: data-repo (محاولة النشر)"
    cp data/last_run.json /tmp/datarepo/last_run.json 2>/dev/null || true
    (
      cd /tmp/datarepo
      git checkout -q -B main
      git config user.name "bebo698"
      git config user.email "bebo698@users.noreply.github.com"
      git add -A
      git diff --cached --quiet && exit 0
      git commit -q -m "data: $(date -u +%Y-%m-%dT%H:%MZ)"
      git push -q origin HEAD:main
    ) && repo_ok=1
  fi
else
  note "DATA PATH: data-repo (مفيش DATA_REPO_TOKEN)"
fi

if [ "$repo_ok" = "1" ]; then
  note "DATA PATH: data-repo OK"
  exit 0
fi

allow=0
today_cairo=$(TZ=Africa/Cairo date +%F)
last_data_day=$(TZ=Africa/Cairo git log -1 --format=%cd --date=format-local:%F -- data/signal.json 2>/dev/null || echo "")
if [ "$MODE" = "daily" ]; then
  # مرة واحدة في اليوم: أول رن daily بعد الإغلاق اللي لسه داتا النهاردة مش متعمله commit
  if [ "$last_data_day" != "$today_cairo" ]; then allow=1; fi
elif [ "$MODE" = "intraday" ]; then
  hhmm=$(TZ=Africa/Cairo date +%H%M)
  case "$hhmm" in
    10[0-1][0-9]|12[0-1][0-9]|14[2-4][0-9]) allow=1 ;;
  esac
fi

if [ "$allow" != "1" ]; then
  note "DATA PATH: skipped (throttled · mode=$MODE)"
  exit 0
fi

note "DATA PATH: app-repo-fallback (الريبو العام فشل · mode=$MODE)"
git add data/
if git diff --cached --quiet; then
  note "DATA PATH: app-repo-fallback (مفيش تغيير)"
  exit 0
fi
git config user.name "bebo698"
git config user.email "bebo698@users.noreply.github.com"
git commit -q -m "signal: $(date -u +%Y-%m-%dT%H:%MZ) [data-fallback]"
if git push -q origin HEAD:main; then
  note "DATA PATH: app-repo-fallback OK $(git rev-parse --short HEAD)"
else
  note "DATA PATH: app-repo-fallback FAILED"
  exit 1
fi
