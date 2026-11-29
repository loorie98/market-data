"""numbers/ → 수집 작업 폴더 되살리기 (2026-11-29, data/ 동결과 함께 신설)
collect.py·collect_breadth.py는 지난 회차 결과를 이어 쓰는 파일이 있음(예전엔 data/ 안에 있던 것):
  series/cnn_sub_scores.json  — CNN 세부 점수 모음(전일 마감 점수를 붙이려면 지난 날짜가 있어야 함)
  series/cboe_putcall.json    — 풋/콜 과거 채우기(이미 받은 날짜는 건너뜀)
  series/n100_breadth.json    — 시장 폭(최근 약 1년만 다시 계산, 그 앞은 이어 씀)
  latest/options_summary.json — 야후가 미결제약정을 0으로 비운 회차에 직전 값을 유지
이 파일들을 numbers/ CSV에서 같은 모양으로 다시 만들어 작업 폴더(커밋하지 않음)에 둔다.
→ data/는 손대지 않고(동결), 이어 쓰는 상태는 numbers/가 유일한 원본이 된다.
사용: python scripts/numbers_to_work.py <작업 폴더>
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numbers_common import NUM, read_csv

W = sys.argv[1]
os.makedirs(os.path.join(W, 'series'), exist_ok=True); os.makedirs(os.path.join(W, 'latest'), exist_ok=True)
def last_by(rows, *key):
    out = {}
    for r in sorted(rows, key=lambda r: r.get('fetched_utc', '')):
        out[tuple(r[k] for k in key) if len(key) > 1 else r[key[0]]] = r
    return out
def fl(x):
    try: return float(x) if x not in ('', None) else None
    except ValueError: return None
def n_(x):   # 원래 정수였던 값은 정수로
    v = fl(x)
    return None if v is None else (int(v) if '.' not in x and 'e' not in x.lower() else v)
done = {}

# 1) CNN 세부 점수 모음
p = os.path.join(NUM, 'sentiment', 'cnn_sub_scores.csv')
if os.path.exists(p):
    cs = {}
    for d, r in sorted(last_by(read_csv(p), 'session_date').items()):
        o = {}
        for k, v in r.items():
            if k in ('session_date', 'fetched_utc') or v == '': continue
            o[k] = (v == 'True') if k == 'final' else v if k in ('ts_et', 'close_official_from') else n_(v)
        cs[d] = o
    json.dump(dict(sorted(cs.items())), open(os.path.join(W, 'series', 'cnn_sub_scores.json'), 'w'), indent=0)
    done['cnn_sub_scores'] = len(cs)

# 2) 풋/콜 과거 채우기
p = os.path.join(NUM, 'sentiment', 'putcall.csv')
if os.path.exists(p):
    pc = {}
    for (d, n), r in last_by(read_csv(p), 'date', 'name').items():
        v = fl(r['ratio'])
        if v is not None: pc.setdefault(d, {})[n] = v
    json.dump(dict(sorted(pc.items())), open(os.path.join(W, 'series', 'cboe_putcall.json'), 'w'), ensure_ascii=False, indent=0)
    done['cboe_putcall'] = len(pc)

# 3) 시장 폭
p = os.path.join(NUM, 'breadth', 'n100_breadth.csv')
if os.path.exists(p):
    COLS = ['date', 'n', 'priced', 'a20', 'a50', 'a200', 'adv', 'dec', 'unch', 'upv']
    rows = [[d] + [n_(r[c]) for c in COLS[1:]] for d, r in sorted(last_by(read_csv(p), 'date').items())]
    mp = os.path.join(NUM, 'breadth', 'n100_breadth_meta.json')
    meta = json.load(open(mp)) if os.path.exists(mp) else {}
    json.dump({'cols': COLS, 'rows': rows, '_meta': meta}, open(os.path.join(W, 'series', 'n100_breadth.json'), 'w'), separators=(',', ':'))
    done['n100_breadth'] = len(rows)

# 4) 옵션 직전 값
p = os.path.join(NUM, 'options', 'qqq_spy_daily.csv')
if os.path.exists(p):
    NUMK = ['spot', 'put_call_volume', 'put_call_oi', 'call_volume', 'put_volume', 'call_oi', 'put_oi', 'net_gex_per_1pct_usd', 'gamma_flip',
            'call_wall', 'put_wall', 'max_call_oi_strike_above', 'max_put_oi_strike_below']
    out = {}
    for r in sorted(read_csv(p), key=lambda r: (r['as_of_utc'], r.get('fetched_utc', ''))):
        if r.get('error') or fl(r.get('gamma_flip', '')) is None: continue   # 정상 계산 값만 '직전 값'으로
        o = {'symbol': r['symbol'], **{k: fl(r.get(k, '')) for k in NUMK}}
        o['expirations_used'] = r['expirations_used'].split() if r.get('expirations_used') else []
        o['gamma_flips_all'] = [float(x) for x in r['gamma_flips_all'].split()] if r.get('gamma_flips_all') else []
        o['spot_date'] = r.get('spot_date') or None; o['as_of_utc'] = r['as_of_utc']
        out[r['symbol']] = o
    json.dump(out, open(os.path.join(W, 'latest', 'options_summary.json'), 'w'), ensure_ascii=False, indent=1)
    done['options_summary'] = list(out)
print('numbers_to_work', json.dumps(done, ensure_ascii=False))
