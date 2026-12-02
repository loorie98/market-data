"""가격 급변 탐지 — 뉴스 역추적의 출발점 (2026-12-02, 설계확정 뉴스취합 4장 3번·결정 1)
기준: 5분 변화(5분 묶음 종가→종가)가 '평소 5분 출렁임'의 3배 이상
  평소 = 직전 20거래일(그 날 이전) 같은 시간대(5분 칸, UTC 기준) |5분 변화|의 평균. 비교할 날이 10일 미만이면 판정하지 않음
대상: NQ(나스닥100 선물 연결) 1분봉 — data/intraday/1m/NQ/<UTC날짜>.csv
저장: data/news/spikes.csv : symbol,start_utc,end_utc,chg_pct,base_pct,ratio,bars,detected_utc
  - 연달아 기준을 넘은 5분 칸은 하나의 급변으로 묶음(start = 첫 칸 시작, end = 마지막 칸 끝, chg = 묶음 전체 변화)
  - 이미 있는 (symbol,start_utc)는 다시 쓰지 않음. 원인 뉴스 짝짓기는 Claude(예약 작업)가 보고 때 함
  - 1분봉이 비어 있는 칸은 계산하지 않음(앞뒤 값으로 채우지 않음)
매 실행: 최근 3일(UTC)만 새로 판정
"""
import os, sys, csv, glob, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numbers_common import NUM
SYM, K, LOOKBACK, MIN_DAYS, RECENT = 'NQ', 3.0, 20, 10, 3
NOW = dt.datetime.now(dt.timezone.utc)

def load_day(p):
    out = {}
    for r in csv.DictReader(open(p, encoding='utf-8')):
        try: out[r['ts_utc']] = float(r['close'])
        except (ValueError, KeyError): pass
    return out
def buckets(closes):
    """5분 칸별 (칸 시작, 칸 안 마지막 종가) — 칸 끝 종가 기준"""
    b = {}
    for ts in sorted(closes):
        t = dt.datetime.strptime(ts, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)
        s = t.replace(minute=t.minute - t.minute % 5, second=0)
        b[s] = closes[ts]
    ks = sorted(b); out = {}
    for a, c in zip(ks, ks[1:]):
        if c - a == dt.timedelta(minutes=5) and b[a]:       # 바로 앞 칸이 있을 때만(빈 칸 건너뛰어 계산하지 않음)
            out[c] = (b[c] / b[a] - 1) * 100
    return out

files = sorted(glob.glob(os.path.join(NUM, 'intraday', '1m', SYM, '*.csv')))
days = {os.path.basename(p)[:-4]: buckets(load_day(p)) for p in files}
order = sorted(days)
recent = [d for d in order if d >= (NOW - dt.timedelta(days=RECENT)).strftime('%Y-%m-%d')]
out_p = os.path.join(NUM, 'news', 'spikes.csv')
old = list(csv.DictReader(open(out_p, encoding='utf-8'))) if os.path.exists(out_p) else []
have = {(r['symbol'], r['start_utc']) for r in old}
new = []
for d in recent:
    prev = [x for x in order if x < d][-LOOKBACK:]
    flagged = []
    for t, chg in sorted(days[d].items()):
        hist = [abs(days[p][k]) for p in prev for k in days[p] if (k.hour, k.minute) == (t.hour, t.minute)]
        if len(hist) < MIN_DAYS: continue
        base = sum(hist) / len(hist)
        if base > 0 and abs(chg) >= K * base: flagged.append((t, chg, base))
    groups = []
    for t, chg, base in flagged:
        if groups and t - groups[-1][-1][0] == dt.timedelta(minutes=5) and (chg > 0) == (groups[-1][-1][1] > 0): groups[-1].append((t, chg, base))
        else: groups.append([(t, chg, base)])
    for g in groups:
        start = g[0][0]; end = g[-1][0] + dt.timedelta(minutes=5)   # 칸 t 의 변화 = t 시작 ~ t+5분 끝
        tot = 1.0
        for _, c, _ in g: tot *= 1 + c / 100
        tot = (tot - 1) * 100; base = sum(x[2] for x in g) / len(g)
        key = (SYM, start.strftime('%Y-%m-%dT%H:%M:%SZ'))
        if key in have: continue
        new.append({'symbol': SYM, 'start_utc': key[1], 'end_utc': end.strftime('%Y-%m-%dT%H:%M:%SZ'), 'chg_pct': f'{tot:.3f}',
                    'base_pct': f'{base:.4f}', 'ratio': f'{max(abs(x[1]) / x[2] for x in g):.1f}', 'bars': len(g),
                    'detected_utc': NOW.strftime('%Y-%m-%dT%H:%M:%SZ')})
        have.add(key)
if new or not old:
    os.makedirs(os.path.dirname(out_p), exist_ok=True)
    rows = sorted(old + new, key=lambda r: r['start_utc'])
    with open(out_p, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['symbol', 'start_utc', 'end_utc', 'chg_pct', 'base_pct', 'ratio', 'bars', 'detected_utc'])
        w.writeheader(); w.writerows(rows)
print(f'급변 탐지({SYM}, 평소의 {K:g}배): 판정한 날 {recent} · 새 급변 {len(new)}건')
for r in new: print(f"  {r['start_utc']}~{r['end_utc'][11:16]} {float(r['chg_pct']):+.2f}% (평소 {float(r['base_pct']):.3f}%의 {r['ratio']}배)")
