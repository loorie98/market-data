"""data/ 수집 결과 → numbers/ CSV로 옮겨 쌓기 (2026-11-29 신설)
사용
  python scripts/numbers_ingest.py --from-git-history  : 처음 한 번. data/latest가 바뀐 모든 커밋(수집 회차)을 오래된 순서로 읽어 옮김
  python scripts/numbers_ingest.py                     : 매 수집 뒤. 방금 만든 data/latest를 한 회차로 옮김
  (data/ 수집을 멈추면 collect.py가 쓰는 임시 폴더를 --dir 로 넘김)
받은 시각(fetched_utc) = 그 회차 status.json의 run_utc. 같은 날짜 값이 회차마다 다르면(FRED 개정 등) 새 줄로 남음.
"""
import sys, os, json, subprocess, io, csv, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numbers_common import *

def iso(ms): return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime('%Y-%m-%d')

def ingest(read, fetched):
    """read(name) → 파일 내용(str) 또는 None"""
    res = {}
    def js(name):
        s = read(name)
        return json.loads(s) if s else None
    # FRED
    f = js('fred.json')
    if f:
        for sid, v in f.items():
            if not isinstance(v, list): continue
            rows = [{'date': d, 'value': '' if x is None else num(x), 'fetched_utc': fetched} for d, x in v]
            a, r = merge_revisions(path('macro', 'fred', f'{sid}.csv'), ['date', 'value', 'fetched_utc'], 'date', rows, ['value'])
            res[f'fred/{sid}'] = (a, r)
    # 재무부 국채 공식 수익률
    t = read('treasury_par_yield.csv')
    if t:
        df = list(csv.DictReader(io.StringIO(t)))
        if df:
            mats = [c for c in df[0].keys() if c != 'Date']
            rows = []
            for x in df:
                m, d, y = x['Date'].split('/'); r = {'date': f'{y}-{m}-{d}', 'fetched_utc': fetched}
                for c in mats: r[c] = x[c]
                rows.append(r)
            p = path('macro', 'treasury_par_yield.csv'); old = read_csv(p)
            cols = ['date'] + list(dict.fromkeys((list(old[0].keys())[1:-1] if old else []) + mats)) + ['fetched_utc']
            res['treasury'] = merge_revisions(p, cols, 'date', rows, [c for c in cols if c not in ('date', 'fetched_utc')])
    # 역레포
    rr = js('nyfed_rrp.json')
    if rr:
        rows = [{'date': d, 'accepted_usd': '' if a is None else str(a), 'fetched_utc': fetched} for d, a in rr if d]
        res['rrp'] = merge_revisions(path('macro', 'rrp.csv'), ['date', 'accepted_usd', 'fetched_utc'], 'date', rows, ['accepted_usd'])
    # CNN 공포탐욕: 일별 과거값(종합 + 세부 원값) / 그 회차의 현재 점수
    c = js('cnn_fear_greed.json')
    if c:
        rows = []
        for ind, v in c.items():
            if isinstance(v, dict) and 'data' in v:
                name = 'fear_greed' if ind == 'fear_and_greed_historical' else ind
                for pt in v['data']:
                    rows.append({'date': iso(pt['x']), 'indicator': name, 'value': num(pt.get('y')), 'rating': pt.get('rating', ''), 'fetched_utc': fetched})
        res['cnn_hist'] = merge_revisions(path('sentiment', 'cnn_fear_greed_history.csv'), ['date', 'indicator', 'value', 'rating', 'fetched_utc'],
                                          ('date', 'indicator'), rows, ['value'])
        snap = []
        fg = c.get('fear_and_greed') or {}
        if fg: snap.append({'cnn_timestamp': fg.get('timestamp', ''), 'indicator': 'fear_greed', 'score': num(fg.get('score')), 'rating': fg.get('rating', ''),
                            'previous_close': num(fg.get('previous_close')), 'fetched_utc': fetched})
        for ind, v in c.items():
            if isinstance(v, dict) and 'data' in v and ind != 'fear_and_greed_historical':
                snap.append({'cnn_timestamp': v.get('timestamp', ''), 'indicator': ind, 'score': num(v.get('score')), 'rating': v.get('rating', ''),
                             'previous_close': '', 'fetched_utc': fetched})
        res['cnn_snap'] = merge_revisions(path('sentiment', 'cnn_score_snapshots.csv'),
                                          ['cnn_timestamp', 'indicator', 'score', 'rating', 'previous_close', 'fetched_utc'],
                                          ('cnn_timestamp', 'indicator'), snap, ['score'])
    # VIX 선물 정산가 (회차마다 최근 5영업일)
    vx = js('cboe_vx_settlement.json')
    if vx:
        rows = [{'trade_date': d, 'symbol': x[1], 'expiry': x[2], 'settle': num(x[3]), 'fetched_utc': fetched} for d, xs in vx.items() for x in xs]
        res['vx_settle'] = merge_revisions(path('sentiment', 'vx_settlement.csv'), ['trade_date', 'symbol', 'expiry', 'settle', 'fetched_utc'],
                                           ('trade_date', 'symbol'), rows, ['settle'])
    # Cboe 풋/콜 (회차 원표 → 비율만)
    pc = js('cboe_putcall.json')
    if pc:
        rows = []
        for d, tabs in pc.items():
            if not isinstance(tabs, list) or not tabs: continue
            for row in tabs[0]:
                if len(row) > 1 and 'RATIO' in str(row[0]) and row[1] not in ('nan', ''):
                    try: rows.append({'date': d, 'name': str(row[0]).replace(' PUT/CALL RATIO', ''), 'ratio': num(float(row[1])), 'fetched_utc': fetched})
                    except ValueError: pass
        res['putcall_daily'] = merge_revisions(path('sentiment', 'putcall.csv'), ['date', 'name', 'ratio', 'fetched_utc'], ('date', 'name'), rows, ['ratio'])
    # 옵션 자체 계산 (QQQ·SPY) — 회차마다 한 줄
    o = js('options_summary.json')
    if o:
        cols = ['as_of_utc', 'symbol', 'spot', 'spot_date', 'put_call_volume', 'put_call_oi', 'call_volume', 'put_volume', 'call_oi', 'put_oi',
                'net_gex_per_1pct_usd', 'gamma_flip', 'gamma_flips_all', 'call_wall', 'put_wall', 'max_call_oi_strike_above', 'max_put_oi_strike_below',
                'expirations_used', 'stale', 'error', 'fetched_utc']
        rows = []
        for s, v in o.items():
            if not isinstance(v, dict) or not v.get('as_of_utc'): continue
            r = {k: v.get(k, '') for k in cols}
            for k in ('gamma_flips_all', 'expirations_used'): r[k] = ' '.join(str(x) for x in (v.get(k) or []))
            for k in ('spot', 'net_gex_per_1pct_usd'): r[k] = num(v.get(k), 4)
            r['symbol'] = s; r['fetched_utc'] = fetched; rows.append(r)
        res['options'] = merge_revisions(path('options', 'qqq_spy_daily.csv'), cols, ('as_of_utc', 'symbol'), rows, ['spot', 'net_gex_per_1pct_usd'])
    # 수집 기록
    st = js('status.json')
    if st:
        rows = [{'run_utc': st.get('run_utc', fetched), 'ok': ' '.join(st.get('ok', [])), 'fail': json.dumps(st.get('fail', {}), ensure_ascii=False),
                 'detail': json.dumps(st.get('detail', {}), ensure_ascii=False)}]
        res['status'] = merge_revisions(path('_log', 'collect_py_status.csv'), ['run_utc', 'ok', 'fail', 'detail'], 'run_utc', rows, [])
    return res

