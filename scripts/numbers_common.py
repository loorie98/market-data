"""data/ 수치 저장소 공통 도구 (2026-11-29, 원장님 지시로 신설 — 처음 이름 numbers/, 같은 날 data/로 바꿈)
설계: 프로젝트 claude/설계_2026-11-29_numbers폴더_수치저장소.md
원칙
- 한 수치 = 한 파일(CSV, 시각은 UTC)
- 덧붙이기만: 같은 날짜·같은 분의 값이 바뀌어 오면 지우지 않고 fetched_utc가 다른 새 줄로 남김(일봉)
- 계산값은 저장하지 않음(원자료만)
"""
import os, csv, io, json, time, datetime as dt
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUM = os.path.join(ROOT, 'data')   # 수치 저장소(2026-11-29 numbers/ → data/ 이름 변경)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'}
NOW = dt.datetime.now(dt.timezone.utc)
STAMP = NOW.strftime('%Y-%m-%dT%H:%M:%SZ')

# ---------- 일봉 대상 (야후 심볼 → 파일 이름, 설명) ----------
DAILY = {
    # 미국 지수
    '^NDX': ('NDX', '나스닥100 지수'), '^IXIC': ('IXIC', '나스닥 종합 지수'), '^GSPC': ('GSPC', 'S&P500 지수'),
    '^SOX': ('SOX', '필라델피아 반도체 지수'), '^RUT': ('RUT', '러셀2000 지수'), '^DJI': ('DJI', '다우 지수'),
    # 변동성
    '^VIX': ('VIX', 'VIX(S&P500 30일 내재변동성)'), '^VIX3M': ('VIX3M', 'VIX 3개월'), '^VIX1D': ('VIX1D', 'VIX 1일'),
    '^VXN': ('VXN', 'VXN(나스닥100 내재변동성)'),
    # 금리 지수(야후, ×10 아님: 수익률 % 그대로)
    '^TNX': ('TNX', '미 10년물 수익률(야후)'), '^IRX': ('IRX', '미 13주물 수익률(야후)'), '^FVX': ('FVX', '미 5년물 수익률(야후)'),
    # ETF·펀드
    'QQQ': ('QQQ', 'QQQ'), 'QQQM': ('QQQM', 'QQQM'), 'SPY': ('SPY', 'SPY'), 'SPYM': ('SPYM', 'SPYM'),
    'HYG': ('HYG', '하이일드 회사채 ETF'), 'IEF': ('IEF', '7-10년 국채 ETF'), 'VWEHX': ('VWEHX', '뱅가드 하이일드 펀드(장기 신용 대용)'),
    # 아시아·유럽
    '^KS11': ('KS11', '코스피'), '^KQ11': ('KQ11', '코스닥'), '^KS200': ('KS200', '코스피200'),
    '^N225': ('N225', '닛케이225'), '^HSI': ('HSI', '항셍'), '000001.SS': ('SSE', '상하이 종합'), '^TWII': ('TWII', '대만 가권'),
    '^GDAXI': ('GDAXI', '독일 DAX'), '^STOXX50E': ('STOXX50E', '유로스톡스50'),
    # 지수 선물(일봉)
    'NQ=F': ('NQ', '나스닥100 선물(연결)'), 'ES=F': ('ES', 'S&P500 선물(연결)'), 'RTY=F': ('RTY', '러셀2000 선물(연결)'),
    'YM=F': ('YM', '다우 선물(연결)'), 'NIY=F': ('NIY', '닛케이 엔화 선물(연결)'),
    'ZT=F': ('ZT', '미 2년물 국채 선물(가격)'), 'ZF=F': ('ZF', '미 5년물 국채 선물(가격)'), 'ZN=F': ('ZN', '미 10년물 국채 선물(가격)'),
    # 원자재·환율·코인
    'GC=F': ('GC', '금 선물'), 'SI=F': ('SI', '은 선물'), 'HG=F': ('HG', '구리 선물'), 'CL=F': ('CL', 'WTI 원유 선물'),
    'BZ=F': ('BZ', '브렌트 원유 선물'), 'DX-Y.NYB': ('DXY', '달러 지수'), 'KRW=X': ('KRW', '원/달러'), 'JPY=X': ('JPY', '엔/달러'),
    'BTC-USD': ('BTC', '비트코인'),
}
# 상위 15(2026-11-19 QQQ 비중) + 관심 종목 → data/daily/stocks/
STOCKS = {
    'AAPL': '애플', 'MSFT': '마이크로소프트', 'NVDA': '엔비디아', 'GOOGL': '알파벳(A)', 'AMZN': '아마존', 'AMD': 'AMD',
    'MU': '마이크론', 'TSLA': '테슬라', 'META': '메타', 'WMT': '월마트', 'AVGO': '브로드컴', 'SPCX': '스페이스X',
    'COST': '코스트코', 'CSCO': '시스코', 'PLTR': '팔란티어',
    'ANT': '앤트로픽(관심)', 'ORCL': '오라클(관심)', 'CRWV': '코어위브(관심)', 'TSM': 'TSMC ADR(관심)',
}
# 분봉 대상 (1-C 표) — 1분봉 매일, 5분봉·60분봉 예비
INTRA = {
    'NQ=F': 'NQ', 'ES=F': 'ES', 'QQQ': 'QQQ', 'SPY': 'SPY', '^KS11': 'KS11', '^KQ11': 'KQ11',
    'ZT=F': 'ZT', 'DX-Y.NYB': 'DXY',
}
PREPOST = {'QQQ', 'SPY'}          # 장 전·장 후 포함해서 받음(개별 종목 사건 분봉도)

