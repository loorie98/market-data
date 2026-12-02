"""사건별 선물 반응·유지 비율 계산 (2026-12-02 원장님 지시, 설계확정 뉴스취합 5장 '반응·지속성')
대상 사건
  - data/news/events.csv  : Claude(예약 작업)가 고른 뉴스 사건 — event_id,event_utc,title,kind,target,time_stage,source_url,added_utc
                            target = 종목 기호(종목 사건) 또는 비움(지수 전체)
  - data/news/spikes.csv  : 가격 급변(자동) — event_id = spike:<시작 UTC>
반응 대상: NQ(나스닥100 선물, 항상) + QQQ(사건이 정규장 09:30~16:00 ET 안일 때) + 종목 사건이면 그 종목(stocks/<티커>, 장 전·장 후 포함)
  — 1분봉 data/intraday/1m/<이름>/<UTC날짜>.csv
계산
  p0     = 사건 시각 직전 1분봉 종가(사건 시각보다 앞에서 시작한 마지막 봉, 5분 넘게 비어 있으면 계산 안 함)
  r5/r30/r60 = 사건 뒤 5·30·60분 시점 종가 ÷ p0 − 1 (%)  — 그 시점 직전 5분 안에 봉이 없으면 비움(다른 시각 값으로 채우지 않음)
  종가 기준(정규장 마감 16:00 ET = 15:59 봉 종가):
     close_a = 사건이 정규장 마감 전이면 그날 마감, 마감 뒤·휴장일이면 다음 정규장 마감
     close_b = close_a 다음 거래일 마감 / close_5d = close_a 로부터 5거래일 뒤 마감(참고만)
  유지 비율 = (종가 시점 변화) ÷ (60분 변화)  — 1 그대로 유지, 0 모두 되돌림, 음수 반대 방향
     60분 변화가 ±0.05% 미만이면 나누지 않음(비율이 의미 없게 커짐)
  상태: 아직 오지 않은 시점은 비우고 state=대기, 모두 채워지면 완료
저장: data/news/reactions.csv (사건×대상 한 줄, 매 실행 최근 15일 사건을 다시 계산해 덮어씀 — 계산값이라 원자료 원칙과 별개, computed_utc 로 표시)
종목 1분봉은 2026-12-02부터 모음(야후 약 30일 치를 처음에 받음). 목록 밖 종목은 note 에 표시
"""
import os, sys, csv, glob, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numbers_common import NUM
import us_calendar as CAL
NOW = dt.datetime.now(dt.timezone.utc)
UTC = dt.timezone.utc
MIN_R60, GAP = 0.05, 5
COLS = ['event_id', 'event_utc', 'source', 'title', 'symbol', 'p0', 'r5', 'r30', 'r60', 'close_a_et', 'r_close_a', 'keep_a',
        'close_b_et', 'r_close_b', 'keep_b', 'close_5d_et', 'r_close_5d', 'keep_5d', 'state', 'note', 'computed_utc']
