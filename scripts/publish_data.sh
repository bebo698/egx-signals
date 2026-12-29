#!/usr/bin/env bash
# نشر الداتا على ريبو الداتا العام. بيتنادى من الوركفلو بعد كتابة last_run.json.
set -euo pipefail

echo "== publish $(date -u +%Y-%m-%dT%H:%MZ)"
if [ -z "${DATA_REPO_TOKEN:-}" ]; then echo "FAIL: مفيش DATA_REPO_TOKEN"; exit 1; fi
echo "طول التوكن: ${#DATA_REPO_TOKEN}"

rm -rf /tmp/datarepo
git clone "https://x-access-token:${DATA_REPO_TOKEN}@github.com/bebo698/egx-signals-data.git" /tmp/datarepo
cd /tmp/datarepo
git checkout -q -B main

mkdir -p lessons
for f in live.json last_run.json signal.json history.json review_v7.json spike_research.json spike_candidates.json lessons.json; do
  if [ -f "${OLDPWD}/data/$f" ]; then cp "${OLDPWD}/data/$f" "$f"; fi
done
if [ -d "${OLDPWD}/data/lessons" ]; then cp "${OLDPWD}"/data/lessons/*.png lessons/ 2>/dev/null || true; fi

git config user.name "bebo698"
git config user.email "bebo698@users.noreply.github.com"
git add -A
if git diff --cached --quiet; then
  echo "الداتا زي ما هي — مفيش نشر"
  exit 0
fi
git commit -q -m "data: $(date -u +%Y-%m-%dT%H:%MZ)"
git push origin HEAD:main
echo "OK: الداتا اتنشرت"