def path(*p):
    full = os.path.join(NUM, *p); os.makedirs(os.path.dirname(full), exist_ok=True); return full

def get(url, params=None, retry=2, timeout=40):
    for i in range(retry + 1):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout)
            if r.status_code == 429 or r.status_code >= 500: raise requests.HTTPError(f'HTTP {r.status_code}')
            r.raise_for_status(); return r
        except Exception:
            if i == retry: raise
            time.sleep((3, 10, 20)[i])

def chart(sym, **params):
    """야후 차트 API → (meta, 행 목록[(ts, o, h, l, c, v)], events)"""
    params.setdefault('events', 'div,splits')
    j = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(sym)}', params=params).json()['chart']
    if j.get('error'): raise RuntimeError(str(j['error'])[:200])
    r = j['result'][0]; meta = r['meta']; ts = r.get('timestamp') or []
    q = (r.get('indicators', {}).get('quote') or [{}])[0]
    rows = []
    for i, t in enumerate(ts):
        c = (q.get('close') or [None] * len(ts))[i]
        if c is None: continue
        g = lambda k: (q.get(k) or [None] * len(ts))[i]
        rows.append((t, g('open'), g('high'), g('low'), c, g('volume')))
    return meta, rows, r.get('events') or {}

def num(x, nd=6):
    if x is None: return ''
    if isinstance(x, float) and x != x: return ''
    return f'{round(float(x), nd):.{nd}f}'.rstrip('0').rstrip('.')

def read_csv(p):
    if not os.path.exists(p): return []
    with open(p, newline='', encoding='utf-8') as f: return list(csv.DictReader(f))

def write_csv(p, cols, rows):
    tmp = p + '.tmp'
    with open(tmp, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    os.replace(tmp, p)

def merge_revisions(p, cols, key, new_rows, compare):
    """덧붙이기 병합: key가 처음이면 추가, 있으면 마지막 판과 compare 열이 다를 때만 새 줄 추가(옛 줄은 그대로).
    반환: (추가 줄 수, 고쳐진 줄 수)"""
    keys = (key,) if isinstance(key, str) else tuple(key)
    kf = lambda r: tuple(str(r.get(k, '')) for k in keys)
    old = read_csv(p); last = {}
    for r in old: last[kf(r)] = r
    add = rev = 0
    for r in new_rows:
        r = {c: ('' if r.get(c) is None else str(r.get(c))) for c in cols}
        k = kf(r); prev = last.get(k)
        if prev is None: old.append(r); last[k] = r; add += 1
        elif any(not same(prev.get(c, ''), r.get(c, '')) for c in compare): old.append(r); last[k] = r; rev += 1
    if add or rev or not os.path.exists(p):
        old.sort(key=lambda r: kf(r) + (r.get('fetched_utc', ''),))
        write_csv(p, cols, old)
    return add, rev

def same(a, b):
    if a == b: return True
    try:
        fa, fb = float(a), float(b)
        return abs(fa - fb) <= 1e-6 * max(1.0, abs(fa), abs(fb))
    except ValueError:
        return False

def merge_union(p, cols, key, new_rows):
    """분봉용: 같은 시각은 먼저 받은 값을 유지, 새 시각만 추가"""
    old = read_csv(p); seen = {r[key] for r in old}; add = 0
    for r in new_rows:
        if r[key] not in seen: old.append(r); seen.add(r[key]); add += 1
    if add:
        old.sort(key=lambda r: r[key]); write_csv(p, cols, old)
    return add
