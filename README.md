# market-data

매일 공개 시장 자료를 자동으로 모아 **`numbers/`**에 CSV로 저장합니다(2026-11-29부터).
개인 정보·계좌 정보는 넣지 않습니다(공개 시장 자료만).

- 실행: GitHub Actions `collect-market-data` (한국 06:35, 20:35 · 평일) — Actions 탭에서 "Run workflow"로 바로 실행 가능
- 결과 점검: `numbers/_log/collect_py_status.csv`·`numbers/_log/status.csv`(ok = 받은 자료, fail = 실패와 이유), 실행 출력 `numbers/_log/run_log.txt`
- 비밀값: `FRED_API_KEY` (Settings → Secrets and variables → Actions)

## numbers/ (2026-11-29 신설 — 앞으로 쓰는 곳)
- 모든 수치를 CSV로 한곳에 모음. 안내판: `numbers/_목록.csv`, 설명: `numbers/README.md`
- **`data/`는 동결된 백업**(2026-11-28 17:27Z 회차까지, 2026-11-29 동결) — 갱신하지 않음, 읽지 말 것