def ingest_series(read_series, fetched):
    """data/series/ (스스로 쌓아 온 시리즈) — 마지막 판을 옮김"""
    res = {}
    s = read_series('cnn_sub_scores.json')
    if s:
        j = json.loads(s); keys = ['score', 'market_momentum_sp500', 'stock_price_strength', 'stock_price_breadth', 'put_call_options',
                                   'market_volatility_vix', 'safe_haven_demand', 'junk_bond_demand']
        cols = ['session_date'] + keys + ['ts_et', 'final', 'close_official', 'close_official_from', 'fetched_utc']
        rows = [dict({k: v.get(k, '') for k in cols}, session_date=d, fetched_utc=fetched) for d, v in j.items()]
        res['cnn_sub'] = merge_revisions(path('sentiment', 'cnn_sub_scores.csv'), cols, 'session_date', rows,
                                         keys + ['final', 'close_official'])
    s = read_series('cboe_putcall.json')
    if s:
        rows = [{'date': d, 'name': n, 'ratio': num(x), 'fetched_utc': fetched} for d, v in json.loads(s).items() if isinstance(v, dict) for n, x in v.items()]
        res['putcall_backfill'] = merge_revisions(path('sentiment', 'putcall.csv'), ['date', 'name', 'ratio', 'fetched_utc'], ('date', 'name'), rows, ['ratio'])
    s = read_series('vx_front.json')
    if s:
        rows = [{'date': d, 'expiry': e, 'settle': num(x), 'fetched_utc': fetched} for d, (e, x) in json.loads(s).items()]
        res['vx_front'] = merge_revisions(path('sentiment', 'vx_front.csv'), ['date', 'expiry', 'settle', 'fetched_utc'], 'date', rows, ['settle'])
    s = read_series('n100_breadth.json')
    if s:
        j = json.loads(s); cols = j['cols']
        rows = [dict(zip(cols, ['' if x is None else str(x) for x in r]), fetched_utc=fetched) for r in j['rows']]
        res['breadth'] = merge_revisions(path('breadth', 'n100_breadth.csv'), cols + ['fetched_utc'], 'date', rows, [c for c in cols if c != 'date'])
        open(path('breadth', 'n100_breadth_meta.json'), 'w').write(json.dumps(j.get('_meta', {}), ensure_ascii=False, indent=1))
    return res

