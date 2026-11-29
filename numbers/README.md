# numbers/ — 수치 저장소 (2026-11-29 신설)

시장 숫자를 한곳에 모으는 곳입니다. **어디에 무엇이 있는지는 `_목록.csv` 한 장으로 확인**합니다.

## 원칙
- 한 수치 = 한 파일(CSV). 시각은 모두 UTC
- 덧붙이기만 합니다. 같은 날짜 값이 나중에 달라지면(예: FRED 개정, NFCI) 옛 줄을 지우지 않고 `fetched_utc`가 다른 새 줄을 더합니다
  → 쓸 때는 날짜별 **마지막 줄**이 최신 값, 옛 줄은 "그때 알 수 있었던 값"
- 이동평균·RSI 같은 계산값은 저장하지 않습니다(원자료만). 옵션 감마처럼 다시 만들 수 없는 자체 계산값은 저장
- 일봉은 받을 수 있는 가장 오래된 날부터 저장, 연구·검증에는 1990년 이후만 사용(원장님 결정)

## 폴더
| 폴더 | 내용 |
|---|---|
| daily/ | 지수·ETF·변동성·금리·아시아/유럽·선물·원자재·환율 일봉 OHLCV (date = 거래소 현지 날짜) |
| daily/stocks/ | 나스닥100 상위 15 + 관심 종목 일봉 |
| daily/_events/ | 배당·액면분할 (종가는 분할 반영, 배당 미반영) |
| intraday/1m/<이름>/<UTC날짜>.csv | 1분봉 — 야후 보관 약 30일이라 매 수집 30일 전체 확인 |
| intraday/5m/<이름>/<YYYY-MM>.csv | 5분봉(약 60일 보관) |
| intraday/60m/<이름>/<YYYY>.csv | 60분봉(약 2년 보관) |
| macro/fred/ | FRED 시리즈별 |
| macro/ | 재무부 국채 공식 수익률, 역레포 |
| sentiment/ | CNN 공포탐욕, Cboe 풋/콜, VIX 선물 |
| options/ | QQQ·SPY 옵션 자체 계산(수집 회차별) |
| breadth/ | 나스닥100 시장 폭 |
| manual/ | 예전에 손으로 적던 기록(ISM, 감마 플립, FOMC 확률 등) |
| ref/ | 손으로 적는 참고 파일(나스닥100 구성 종목 변경 n100_changes_extra.json — 필요할 때만) |
| _log/ | 수집 기록, 실행 출력(run_log.txt), data/ → numbers/ 대조표 |

## 수집
- GitHub Actions `collect-market-data`(한국 평일 06:35, 20:35)가 `scripts/run.sh`에서 이 순서로 갱신
  1. `numbers_to_work.py` — 지난 회차를 이어 쓰는 파일(CNN 세부 모음·풋/콜 과거·시장 폭·옵션 직전 값)을 numbers/에서 되살려 작업 폴더(/tmp, 커밋 안 함)에 둠
  2. `collect.py`(FRED·CNN·Cboe·재무부·역레포·옵션)·`collect_breadth.py`(시장 폭) — 실행하는 동안만 data/ 자리에 작업 폴더를 끼워 거기에 씀(진짜 data/는 손대지 않음)
  3. `numbers_ingest.py --dir 작업 폴더` — numbers/ CSV로 옮겨 쌓음
  4. `collect_numbers.py`(일봉·분봉) → `numbers_catalog.py`(안내판)
- 실행 기록: `_log/run_log.txt`(설치·수집·저장 단계 출력), `_log/collect_py_status.csv`, `_log/status.csv`
- 처음 채우기(이미 끝남): `python scripts/collect_numbers.py --backfill`, `python scripts/numbers_ingest.py --from-git-history`

## data/ 폴더와의 관계
- **data/는 2026-11-29부터 동결된 백업입니다**(마지막 수집 회차 2026-11-28 17:27Z, 커밋 dc04ed4). 더 이상 갱신하지 않으며 지우지도 않습니다
- 그 시점까지의 data/ 내용은 모두 numbers/로 옮겨 대조를 마쳤습니다(`_log/migration_check.csv`)
