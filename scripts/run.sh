#!/usr/bin/env bash
# GitHub Actions가 실행하는 본체 — 설치 → 수집 → 저장소에 올리기
# 2026-11-29 data/ 동결: 수집 결과는 numbers/에만 올림. data/는 2026-11-28 17:27Z 회차(커밋 dc04ed4) 그대로 두는 백업.
#   collect.py·collect_breadth.py는 코드 그대로 'data/'에 쓰지만, 실행하는 동안만 data/를 작업 폴더(WORK, 커밋 안 함)로 바꿔 끼움
#   → 진짜 data/는 옆에 비켜 두었다가 수집이 끝나면 그대로 되돌림 → numbers_ingest.py가 작업 폴더 내용을 numbers/ CSV로 옮김.
#   지난 회차를 이어 쓰는 파일(CNN 세부 모음·풋/콜 과거·시장 폭·옵션 직전 값)은 실행 처음에 numbers/에서 되살림(numbers_to_work.py).
# 모든 출력은 numbers/_log/run_log.txt 에도 남김(Claude가 실행 기록 화면 없이도 원인을 볼 수 있게)
set -u
WORK=/tmp/md_work
rm -rf "$WORK" /tmp/data_frozen && mkdir -p "$WORK/latest" "$WORK/series" "$WORK/ref" numbers/_log
[ -d numbers/ref ] && cp -r numbers/ref/. "$WORK/ref/" 2>/dev/null   # 손으로 적는 나스닥100 구성 종목 변경(n100_changes_extra.json)
mv data /tmp/data_frozen && ln -s "$WORK" data                       # 수집하는 동안만 data/ = 작업 폴더
LOG=numbers/_log/run_log.txt
{
  echo "=== run $(date -u +%Y-%m-%dT%H:%M:%SZ) · commit $(git rev-parse --short HEAD) · python $(python --version 2>&1)"
  echo "--- pip install"
  pip install --quiet --disable-pip-version-check requests pandas lxml yfinance 2>&1 | tail -20
  echo "pip exit=${PIPESTATUS[0]}"
  echo "--- numbers_to_work.py (이어 쓰는 파일을 numbers/에서 되살림)"
  python scripts/numbers_to_work.py "$WORK" 2>&1 | tail -5
  echo "--- collect.py (작업 폴더에 씀)"
  python scripts/collect.py 2>&1 | tail -80
  echo "collect exit=${PIPESTATUS[0]}"
  echo "--- collect_breadth.py (나스닥100 시장 폭)"
  python scripts/collect_breadth.py 2>&1 | tail -20
  echo "collect_breadth exit=${PIPESTATUS[0]}"
  # collect_long.py(1990~ 장기 일봉 yahoo_long.json)는 2026-11-29부터 쓰지 않음 — numbers/daily/가 가장 오래된 날부터 같은 자료를 가짐
  echo "--- numbers_ingest.py (작업 폴더 → numbers/ CSV)"
  python scripts/numbers_ingest.py --dir "$WORK" 2>&1 | tail -20
  echo "numbers_ingest exit=${PIPESTATUS[0]}"
  echo "--- collect_numbers.py (일봉 OHLCV·분봉 1/5/60분)"
  python scripts/collect_numbers.py 2>&1 | tail -120
  echo "collect_numbers exit=${PIPESTATUS[0]}"
  python scripts/numbers_catalog.py 2>&1 | tail -5
} > /tmp/run_log.txt 2>&1
rm -f data && mv /tmp/data_frozen data                               # 진짜 data/(동결 백업) 되돌림 — 내용은 그대로
cat /tmp/run_log.txt

# 수집 결과를 임시로 옮겨 두고, 저장소 최신 상태 위에 다시 얹어서 올림 (실행 중 저장소가 바뀌어도 충돌 없음)
git config user.name "market-data-bot"
git config user.email "actions@users.noreply.github.com"
rm -rf /tmp/newnum && cp -r numbers /tmp/newnum
for i in 1 2 3; do
  git fetch -q origin main && git reset -q --hard origin/main
  rm -rf numbers && cp -r /tmp/newnum numbers
  cp /tmp/run_log.txt "$LOG"
  echo "--- push try $i $(date -u +%H:%M:%SZ)" >> "$LOG"
  # 올리기 직전 차단(2026-11-26): 비밀 키 값이 numbers/ 어디에든 있으면 가리고, 그래도 남으면 이번 회차는 올리지 않음
  if ! python scripts/secret_guard.py numbers; then echo "키 값 발견(numbers) — 올리기 중단"; exit 1; fi
  git add -A numbers                 # data/는 올리지 않음(동결)
  if git diff --cached --quiet; then echo "바뀜 자료 없음"; exit 0; fi
  git commit -q -m "numbers $(date -u +%Y-%m-%dT%H:%MZ)"
  if git push -q origin HEAD:main; then echo "저장 완료"; exit 0; fi
  sleep 15
done
echo "저장 실패"; exit 1
