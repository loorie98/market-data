"""data/ 시세 수집 (2026-11-29 신설) — 일봉 OHLCV + 분봉(1·5·60분)
사용: python scripts/collect_numbers.py            (평소: 일봉 최근 1개월·분봉 보관 기간 전체를 받아 덛붙임)
      python scripts/collect_numbers.py --backfill (처음 한 번: 일봉을 가장 오래된 날부터)
파일
- data/daily/<이름>.csv, data/daily/stocks/<티커>.csv : date,open,high,low,close,volume,fetched_utc
    · date = 그 거래소 현지 날짜. close는 야후 '종가'(액면분할 반영, 배당 미반영)
    · 같은 날짜 값이 나중에 달라지면 fetched_utc가 다른 새 줄로 추가(옛 줄은 남김) → 쓸 때는 날짜별 마지막 줄
    · 아직 끝나지 않은 오늘 봉은 저장하지 않음
- data/daily/_events/<이름>.csv : date,type(div/split),value,fetched_utc  (배당·액면분할)
- data/intraday/1m/<이름>/<UTC날짜>.csv : ts_utc,open,high,low,close,volume  (야후 1분봉 약 30일 보관 → 매 실행 30일 전체 확인)
- data/intraday/1m/stocks/<티커>/<UTC날짜>.csv : 상위·관심 종목 1분봉(장 전·장 후 포함, 2026-12-02부터)
- data/intraday/5m/<이름>/<YYYY-MM>.csv, data/intraday/60m/<이름>/<YYYY>.csv : 같은 열 (5분봉 약 60일·60분봉 약 2년 보관)
    · 분봉은 같은 시각이면 먼저 받은 값 유지, 마지막 3분 안의 봉은 아직 바뀜 수 있어 저장하지 않음
"""
import sys, os, time, datetime as dt, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numbers_common import *

BACKFILL = '--backfill' in sys.argv
DCOLS = ['date', 'open', 'high', 'low', 'close', 'volume', 'fetched_utc']
ECOLS = ['date', 'type', 'value', 'fetched_utc']
ICOLS = ['ts_utc', 'open', 'high', 'low', 'close', 'volume']
log = {'ok': [], 'fail': {}}
now_ts = int(NOW.timestamp())

from zoneinfo import ZoneInfo
def local_date(t, tz):   # 거래소 시간대로(서머타임 반영 — 고정 gmtoffset을 쓰면 서머타임 기간 선물 날짜가 하루 밀림, 2026-11-29 확인)
    return dt.datetime.fromtimestamp(t, ZoneInfo(tz)).strftime('%Y-%m-%d')

def daily(sym, name, sub=''):
    p = path('daily', sub, f'{name}.csv') if sub else path('daily', f'{name}.csv')
    first = not os.path.exists(p)
    params = {'interval': '1d'}
    if BACKFILL or first: params.update(period1=0, period2=now_ts)
    else: params['range'] = '1mo'
    meta, rows, ev = chart(sym, **params)
    off = meta.get('exchangeTimezoneName') or 'UTC'
    tp = (meta.get('currentTradingPeriod') or {}).get('regular') or {}
    # 진행 중인 오늘 봉 빼기: 마지막 봉이 지금 거래 시간 안에 시작했고 아직 장이 안 끝났으면
    if rows and tp and rows[-1][0] >= tp.get('start', 0) - 6 * 3600 and now_ts < tp.get('end', 0):
        rows = rows[:-1]
    out = [{'date': local_date(t, off), 'open': num(o), 'high': num(h), 'low': num(l), 'close': num(c),
            'volume': '' if v is None else str(int(v)), 'fetched_utc': STAMP} for t, o, h, l, c, v in rows]
    # 같은 날짜가 두 번 오면(드물게) 마지막 것만
    ded = {}
    for r in out: ded[r['date']] = r
    add, rev = merge_revisions(p, DCOLS, 'date', list(ded.values()), ['open', 'high', 'low', 'close', 'volume'])
    evrows = []
    for typ, key in (('div', 'dividends'), ('split', 'splits')):
        for e in (ev.get(key) or {}).values():
            val = e.get('amount') if typ == 'div' else f"{e.get('numerator')}:{e.get('denominator')}"
            evrows.append({'date': local_date(e['date'], off), 'type': typ, 'value': num(val) if typ == 'div' else val, 'fetched_utc': STAMP})
    if evrows:
        pe = path('daily', '_events', f'{name}.csv')
        old = read_csv(pe); seen = {(r['date'], r['type']) for r in old}
        newe = [r for r in evrows if (r['date'], r['type']) not in seen]
        if newe or not os.path.exists(pe):
            write_csv(pe, ECOLS, sorted(old + newe, key=lambda r: (r['date'], r['type'])))
    return f'{len(ded)}일 받음 +{add} 고침{rev} ({min(ded) if ded else "-"}~{max(ded) if ded else "-"})'

