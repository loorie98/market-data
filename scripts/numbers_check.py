"""data/(백업) ↔ numbers/ 대조 (2026-11-29 옮기기 확인용)
결과: numbers/_log/migration_check.csv — 항목마다 data 쪽 날짜 수·numbers 쪽 날짜 수·같은 값 수·다른 값 수·마지막 날짜
numbers 쪽은 날짜별 '마지막 줄'(가장 늦게 받은 값)로 비교
"""
import sys, os, json, csv, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numbers_common import *
D = os.path.join(ROOT, 'data')
out = []

def latest_by(p, key, val):
    m = {}
    for r in read_csv(p):
        k = tuple(r[x] for x in key) if isinstance(key, tuple) else r[key]
        m[k] = r[val]
    return m

def cmp(label, src, dst, note=''):
    common = set(src) & set(dst)
    eq = sum(1 for k in common if same(str(src[k]), str(dst[k])))
    miss = sorted(set(src) - set(dst))
    out.append({'item': label, 'data_n': len(src), 'numbers_n': len(dst), 'same': eq, 'diff': len(common) - eq,
                'missing_in_numbers': len(miss), 'data_last': max(src) if src else '', 'numbers_last': max(dst) if dst else '',
                'note': note + (f' 빠짐 예: {miss[:3]}' if miss else '')})

j = json.load(open(os.path.join(D, 'latest', 'fred.json')))
for sid, v in j.items():
    if isinstance(v, list):
        cmp(f'FRED {sid}', {d: ('' if x is None else num(x)) for d, x in v}, latest_by(path('macro', 'fred', f'{sid}.csv'), 'date', 'value'))
# 야후 일봉 종가 (data는 소수 그대로, numbers는 6자리 반올림)
NAME = {s: n for s, (n, _) in DAILY.items()}
for fn in ('yahoo_daily.json', 'yahoo_long.json'):
    y = json.load(open(os.path.join(D, 'latest', fn)))
    for s, v in y.items():
        if s.startswith('_') or not isinstance(v, dict) or 'rows' not in v: continue
        n = NAME.get(s)
        if not n: out.append({'item': f'{fn} {s}', 'note': 'numbers 대상 아님'}); continue
        src = {r[0]: num(r[1]) for r in v['rows'] if r[1] is not None}
        dst = latest_by(path('daily', f'{n}.csv'), 'date', 'close')
        cmp(f'{fn} {s} 종가', src, dst, '날짜 기준 차이(야후 일봉 날짜 = UTC, numbers = 거래소 현지)')
t = list(csv.DictReader(open(os.path.join(D, 'latest', 'treasury_par_yield.csv'))))
dst = read_csv(path('macro', 'treasury_par_yield.csv')); dm = {r['date']: r for r in dst}
src = {}
for x in t:
    m, d, yy = x['Date'].split('/'); src[f'{yy}-{m}-{d}'] = x['10 Yr']
cmp('재무부 10년물', src, {k: v['10 Yr'] for k, v in dm.items()})
rr = json.load(open(os.path.join(D, 'latest', 'nyfed_rrp.json')))
cmp('역레포', {d: str(a) for d, a in rr}, latest_by(path('macro', 'rrp.csv'), 'date', 'accepted_usd'))
s = json.load(open(os.path.join(D, 'series', 'vx_front.json')))
cmp('VX 근월물', {d: num(x[1]) for d, x in s.items()}, latest_by(path('sentiment', 'vx_front.csv'), 'date', 'settle'))
s = json.load(open(os.path.join(D, 'series', 'cboe_putcall.json')))
cmp('풋/콜 TOTAL', {d: num(v['TOTAL']) for d, v in s.items() if isinstance(v, dict) and 'TOTAL' in v},
    {k[0]: v for k, v in latest_by(path('sentiment', 'putcall.csv'), ('date', 'name'), 'ratio').items() if k[1] == 'TOTAL'})
s = json.load(open(os.path.join(D, 'series', 'cnn_sub_scores.json')))
cmp('CNN 세부 종합점수', {d: str(v['score']) for d, v in s.items()}, latest_by(path('sentiment', 'cnn_sub_scores.csv'), 'session_date', 'score'))
s = json.load(open(os.path.join(D, 'series', 'n100_breadth.json')))
cmp('시장 폭 a50', {r[0]: '' if r[4] is None else str(r[4]) for r in s['rows']}, latest_by(path('breadth', 'n100_breadth.csv'), 'date', 'a50'))
c = json.load(open(os.path.join(D, 'latest', 'cnn_fear_greed.json')))
from numbers_ingest import iso
cmp('CNN 종합 과거값', {iso(p['x']): num(p['y']) for p in c['fear_and_greed_historical']['data']},
    {k[0]: v for k, v in latest_by(path('sentiment', 'cnn_fear_greed_history.csv'), ('date', 'indicator'), 'value').items() if k[1] == 'fear_greed'})
o = json.load(open(os.path.join(D, 'latest', 'options_summary.json')))
dst = read_csv(path('options', 'qqq_spy_daily.csv'))
for sym in ('QQQ', 'SPY'):
    last = [r for r in dst if r['symbol'] == sym][-1]
    out.append({'item': f'옵션 {sym} 마지막 회차', 'data_n': 1, 'numbers_n': sum(1 for r in dst if r['symbol'] == sym),
                'same': int(same(last['gamma_flip'], str(o[sym].get('gamma_flip'))) and last['as_of_utc'] == o[sym].get('as_of_utc')), 'diff': 0,
                'data_last': o[sym].get('as_of_utc'), 'numbers_last': last['as_of_utc'], 'note': '회차별 전체는 git 이력 20회분에서 옮김'})
write_csv(path('_log', 'migration_check.csv'), ['item', 'data_n', 'numbers_n', 'same', 'diff', 'missing_in_numbers', 'data_last', 'numbers_last', 'note'], out)
for r in out:
    flag = '' if (r.get('diff', 0) in (0, '') and r.get('missing_in_numbers', 0) in (0, '')) else '  ◀'
    print(f"{r['item']}: data {r.get('data_n')} / numbers {r.get('numbers_n')} / 같음 {r.get('same')} 다름 {r.get('diff')} 빠짐 {r.get('missing_in_numbers')}{flag}")
