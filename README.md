# market-data

매일 공개 시장 자료를 자동으로 모아 **`data/`**에 CSV로 저장합니다.
개인 정보·계좌 정보는 넣지 않습니다(공개 시장 자료만).

- 실행: GitHub Actions `collect-market-data` (한국 06:35, 20:35 · 평일) — Actions 탭에서 "Run workflow"로 바로 실행 가능
- 안내판: `data/_목록.csv`(어떤 파일에 무엇이 있는지), 설명: `data/README.md`
- 결과 점검: `data/_log/collect_py_status.csv`·`data/_log/status.csv`(ok = 받은 자료, fail = 실패와 이유), 실행 출력 `data/_log/run_log.txt`
- 비밀값: `FRED_API_KEY` (Settings → Secrets and variables → Actions)

## 폴더 이름 정리 (2026-11-29)
- 수치 저장소는 처음 `numbers/`로 만들었다가 같은 날 `data/`로 이름을 바꿨습니다.
- 그 전의 옛 수집 구조(latest/·history/·series/)는 `data_old/`로 옮겼습니다. **삭제 예정이며 어떤 코드도 읽지 않습니다.**