def intraday(sym, name, only_1m=False):
    res = {}
    pp = 'true' if (sym in PREPOST or only_1m) else 'false'
    # 1분봉: 30일 전부터 7일 구간씩 (종목 1분봉은 이미 받은 폴더가 있으면 최근 6일만 — 한 번 요청, 실행 시간 절약)
    start = now_ts - 29 * 86400 + 600; got = {}
    if only_1m and os.path.isdir(os.path.join(NUM, 'intraday', '1m', name)): start = now_ts - 6 * 86400
    while start < now_ts:
        end = min(start + 7 * 86400, now_ts)
        try:
            _, rows, _ = chart(sym, interval='1m', period1=start, period2=end, includePrePost=pp, events='')
            for r in rows: got[r[0]] = r
        except Exception as e:
            res.setdefault('1m_err', []).append(str(e)[:80])
        start = end; time.sleep(0.4)
    res['1m'] = save_intra(got, '1m', name, lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%d'))
    if only_1m:
        if not got and res.get('1m_err'): raise RuntimeError('1분봉 모두 못 받음: ' + ' / '.join(res['1m_err'])[:150])
        return res
    first60 = not os.path.isdir(os.path.join(NUM, 'intraday', '60m', name))   # 처음이면 60분봉 2년치 전부
    for itv, rng, fmt in (('5m', '60d', '%Y-%m'), ('60m', '730d' if (BACKFILL or first60) else '1mo', '%Y')):
        try:
            _, rows, _ = chart(sym, interval=itv, range=rng, includePrePost=pp, events='')
            res[itv] = save_intra({r[0]: r for r in rows}, itv, name, lambda t, f=fmt: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime(f))
        except Exception as e:
            res[itv + '_err'] = str(e)[:80]
        time.sleep(0.4)
    return res

def save_intra(got, itv, name, bucket):
    groups = {}
    for t, (ts, o, h, l, c, v) in got.items():
        if ts > now_ts - 180: continue        # 마지막 3분은 아직 바뀜 수 있음
        groups.setdefault(bucket(ts), []).append({'ts_utc': dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                                                  'open': num(o), 'high': num(h), 'low': num(l), 'close': num(c),
                                                  'volume': '' if v is None else str(int(v))})
    add = 0
    for b, rows in groups.items():
        add += merge_union(path('intraday', itv, name, f'{b}.csv'), ICOLS, 'ts_utc', rows)
    return f'{len(got)}봉 받음 +{add} ({min(groups) if groups else "-"}~{max(groups) if groups else "-"})'

def job(label, f, *a):
    try:
        log['ok'].append(f'{label}: {f(*a)}')
    except Exception as e:
        log['fail'][label] = f'{type(e).__name__}: {e}'[:200]; traceback.print_exc()
    time.sleep(0.3)

if __name__ == '__main__':
    for sym, name in INTRA.items(): job(f'분봉 {name}', intraday, sym, name)   # 사라지는 것부터
    # 2026-12-02: 상위·관심 종목 1분봉(장 전·장 후 포함) — 종목 사건의 그 종목 주가 반응 계산용(news_reactions.py). 5·60분봉은 받지 않음
    for sym in STOCKS: job(f'분봉 stocks/{sym}', intraday, sym, f'stocks/{sym}', True)
    for sym, (name, _) in DAILY.items(): job(f'일봉 {name}', daily, sym, name)
    for sym in STOCKS: job(f'일봉 stocks/{sym}', daily, sym, sym, 'stocks')
    p = path('_log', 'status.csv')
    old = read_csv(p)
    old.append({'run_utc': STAMP, 'script': 'collect_numbers' + (' --backfill' if BACKFILL else ''),
                'ok': len(log['ok']), 'fail': len(log['fail']), 'fail_detail': ' | '.join(f'{k}: {v}' for k, v in log['fail'].items())[:2000]})
    write_csv(p, ['run_utc', 'script', 'ok', 'fail', 'fail_detail'], old)
    print('\n'.join(log['ok'])); print('FAIL', log['fail'])
