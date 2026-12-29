#!/usr/bin/env bash
# نشر الداتا: ريبو الداتا العام أولاً، ولو فشل → commit على ريبو الموقع بحد أقصى
# (daily: مرة كل رن · intraday: ٣ نقاط تفتيش بس) عشان السايت ما يبقاش على أرقام قديمة بصمت.
set -uo pipefail

STATUS=/tmp/publish_status.txt
: > "$STATUS"
say() { echo "$*" | tee -a "$STATUS"; }

MODE="${MODE:-unknown}"
say "DATA PATH: start mode=$MODE $(date -u +%Y-%m-%dT%H:%MZ)"

repo_ok=0
if [ -n "${DATA_REPO_TOKEN:-}" ]; then
  rm -rf /tmp/datarepo
  if git clone "https://x-access-token:${DATA_REPO_TOKEN}@github.com/bebo698/egx-signals-data.git" /tmp/datarepo 2>&1 | tail -2; then
    mkdir -p /tmp/datarepo/lessons
    for f in live.json last_run.json signal.json history.json review_v7.json spike_research.json spike_candidates.json lessons.json; do
      [ -f "data/$f" ] && cp "data/$f" "/tmp/datarepo/$f"
    done
    if [ -d data/lessons ]; then cp data/lessons/*.png /tmp/datarepo/lessons/ 2>/dev/null || true; fi
    (
      cd /tmp/datarepo
      git checkout -q -B main
      git config user.name "bebo698"
      git config user.email "bebo698@users.noreply.github.com"
      git add -A
      if git diff --cached --quiet; then
        say "DATA PATH: data-repo (مفيش تغيير)"
        exit 0
      fi
      git commit -q -m "data: $(date -u +%Y-%m-%dT%H:%MZ)"
      git push -q origin HEAD:main
    ) && repo_ok=1
  fi
else
  say "DATA PATH: data-repo (مفيش DATA_REPO_TOKEN)"
fi

if [ "$repo_ok" = "1" ]; then
  say "DATA PATH: data-repo OK"
  exit 0
fi

# ---------- fallback: commit على ريبو الموقع، بحد أقصى ----------
allow=0
if [ "$MODE" = "daily" ]; then
  allow=1
elif [ "$MODE" = "intraday" ]; then
  hhmm=$(TZ=Africa/Cairo date +%H%M)
  case "$hhmm" in
    100[0-9]|101[0-9]|120[0-9]|121[0-9]|142[0-9]|143[0-9]) allow=1 ;;
  esac
  say "DATA PATH: intraday checkpoint check $hhmm → allow=$allow"
fi

if [ "$allow" != "1" ]; then
  say "DATA PATH: skipped (throttled — مفيش commit على ريبو الموقع في الفاير ده)"
  exit 0
fi

git add data/
if git diff --cached --quiet; then
  say "DATA PATH: app-repo (مفيش تغيير)"
  exit 0
fi
git config user.name "bebo698"
git config user.email "bebo698@users.noreply.github.com"
git commit -q -m "signal: $(date -u +%Y-%m-%dT%H:%MZ) [data-fallback]"
if git push -q origin HEAD:main; then
  say "DATA PATH: app-repo-fallback OK $(git rev-parse --short HEAD)"
else
  say "DATA PATH: app-repo-fallback FAILED"
  exit 1
fi
