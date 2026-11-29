#!/usr/bin/env bash
# GitHub Actions가 실행하는 본체 — 설치 → 수집 → 저장소에 올리기
# 2026-11-29 저장소 정리(원장님 지시): 수치 저장소 이름 numbers/ → data/. 예전 data/(2026-11-28 17:27Z 회차까지의 옛 구조)는 data_old/로 옮김 — 삭제 예정, 어떤 코드도 읽지 않음.
#   collect.py·collect_breadth.py는 커밋하지 않는 작업 폴더(MD_WORK)에 씀 → numbers_ingest.py가 data/ CSV로 옮김 → data/만 커밋.
#   지난 회차를 이어 쓰는 파일(CNN 세부 모음·풋/콜 과거·시장 폭·옵션 직전 값)은 실행 처음에 data/에서 되살림(numbers_to_work.py).
# 모든 출력은 data/_log/run_log.txt 에도 남김(Claude가 실행 기록 화면 없이도 원인을 볼 수 있게)
set -u
export MD_WORK=/tmp/md_work

# 이름 정리(한 번만 일어남): 옛 data/ → data_old/, numbers/ → data/, 옛 구조에만 쓰던 스크립트 삭제
migrate() {
  if [ -d numbers ] && [ ! -e data_old ]; then
    python scripts/_rename_20261129.py || return 1                  # 스크립트 안 경로를 새 구조로(못 고치면 중단)
    git mv data data_old && git mv numbers data || return 1
    git rm -q --ignore-unmatch scripts/collect_long.py scripts/numbers_check.py scripts/numbers_manual_seed.py
    git rm -q --cached scripts/_rename_20261129.py; rm -f scripts/_rename_20261129.py
    git add -u scripts                                              # 고친·지운 스크립트만(실행 중 생긴 __pycache__ 제외)
    printf '%s\n' '# data_old/ — 삭제 예정' '' '2026-11-28 17:27Z 회차까지의 옛 수집 구조(latest/·history/·series/)입니다.' \
      '내용은 모두 data/(옛 이름 numbers/)로 옮겨 대조를 마쳤습니다(data/_log/migration_check.csv).' \
      '어떤 코드·보고서도 이 폴더를 읽지 않습니다. 원장님 결정에 따라 나중에 통째로 지웁니다.' > data_old/README.md
    git add data_old/README.md
    echo "이름 정리: data → data_old, numbers → data"
  fi
}
git config user.name "market-data-bot"
git config user.email "actions@users.noreply.github.com"
migrate || { echo "이름 정리 실패 — 이번 회차 중단"; exit 1; }

rm -rf "$MD_WORK" && mkdir -p "$MD_WORK/latest" "$MD_WORK/series" data/_log
LOG=data/_log/run_log.txt
{
  echo "=== run $(date -u +%Y-%m-%dT%H:%M:%SZ) · commit $(git rev-parse --short HEAD) · python $(python --version 2>&1)"
  echo "--- pip install"
  pip install --quiet --disable-pip-version-check requests pandas lxml yfinance 2>&1 | tail -20
  echo "pip exit=${PIPESTATUS[0]}"
  echo "--- numbers_to_work.py (이어 쓰는 파일을 data/에서 되살림)"
  python scripts/numbers_to_work.py "$MD_WORK" 2>&1 | tail -5
  echo "--- collect.py (작업 폴더에 씀)"
  python scripts/collect.py 2>&1 | tail -80
  echo "collect exit=${PIPESTATUS[0]}"
  echo "--- collect_breadth.py (나스닥100 시장 폭)"
  python scripts/collect_breadth.py 2>&1 | tail -20
  echo "collect_breadth exit=${PIPESTATUS[0]}"
  echo "--- numbers_ingest.py (작업 폴더 → data/ CSV)"
  python scripts/numbers_ingest.py --dir "$MD_WORK" 2>&1 | tail -20
  echo "numbers_ingest exit=${PIPESTATUS[0]}"
  echo "--- collect_numbers.py (일봉 OHLCV·분봉 1/5/60분)"
  python scripts/collect_numbers.py 2>&1 | tail -120
  echo "collect_numbers exit=${PIPESTATUS[0]}"
  python scripts/numbers_catalog.py 2>&1 | tail -5
} > /tmp/run_log.txt 2>&1
cat /tmp/run_log.txt

# 수집 결과를 임시로 옮겨 두고, 저장소 최신 상태 위에 다시 얹어서 올림 (실행 중 저장소가 바뀌어도 충돌 없음)
rm -rf /tmp/newdata && cp -r data /tmp/newdata
for i in 1 2 3; do
  git fetch -q origin main && git reset -q --hard origin/main
  migrate || { echo "이름 정리 실패 — 올리기 중단"; exit 1; }   # 아직 이름 정리 전 저장소면 여기서도 똑같이
  rm -rf data && cp -r /tmp/newdata data
  cp /tmp/run_log.txt "$LOG"
  echo "--- push try $i $(date -u +%H:%M:%SZ)" >> "$LOG"
  # 올리기 직전 차단(2026-11-26): 비밀 키 값이 data/ 어디에든 있으면 가리고, 그래도 남으면 이번 회차는 올리지 않음
  if ! python scripts/secret_guard.py data; then echo "키 값 발견 — 올리기 중단"; exit 1; fi
  git add -A data
  if git diff --cached --quiet; then echo "바뀜 자료 없음"; exit 0; fi
  git commit -q -m "data $(date -u +%Y-%m-%dT%H:%MZ)"
  if git push -q origin HEAD:main; then echo "저장 완료"; exit 0; fi
  sleep 15
done
echo "저장 실패"; exit 1
