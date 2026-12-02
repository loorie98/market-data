# run_alerts.py — 이번 회차에 못 받은 자료를 하나하나 모아 data/_log/alerts.csv 에 남김 (2026-12-02 원장님 지시)
# 목적: 단계 전체는 끝났어도 그 안의 자료 하나가 빠지면(예: 2026-12-01 재무부 주소 바뀜 → 404) Claude가 바로 알아채 주소·형식을 고치게 함.
# 같은 자료가 직전 회차에도 실패였으면 연속 횟수를 늘림 → 2회 이상이면 '주소·형식 바뀜 의심(고쳐야 함)', 1회면 '일시 오류일 수 있음'.
# 사용(run.sh 안에서, runs.csv 에 이번 줄을 쓰기 전에): python scripts/run_alerts.py <이번 시작 UTC> <요청 번호> <단계 실패 문자열>
# 출력(표준 출력): 이번 회차 실패 건수 한 줄(run.sh 가 runs.csv 의 fail 칸에 붙임)
import sys, os, csv, json
START, REQ, STEPFAIL = (sys.argv[1:] + ['', '', ''])[:3]
LOG = 'data/_log'
COLS = ['run_start_utc', 'request_id', 'level', 'source', 'item', 'error', 'consecutive', 'where']
# level: fail = 못 받음(고쳐야 할 수 있음) / info = 출처 사정으로 이번 회차 값 없음, 정상적으로 생김(예: 미국 새벽 야후 옵션 미결제약정 0) — 2026-12-02
WHERE = {   # 고칠 곳 안내
    'yahoo_daily': 'scripts/collect.py yahoo_daily()', 'cnn_fear_greed': 'scripts/collect.py cnn()', 'fred': 'scripts/collect.py fred()',
    'treasury_par_yield': 'scripts/collect.py treasury()', 'cboe_vx_settlement': 'scripts/collect.py cboe_vx()', 'cboe_putcall': 'scripts/collect.py cboe_pc()',
    'nyfed_rrp': 'scripts/collect.py rrp()', 'options_qqq_spy': 'scripts/collect.py options()', 'backfill_cboe_putcall': 'scripts/collect.py backfill_pc()',
    'backfill_vx_front': 'scripts/collect.py backfill_vx()', 'yahoo_numbers': 'scripts/collect_numbers.py',
    'news_yahoo': 'scripts/collect_news.py yahoo()', 'news_marketwatch': 'scripts/collect_news.py rss()', 'news_fed': 'scripts/collect_news.py rss()',
    'news_finnhub': 'scripts/collect_news.py finnhub() · 키는 .github/workflows/collect.yml env', 'news_sec': 'scripts/collect_news.py sec()', 'step': 'scripts/run.sh 단계 (data/_log/run_log.txt 참고)'}

def rows(p):
    try: return list(csv.DictReader(open(p, encoding='utf-8')))
    except FileNotFoundError: return []

found = []   # (source, item, error)
# 1) collect.py — 단계별 실패 + 자료별 결과(ok 가 아닌 것: fail·empty·stale)
st = rows(f'{LOG}/collect_py_status.csv')
last = st[-1] if st else None
if not last or last['run_utc'][:19] < START[:19]:
    found.append(('step', 'collect.py', '이번 회차의 collect.py 결과 기록이 없음(도중에 멈춤?)'))
else:
    for job, err in json.loads(last.get('fail') or '{}').items():
        found.append((job, '', err))
    try: detail = json.loads(last.get('detail') or '{}')
    except Exception: detail = {}
    for job, d in detail.items():
        for item, v in (d or {}).items():
            if str(v).startswith('ok'): continue
            if str(v) == 'stale':   # 옵션: 야후가 미국 새벽에 미결제약정을 0으로 비워 둔 회차 — 이번 회차 값 없음(data 폴더에 줄을 만들지 않음)
                found.append((job, item, '야후 미결제약정 0(미국 새벽 미갱신) — 이번 회차 계산값 없음, 정상적으로 생김', 'info'))
            else: found.append((job, item, str(v)))
# 2) collect_numbers.py — 야후 일봉·분봉
ns = [r for r in rows(f'{LOG}/status.csv') if r.get('script') == 'collect_numbers']
lastn = ns[-1] if ns else None
if not lastn or lastn['run_utc'][:19] < START[:19]:
    found.append(('step', 'collect_numbers.py', '이번 회차의 야후 일봉·분봉 결과 기록이 없음(도중에 멈춤?)'))
elif lastn.get('fail') not in ('', '0'):
    found.append(('yahoo_numbers', '', f"실패 {lastn['fail']}건 · {lastn.get('fail_detail', '')}"))
# 2-B) collect_news.py — 출처별 결과(2026-12-02 뉴스 취합)
nw = rows(f'{LOG}/news_status.csv')
lastw = nw[-1] if nw else None
if not lastw or lastw['run_utc'][:19] < START[:19]:
    found.append(('step', 'collect_news.py', '이번 회차의 뉴스 수집 결과 기록이 없음(도중에 멈춤?)'))
else:
    try: wd = json.loads(lastw.get('detail') or '{}')
    except Exception: wd = {}
    for src, d in wd.items():
        for item, v in (d or {}).items():
            if not str(v).startswith('ok'): found.append((src, item, str(v)))
# 3) 단계 종료 코드(run.sh 가 넘김)
import re
for name, code in re.findall(r'(\S+) exit=(\d+)', STEPFAIL):
    found.append(('step', name, f'{name} 종료 코드 {code}'))

# 연속 횟수: 직전 회차(runs.csv 마지막 줄)의 알림에 같은 (source, item)이 있었으면 +1
runs = rows(f'{LOG}/runs.csv')
prev_start = runs[-1]['run_start_utc'] if runs else None
old = rows(f'{LOG}/alerts.csv')
prev = {(r['source'], r['item']): int(r['consecutive'] or 1) for r in old if r['run_start_utc'] == prev_start}
found = [f if len(f) == 4 else f + ('fail',) for f in found]
new = [{'run_start_utc': START, 'request_id': REQ, 'level': lv, 'source': s, 'item': i, 'error': e.replace('\n', ' ')[:300],
        'consecutive': prev.get((s, i), 0) + 1, 'where': WHERE.get(s, '')} for s, i, e, lv in found]
p = f'{LOG}/alerts.csv'
if old and 'level' not in old[0]:   # 예전 모양(level 칸 없음) → 칸을 넣어 다시 씀. 예전 'stale' 줄은 info
    for r in old: r['level'] = 'info' if r.get('error') == 'stale' else 'fail'
    with open(p, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(old)
exists = os.path.exists(p)
with open(p, 'a', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=COLS)
    if not exists: w.writeheader()
    w.writerows(new)
for r in new: print(f"  {'⚠' if r['level'] == 'fail' else 'ℹ'} {r['source']} {r['item']} · 연속 {r['consecutive']}회 · {r['error'][:150]}", file=sys.stderr)
nf = sum(r['level'] == 'fail' for r in new); ni = len(new) - nf
print(' '.join(x for x in (f'자료실패 {nf}건' if nf else '', f'참고 {ni}건' if ni else '') if x))
