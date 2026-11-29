"""한 번만 쓰는 정리 도구 (2026-11-29, 원장님 지시: numbers/ → data/ 이름 변경, 옛 data/ 참조 없앰)
run.sh의 migrate가 폴더 이름을 바꾼 직후 한 번 실행하고, 이 파일은 같은 커밋에서 지움.
스크립트 안의 경로를 새 구조로 고친다(고칠 자리를 못 찾으면 멈춤 → run.sh가 이번 회차를 중단).
"""
import os, sys
S = os.path.dirname(os.path.abspath(__file__))
def ed(name, pairs):
    p = os.path.join(S, name); s = open(p, encoding='utf-8').read()
    for a, b in pairs:
        if a not in s: sys.exit(f'고칠 자리 없음: {name}: {a[:50]}')
        s = s.replace(a, b)
    open(p, 'w', encoding='utf-8').write(s)
ed('collect.py', [
("- 매일 정해진 시각에 공개 자료를 받아 data/ 아래에 저장하고 커밋한다.\n- 한 자료가 실패해도 나머지는 계속 받는다. 결과는 data/latest/status.json 에 기록.",
 "- 매일 정해진 시각에 공개 자료를 받아 작업 폴더(MD_WORK, 기본 /tmp/md_work — 커밋하지 않음)에 쓴다.\n  → run.sh가 numbers_ingest.py로 저장소 data/ CSV에 옮겨 쌓는다(2026-11-29부터. 예전 data/ 구조는 data_old/로 옮겨짐, 삭제 예정).\n- 한 자료가 실패해도 나머지는 계속 받는다. 결과는 작업 폴더 latest/status.json → data/_log/collect_py_status.csv."),
("LATEST = os.path.join(ROOT, 'data', 'latest')", "WORK = os.environ.get('MD_WORK') or '/tmp/md_work'   # 2026-11-29: 저장소 안에 쓰지 않음\nLATEST = os.path.join(WORK, 'latest')"),
("os.path.join(ROOT, 'data', 'history', STAMP)", "os.path.join(WORK, 'history', STAMP)"),
("(data/series/cnn_sub_scores.json, 날짜 = 미국 기준일)", "(작업 폴더 series/cnn_sub_scores.json → data/sentiment/cnn_sub_scores.csv, 날짜 = 미국 기준일)"),
("os.path.join(ROOT, 'data', 'series', 'cnn_sub_scores.json')", "os.path.join(WORK, 'series', 'cnn_sub_scores.json')"),
("(data/series/)", "(작업 폴더 series/ → data/sentiment/)"),
("SER = os.path.join(ROOT, 'data', 'series')", "SER = os.path.join(WORK, 'series')"),
])
ed('collect_breadth.py', [
("  + data/ref/n100_changes_extra.json 에 직접", "  + data/ref/n100_changes_extra.json(저장소, 2026-11-29부터 이 위치) 에 직접"),
("- 결과: data/series/n100_breadth.json (날짜별 1줄, 작음)", "- 결과: 작업 폴더(MD_WORK) series/n100_breadth.json → run.sh가 data/breadth/n100_breadth.csv로 옮김 (날짜별 1줄, 작음)"),
("  data/series/n100_breadth.json 이 없거나", "  작업 폴더의 n100_breadth.json(실행 처음에 data/breadth에서 되살림)이 없거나"),
("SERIES = os.path.join(ROOT, 'data', 'series')", "WORK = os.environ.get('MD_WORK') or '/tmp/md_work'   # 2026-11-29: 저장소 안에 쓰지 않음\nSERIES = os.path.join(WORK, 'series')"),
("REF = os.path.join(ROOT, 'data', 'ref'); os.makedirs(REF, exist_ok=True)", "REF = os.path.join(ROOT, 'data', 'ref')   # 손으로 적는 구성 종목 변경(저장소 data/ref/)"),
])
ed('numbers_common.py', [
('"""numbers/ 수치 저장소 공통 도구 (2026-11-29, 원장님 지시로 신설)', '"""data/ 수치 저장소 공통 도구 (2026-11-29, 원장님 지시로 신설 — 처음 이름 numbers/, 같은 날 data/로 바꿈)'),
("NUM = os.path.join(ROOT, 'numbers')", "NUM = os.path.join(ROOT, 'data')   # 수치 저장소(2026-11-29 numbers/ → data/ 이름 변경)"),
("→ numbers/daily/stocks/", "→ data/daily/stocks/"),
])
p = os.path.join(S, 'numbers_ingest.py'); s = open(p, encoding='utf-8').read()
a = s.index('"""'); b = s.index('"""', a + 3) + 3
s = s[:a] + '''"""수집 작업 폴더 → data/ CSV로 옮겨 쌓기 (2026-11-29 신설)
사용: python scripts/numbers_ingest.py --dir <작업 폴더>   — collect.py·collect_breadth.py가 방금 쓴 작업 폴더(latest/, series/)를 한 회차로 옮김
받은 시각(fetched_utc) = 그 회차 status.json의 run_utc. 같은 날짜 값이 회차마다 다르면(FRED 개정 등) 새 줄로 남음.
(처음 채울 때 쓰던 옛 data/ git 이력 옮기기 기능은 2026-11-29 옛 data/ 정리와 함께 없앰)
"""''' + s[b:]
a = s.index("def git(*a)"); s = s[:a] + '''if __name__ == '__main__':
    if '--dir' not in sys.argv: sys.exit('사용: numbers_ingest.py --dir <작업 폴더>')
    d = sys.argv[sys.argv.index('--dir') + 1]
    rd = lambda n: open(os.path.join(d, 'latest', n), encoding='utf-8').read() if os.path.exists(os.path.join(d, 'latest', n)) else None
    stt = rd('status.json'); fetched = STAMP
    if stt:
        ru = json.loads(stt).get('run_utc', '')
        if ru: fetched = ru[:19] + 'Z'
    r = ingest(rd, fetched)
    rs = lambda n: open(os.path.join(d, 'series', n), encoding='utf-8').read() if os.path.exists(os.path.join(d, 'series', n)) else None
    r.update(ingest_series(rs, fetched))
    print({k: v for k, v in r.items() if v != (0, 0)})
'''
old = '    """data/series/ (스스로 쌓아 온 시리즈) — 마지막 판을 옮김"""'
if old not in s: sys.exit('고칠 자리 없음: numbers_ingest.py docstring')
s = s.replace(old, '    """작업 폴더 series/ (지난 회차를 이어 쓴 시리즈) — 마지막 판을 옮김"""')
open(p, 'w', encoding='utf-8').write(s)
ed('numbers_to_work.py', [
('"""numbers/ → 수집 작업 폴더 되살리기 (2026-11-29, data/ 동결과 함께 신설)\ncollect.py·collect_breadth.py는 지난 회차 결과를 이어 쓰는 파일이 있음(예전엔 data/ 안에 있던 것):',
 '"""data/ → 수집 작업 폴더 되살리기 (2026-11-29 신설)\ncollect.py·collect_breadth.py는 지난 회차 결과를 이어 쓰는 파일이 있음:'),
("이 파일들을 numbers/ CSV에서 같은 모양으로 다시 만들어 작업 폴더(커밋하지 않음)에 둔다.\n→ data/는 손대지 않고(동결), 이어 쓰는 상태는 numbers/가 유일한 원본이 된다.",
 "이 파일들을 data/ CSV에서 같은 모양으로 다시 만들어 작업 폴더(커밋하지 않음)에 둔다 → 이어 쓰는 상태도 data/가 유일한 원본."),
])
ed('numbers_catalog.py', [
('"""numbers/_목록.csv', '"""data/_목록.csv'),
("('numbers 시세 수집 회차별 성공·실패', '자체'), '_log/collect_py_status.csv': ('기존 collect.py 회차별 성공·실패(옮김 포함)', '자체')",
 "('collect_numbers.py 시세 수집 회차별 성공·실패', '자체'), '_log/collect_py_status.csv': ('collect.py(CNN·FRED·Cboe·옵션 등) 회차별 성공·실패', '자체')"),
("('data/ → numbers/ 옮기기 대조표(2026-11-29)', '자체')", "('옛 data/ 자료를 이 저장소로 옮길 때의 대조표(2026-11-29, 기록용)', '자체')"),
])
p = os.path.join(S, 'collect_numbers.py'); s = open(p, encoding='utf-8').read()
if '"""numbers/ 시세 수집' not in s: sys.exit('고칠 자리 없음: collect_numbers.py')
s = s.replace('"""numbers/ 시세 수집', '"""data/ 시세 수집').replace('- numbers/', '- data/').replace(', numbers/intraday', ', data/intraday').replace(', numbers/daily/stocks/', ', data/daily/stocks/')
open(p, 'w', encoding='utf-8').write(s)
print('스크립트 경로 정리 완료')