def git(*a): return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout

if __name__ == '__main__':
    if '--from-git-history' in sys.argv:
        commits = git('log', '--reverse', '--format=%H %cI', '--', 'data/latest').split('\n')
        for line in filter(None, commits):
            h, when = line.split()
            def rd(name, h=h):
                out = subprocess.run(['git', 'show', f'{h}:data/latest/{name}'], cwd=ROOT, capture_output=True, text=True)
                return out.stdout if out.returncode == 0 else None
            stt = rd('status.json'); fetched = (json.loads(stt).get('run_utc') if stt else None) or when
            fetched = fetched[:19].replace('+00:00', '') + 'Z' if not fetched.endswith('Z') else fetched
            r = ingest(rd, fetched); print(h[:7], fetched, {k: v for k, v in r.items() if v != (0, 0)})
        last = git('log', '-1', '--format=%H', '--', 'data/series').strip()
        print('series', ingest_series(lambda n: subprocess.run(['git', 'show', f'{last}:data/series/{n}'], cwd=ROOT, capture_output=True, text=True).stdout or None, STAMP))
    else:
        d = sys.argv[sys.argv.index('--dir') + 1] if '--dir' in sys.argv else os.path.join(ROOT, 'data')
        rd = lambda n: open(os.path.join(d, 'latest', n), encoding='utf-8').read() if os.path.exists(os.path.join(d, 'latest', n)) else None
        stt = rd('status.json'); fetched = STAMP
        if stt:
            ru = json.loads(stt).get('run_utc', '')
            if ru: fetched = ru[:19] + 'Z'
        r = ingest(rd, fetched)
        rs = lambda n: open(os.path.join(d, 'series', n), encoding='utf-8').read() if os.path.exists(os.path.join(d, 'series', n)) else None
        r.update(ingest_series(rs, fetched))
        print({k: v for k, v in r.items() if v != (0, 0)})