_cache = {}
def bars(sym, day):
    k = (sym, day)
    if k not in _cache:
        p = os.path.join(NUM, 'intraday', '1m', sym, f'{day}.csv'); d = {}
        if os.path.exists(p):
            for r in csv.DictReader(open(p, encoding='utf-8')):
                try: d[dt.datetime.strptime(r['ts_utc'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=UTC)] = float(r['close'])
                except (ValueError, KeyError): pass
        _cache[k] = d
    return _cache[k]
def price_at(sym, t):
    """t 시점 가격 = t 보다 앞에서 시작한 마지막 1분봉 종가(그 봉이 t−GAP분 안에 있을 때만)"""
    for day in {(t - dt.timedelta(minutes=GAP)).strftime('%Y-%m-%d'), t.strftime('%Y-%m-%d')}: bars(sym, day)
    best = None
    for day in {(t - dt.timedelta(minutes=GAP)).strftime('%Y-%m-%d'), t.strftime('%Y-%m-%d')}:
        for ts, c in _cache[(sym, day)].items():
            if t - dt.timedelta(minutes=GAP) <= ts < t and (best is None or ts > best[0]): best = (ts, c)
    return best[1] if best else None
def pct(a, b): return None if a is None or b is None else (b / a - 1) * 100
def f(x, n=3): return '' if x is None else f'{x:.{n}f}'
def close_time(d): return CAL.close_et(d).astimezone(UTC)        # 정규장 마감(반나절이면 13:00 ET)
def session_closes(t):
    et = t.astimezone(CAL.ET); d = et.date()
    if not (CAL.is_trading(d) and t < close_time(d)): d = CAL.next_td(d)
    b = CAL.next_td(d); d5 = CAL.next_td(d, 5)
    return d, b, d5
def in_regular(t):
    d = t.astimezone(CAL.ET).date()
    return CAL.is_trading(d) and CAL.open_et(d).astimezone(UTC) <= t < close_time(d)

def read(p):
    try: return list(csv.DictReader(open(p, encoding='utf-8')))
    except FileNotFoundError: return []
events = []
for r in read(os.path.join(NUM, 'news', 'events.csv')):
    events.append((r['event_id'], r['event_utc'], 'news', r.get('title', ''), r.get('target', '')))
for r in read(os.path.join(NUM, 'news', 'spikes.csv')):
    events.append((f"spike:{r['start_utc']}", r['start_utc'], 'spike', f"{r['symbol']} 5분 급변 {r['chg_pct']}% (평소의 {r['ratio']}배)", ''))
since = NOW - dt.timedelta(days=15)
old = read(os.path.join(NUM, 'news', 'reactions.csv'))
keep = [r for r in old if dt.datetime.strptime(r['event_utc'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=UTC) < since]   # 15일 넘은 사건은 마지막 계산 그대로
out, done, wait = [], 0, 0
for eid, eu, src, title, target in events:
    t = dt.datetime.strptime(eu, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=UTC)
    if t < since: continue
    syms = ['NQ'] + (['QQQ'] if in_regular(t) else [])
    if target:                                   # 종목 사건: 그 종목 1분봉(장 전·장 후 포함)이 있으면 그 종목도
        for tk in target.replace(',', ' ').split():
            if os.path.isdir(os.path.join(NUM, 'intraday', '1m', 'stocks', tk)): syms.append(f'stocks/{tk}')
    ca, cb, c5 = session_closes(t)
    for sym in syms:
        p0 = price_at(sym, t); row = {'event_id': eid, 'event_utc': eu, 'source': src, 'title': title[:200], 'symbol': sym, 'p0': f(p0, 4)}
        notes = []
        if target and sym == 'NQ':
            miss = [tk for tk in target.replace(',', ' ').split() if f'stocks/{tk}' not in syms]
            if miss: notes.append(f"종목 {' '.join(miss)} 1분봉 없음 — 그 종목 반응 미계산")
        if p0 is None: notes.append('사건 직전 5분 안에 1분봉 없음 — 계산 안 함')
        pend = False
        for n in (5, 30, 60):
            tn = t + dt.timedelta(minutes=n)
            if tn > NOW: row[f'r{n}'] = ''; pend = True; continue
            row[f'r{n}'] = f(pct(p0, price_at(sym, tn)))
            if p0 is not None and not row[f'r{n}']: notes.append(f'{n}분 시점 직전 5분 안에 봉 없음(거래 쉬는 시간 등) — 비움')
        r60 = float(row['r60']) if row['r60'] else None
        for tag, d in (('a', ca), ('b', cb), ('5d', c5)):
            tc = close_time(d); row[f'close_{tag}_et'] = tc.astimezone(CAL.ET).strftime('%Y-%m-%d %H:%M')
            if tc > NOW: row[f'r_close_{tag}'] = row[f'keep_{tag}'] = ''; pend = True; continue
            rc = pct(p0, price_at(sym, tc)); row[f'r_close_{tag}'] = f(rc)
            if p0 is not None and rc is None: notes.append(f'{tag} 마감 시점 봉 없음 — 비움')
            row[f'keep_{tag}'] = f(rc / r60, 2) if (rc is not None and r60 is not None and abs(r60) >= MIN_R60) else ''
        if r60 is not None and abs(r60) < MIN_R60: notes.append(f'60분 변화 {r60:+.3f}% — 너무 작아 유지 비율 안 냄')
        row['state'] = '대기' if pend else '완료'; row['note'] = ' / '.join(notes); row['computed_utc'] = NOW.strftime('%Y-%m-%dT%H:%M:%SZ')
        out.append(row); done += not pend; wait += pend
rows = sorted(keep + out, key=lambda r: (r['event_utc'], r['symbol']))
p = os.path.join(NUM, 'news', 'reactions.csv'); os.makedirs(os.path.dirname(p), exist_ok=True)
with open(p, 'w', newline='', encoding='utf-8') as fh:
    w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader(); w.writerows(rows)
print(f'사건 반응: 사건 {len(events)}개 중 최근 15일 계산 {len(out)}줄(완료 {done} · 대기 {wait})')
for r in out[-8:]:
    print(f"  {r['event_utc']} {r['symbol']} {r['source']}: 5분 {r['r5'] or '-'} · 30분 {r['r30'] or '-'} · 60분 {r['r60'] or '-'} · 그날 마감 {r['r_close_a'] or '-'}(유지 {r['keep_a'] or '-'}) · {r['state']}")
