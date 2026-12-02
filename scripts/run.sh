#!/usr/bin/env bash
# GitHub Actions가 실행하는 본체 — 설치 → 수집 → 저장소에 올리기
# 2026-11-29 저장소 정리(원장님 지시): 수치 저장소 이름 numbers/ → data/. 예전 data/(2026-11-28 17:27Z 회차까지의 옛 구조)는 data_old/로 옮김 — 삭제 예정, 어떤 코드도 읽지 않음.
#   collect.py·collect_breadth.py는 커밋하지 않는 작업 폴더(MD_WORK)에 씀 → numbers_ingest.py가 data/ CSV로 옮김 → data/만 커밋.
#   지난 회차를 이어 쓰는 파일(CNN 세부 모음·풋/콜 과거·시장 폭·옵션 직전 값)은 실행 처음에 data/에서 되살림(numbers_to_work.py).
# 2026-12-02 수집 요청(신호) 방식: Claude 예약 작업이 scripts/_trigger/request.json 을 올리면(push) 바로 이 실행이 시작됨.
#   요청 번호는 data/_log/runs.csv(회차마다 한 줄: 계기·요청 번호·시작·끝·실패)에 남고, Claude 쪽 claude/수집요청.py 가 그 줄을 보고 끝났는지 압니다.
# 2026-12-02 뉴스 취합 1단계: collect_news.py(기사·공시 → data/news/) + news_spikes.py(가격 급변). Finnhub 키는 워크플로 env에 FINNHUB_API_KEY 가 있어야 쓰임
# 모든 출력은 data/_log/run_log.txt 에도 남김(Claude가 실행 기록 화면 없이도 원인을 볼 수 있게)
set -u
export MD_WORK=/tmp/md_work

git config user.name "market-data-bot"
git config user.email "actions@users.noreply.github.com"

START_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)
EVENT=${GITHUB_EVENT_NAME:-local}
REQ_ID=""; REQ_UTC=""
if [ -f scripts/_trigger/request.json ]; then
  read -r REQ_ID REQ_UTC < <(python - <<'PY'
import json
try:
    r = json.load(open('scripts/_trigger/request.json'))
    print(r.get('id', ''), r.get('requested_utc', ''))
except Exception:
    print('', '')
PY
)
  # 이미 처리한 요청 번호면(같은 요청 파일이 남아 있는 다른 계기의 실행) 비움
  if [ -n "$REQ_ID" ] && [ -f data/_log/runs.csv ] && grep -q ",$REQ_ID," data/_log/runs.csv; then REQ_ID=""; REQ_UTC=""; fi
fi
[ "$EVENT" = "schedule" ] && { REQ_ID=""; REQ_UTC=""; }      # 정기 예약 실행은 요청 처리로 치지 않음
echo "계기 $EVENT · 요청 ${REQ_ID:-없음} (요청 시각 ${REQ_UTC:-—}) · 시작 $START_UTC"
rm -rf "$MD_WORK" && mkdir -p "$MD_WORK/latest" "$MD_WORK/series" data/_log
LOG=data/_log/run_log.txt
{
  echo "=== run $(date -u +%Y-%m-%dT%H:%M:%SZ) · 계기 $EVENT · 요청 ${REQ_ID:-없음} · commit $(git rev-parse --short HEAD) · python $(python --version 2>&1)"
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
  echo "--- collect_news.py (뉴스: 야후·마켓워치·연준·SEC·Finnhub → data/news/)"
  python scripts/collect_news.py 2>&1 | tail -40
  echo "collect_news exit=${PIPESTATUS[0]}"
  echo "--- news_spikes.py (나스닥100 선물 5분 급변 탐지 → data/news/spikes.csv)"
  python scripts/news_spikes.py 2>&1 | tail -20
  echo "news_spikes exit=${PIPESTATUS[0]}"
  echo "--- news_reactions.py (사건·급변별 선물 반응 5·30·60분, 마감 유지 비율 → data/news/reactions.csv)"
  python scripts/news_reactions.py 2>&1 | grep -v '^주의: 거래일 목록 범위' | tail -15
  echo "news_reactions exit=${PIPESTATUS[0]}"
  python scripts/numbers_catalog.py 2>&1 | tail -5
} > /tmp/run_log.txt 2>&1
cat /tmp/run_log.txt
END_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)
FAILS=$(grep -E "exit=[1-9]" /tmp/run_log.txt | tr '\n' ' ' | sed 's/,/;/g')
# 자료 하나하나의 실패 → data/_log/alerts.csv (연속 횟수 포함). runs.csv 의 fail 칸에는 단계 실패 + '자료실패 N건'
ITEMFAIL=$(python scripts/run_alerts.py "$START_UTC" "$REQ_ID" "$FAILS" 2>>/tmp/run_log.txt) || ITEMFAIL="알림 정리 실패"
FAILS=$(echo "$FAILS $ITEMFAIL" | sed 's/,/;/g; s/^ *//; s/ *$//')
[ -f data/_log/runs.csv ] || echo "run_start_utc,event,request_id,request_utc,run_end_utc,fail" > data/_log/runs.csv
echo "$START_UTC,$EVENT,$REQ_ID,$REQ_UTC,$END_UTC,$FAILS" >> data/_log/runs.csv

# 수집 결과를 임시로 옮겨 두고, 저장소 최신 상태 위에 다시 얹어서 올림 (실행 중 저장소가 바뀌어도 충돌 없음)
rm -rf /tmp/newdata && cp -r data /tmp/newdata
for i in 1 2 3; do
  git fetch -q origin main && git reset -q --hard origin/main
  rm -rf data && cp -r /tmp/newdata data
  cp /tmp/run_log.txt "$LOG"
  echo "--- push try $i $(date -u +%H:%M:%SZ)" >> "$LOG"
  # 올리기 직전 차단(2026-11-26): 비밀 키 값이 data/ 어디에든 있으면 가리고, 그래도 남으면 이번 회차는 올리지 않음
  if ! python scripts/secret_guard.py data; then echo "키 값 발견 — 올리기 중단"; exit 1; fi
  git add -A data
  if git diff --cached --quiet; then echo "바뀜 자료 없음"; exit 0; fi
  git commit -q -m "data $(date -u +%Y-%m-%dT%H:%MZ)${REQ_ID:+ · 요청 $REQ_ID}"
  if git push -q origin HEAD:main; then echo "저장 완료"; exit 0; fi
  sleep 15
done
echo "저장 실패"; exit 1
