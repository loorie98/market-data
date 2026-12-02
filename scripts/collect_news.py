"""뉴스 취합 1단계 — 무료 출처 기사·공시를 받아 data/news/ 에 쌓는다 (2026-12-02 원장님 지시로 구현 시작)
설계: 프로젝트 claude/설계확정_2026-11-29_뉴스취합.md (출처·시각 단계·키 유출 방지)
- 받은 그대로만 저장: 기사 시각은 출처가 준 시각(UTC). 시각이 없으면 비워 둠(다른 시각으로 채우지 않음)
- 출처(코드 쪽, GitHub 자동 수집):
    yahoo      야후 파이낸스 뉴스 검색(종목별)                 시각 단계 5(추정)
    marketwatch 마켓워치 속보 RSS(mw_bulletins)               5
    fed        연준 보도자료 RSS(press_all)                    1(공식)
    sec        SEC 공시 접수 시각(8-K·6-K) — GitHub 서버에서 403이라 실행 안 함(예약 작업 WebFetch로)  2(접수 시각)
    finnhub    Finnhub 시장 일반 뉴스 + 회사 뉴스               5 (키: GitHub Secrets FINNHUB_API_KEY — 워크플로 env에 있어야 함)
- 저장:
    data/news/articles/<발행 UTC 날짜>.csv : id,published_utc,source,publisher,title,url,tickers,time_stage,fetched_utc
        id = 출처 + 출처 고유번호(없으면 주소) — 같은 id는 한 번만(제목·시각이 바뀌면 새 줄로 추가)
    data/news/sec_filings.csv : accession,ticker,cik,form,items,accepted_utc,filing_date,url,fetched_utc
    data/_log/news_status.csv : run_utc,detail(JSON: 출처별 ok 건수 / fail 사유) → run_alerts.py 가 읽어 경고
- 키: 요청 머리글(X-Finnhub-Token)로만 보냄. 주소·머리글·오류 문구에 키가 남지 않게 _clean 으로 가림. 저장 전 secret_guard 가 한 번 더 검사
"""
import os, sys, io, csv, json, re, time, hashlib, datetime as dt, email.utils
import xml.etree.ElementTree as ET
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numbers_common import NUM, STOCKS

NOW = dt.datetime.now(dt.timezone.utc)
FETCHED = NOW.strftime('%Y-%m-%dT%H:%M:%SZ')
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'}
SEC_UA = {'User-Agent': 'loorie98 actions@users.noreply.github.com', 'Accept-Encoding': 'gzip, deflate'}   # SEC 요구: 연락처 있는 User-Agent
FKEY = os.environ.get('FINNHUB_API_KEY') or ''
SECRETS = [k for k in (FKEY, os.environ.get('FRED_API_KEY') or '') if len(k) >= 8]
NEWS = os.path.join(NUM, 'news')
ACOLS = ['id', 'published_utc', 'source', 'publisher', 'title', 'url', 'tickers', 'time_stage', 'fetched_utc']
SCOLS = ['accession', 'ticker', 'cik', 'form', 'items', 'accepted_utc', 'filing_date', 'url', 'fetched_utc']
detail = {}

def _clean(e):
    t = re.sub(r'(token=)[^&\s\'"]+', r'\1***', str(e))
    for k in SECRETS: t = t.replace(k, '***')
    return t[:200]
def get(url, headers=UA, params=None, retry=2, timeout=30):
    for i in range(retry + 1):
        try:
            r = requests.get(url, headers=headers, params=params, timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504) and i < retry: time.sleep(5 * (i + 1)); continue
            r.raise_for_status(); return r
        except (requests.ConnectionError, requests.Timeout):
            if i == retry: raise
            time.sleep(5 * (i + 1))
def iso(t): return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
def from_unix(s):
    try: return iso(dt.datetime.fromtimestamp(int(s), dt.timezone.utc)) if s else ''
    except Exception: return ''
def from_rfc822(s):
    try: return iso(email.utils.parsedate_to_datetime(s)) if s else ''
    except Exception: return ''
def ok(src, item, n): detail.setdefault(src, {})[item] = f'ok {n}'
def fail(src, item, e): detail.setdefault(src, {})[item] = 'fail ' + _clean(f'{type(e).__name__}: {e}' if isinstance(e, Exception) else e)

articles = []   # dict rows
def add(src, uid, published, publisher, title, url, tickers, stage):
    title = ' '.join(str(title or '').split())
    if not title: return
    articles.append({'id': f'{src}:{uid or url}', 'published_utc': published, 'source': src, 'publisher': publisher or '',
                     'title': title, 'url': url or '', 'tickers': ' '.join(tickers or []), 'time_stage': stage, 'fetched_utc': FETCHED})

# 1) 야후 뉴스 검색 — 종목별 + 시장 전체 검색어
YQ = list(STOCKS) + ['NQ=F', '^IXIC']
def yahoo():
    for q in YQ:
        try:
            j = get('https://query1.finance.yahoo.com/v1/finance/search', params={'q': q, 'newsCount': 20, 'quotesCount': 0}).json()
            n = 0
            for a in j.get('news', []):
                add('yahoo', a.get('uuid'), from_unix(a.get('providerPublishTime')), a.get('publisher'), a.get('title'), a.get('link'),
                    a.get('relatedTickers') or [q], 5); n += 1
            ok('news_yahoo', q, n)
        except Exception as e: fail('news_yahoo', q, e)
        time.sleep(0.3)

# 2) RSS — 마켓워치 속보, 연준 보도자료
RSS = {'news_marketwatch': ('marketwatch', 'https://feeds.content.dowjones.io/public/rss/mw_bulletins', 5),
       'news_fed': ('fed', 'https://www.federalreserve.gov/feeds/press_all.xml', 1)}
def rss():
    for key, (src, url, stage) in RSS.items():
        try:
            root = ET.fromstring(get(url).content)
            n = 0
            for it in root.iter('item'):
                g = lambda tag: (it.findtext(tag) or '').strip()
                add(src, g('guid') or g('link'), from_rfc822(g('pubDate')), 'MarketWatch' if src == 'marketwatch' else 'Federal Reserve',
                    g('title'), g('link'), [], stage); n += 1
            if n == 0: raise ValueError('항목 0개(형식 바뀜?)')
            ok(key, 'rss', n)
        except Exception as e: fail(key, 'rss', e)

# 3) Finnhub — 시장 일반 뉴스 + 회사 뉴스(최근 3일)
def finnhub():
    if not FKEY:
        fail('news_finnhub', 'key', 'FINNHUB_API_KEY 없음 — .github/workflows/collect.yml 의 env 에 FINNHUB_API_KEY 줄 추가 필요(원장님)'); return
    h = dict(UA, **{'X-Finnhub-Token': FKEY})
    base = 'https://finnhub.io/api/v1/'
    try:
        n = 0
        for a in get(base + 'news', headers=h, params={'category': 'general'}).json():
            add('finnhub', a.get('id'), from_unix(a.get('datetime')), a.get('source'), a.get('headline'), a.get('url'),
                [x for x in (a.get('related') or '').split(',') if x], 5); n += 1
        ok('news_finnhub', 'general', n)
    except Exception as e: fail('news_finnhub', 'general', e)
    fr, to = (NOW - dt.timedelta(days=3)).strftime('%Y-%m-%d'), NOW.strftime('%Y-%m-%d')
    for t in STOCKS:
        try:
            n = 0
            for a in get(base + 'company-news', headers=h, params={'symbol': t, 'from': fr, 'to': to}).json():
                add('finnhub', a.get('id'), from_unix(a.get('datetime')), a.get('source'), a.get('headline'), a.get('url'),
                    [x for x in (a.get('related') or t).split(',') if x], 5); n += 1
            ok('news_finnhub', t, n)
        except Exception as e: fail('news_finnhub', t, e)
        time.sleep(1.1)                       # 무료 분당 60회

# 4) SEC — 8-K(미국)·6-K(해외 상장 TSM 등) 접수 시각. 비상장(ANT 등)은 CIK 없음 → 건너뜀(실패 아님)
sec_rows = []
# 회사 번호(CIK) — 2026-12-02 첫 실행에서 www.sec.gov 회사 목록이 403이라 미리 적어 둠. 받은 공시 묶음의 tickers 에 그 종목이 있을 때만 씀(번호가 틀리면 버림)
CIK = {'AAPL': '0000320193', 'MSFT': '0000789019', 'NVDA': '0001045810', 'GOOGL': '0001652044', 'AMZN': '0001018724', 'AMD': '0000002488',
       'MU': '0000723125', 'TSLA': '0001318605', 'META': '0001326801', 'WMT': '0000104169', 'AVGO': '0001730168', 'COST': '0000909832',
       'CSCO': '0000858877', 'PLTR': '0001321655', 'ORCL': '0001341439', 'CRWV': '0001769628', 'TSM': '0001046179'}
def sec():
    tick = dict(CIK)
    try: tick.update({v['ticker'].upper(): str(v['cik_str']).zfill(10) for v in get('https://www.sec.gov/files/company_tickers.json', headers=SEC_UA, retry=0).json().values() if v['ticker'].upper() in STOCKS})
    except Exception as e: detail.setdefault('news_sec', {})['tickers'] = 'ok 회사 목록 못 받음 → 미리 적어 둔 번호 사용 (' + _clean(e)[:80] + ')'
    for t in STOCKS:
        cik = tick.get(t)
        if not cik: detail.setdefault('news_sec', {})[t] = 'ok 0 (SEC 번호 없음 — 비상장 또는 미확인)'; continue
        try:
            j = get(f'https://data.sec.gov/submissions/CIK{cik}.json', headers=SEC_UA).json()
            if t not in [x.upper() for x in j.get('tickers', [])]: raise ValueError(f"번호 {cik} 의 종목이 {j.get('tickers')} — {t} 아님")
            r = j['filings']['recent']; n = 0
            for i in range(min(len(r['form']), 60)):
                if r['form'][i] not in ('8-K', '8-K/A', '6-K', '6-K/A'): continue
                acc = r['accessionNumber'][i]
                sec_rows.append({'accession': acc, 'ticker': t, 'cik': cik, 'form': r['form'][i], 'items': r.get('items', [''] * 999)[i] or '',
                                 'accepted_utc': (r['acceptanceDateTime'][i] or '')[:19].replace('.000', '') + 'Z' if r['acceptanceDateTime'][i] else '',
                                 'filing_date': r['filingDate'][i],
                                 'url': f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{r['primaryDocument'][i]}",
                                 'fetched_utc': FETCHED}); n += 1
            ok('news_sec', t, n)
        except Exception as e: fail('news_sec', t, e)
        time.sleep(0.2)                       # SEC: 초당 10회 이하

def read(p):
    try: return list(csv.DictReader(open(p, encoding='utf-8')))
    except FileNotFoundError: return []
def write(p, cols, rows):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)

def save_articles():
    by_day = {}
    for a in articles:
        day = a['published_utc'][:10] or 'unknown_time'          # 시각 없는 기사는 따로(날짜를 지어내지 않음)
        by_day.setdefault(day, []).append(a)
    added = 0
    for day, rows in by_day.items():
        p = os.path.join(NEWS, 'articles', f'{day}.csv'); old = read(p)
        last = {r['id']: r for r in old}
        for r in rows:
            prev = last.get(r['id'])
            if prev and prev['title'] == r['title'] and prev['published_utc'] == r['published_utc']: continue
            old.append(r); last[r['id']] = r; added += 1
        old.sort(key=lambda r: (r['published_utc'], r['fetched_utc']))
        write(p, ACOLS, old)
    return added
def save_sec():
    p = os.path.join(NEWS, 'sec_filings.csv'); old = read(p); have = {r['accession'] for r in old}
    new = [r for r in sec_rows if r['accession'] not in have]
    if new or not old:
        old += new; old.sort(key=lambda r: r['accepted_utc']); write(p, SCOLS, old)
    return len(new)

if __name__ == '__main__':
    # SEC는 GitHub 서버에서 403(2026-12-02 두 번 시험: 회사 목록·공시 묶음 모두) → 코드 수집에서 뺀. 공시 접수 시각은 예약 작업(Claude WebFetch)이 확인
    for f in (yahoo, rss, finnhub):
        try: f()
        except Exception as e: fail('news_' + f.__name__, 'all', e)
    na, ns = save_articles(), save_sec()
    p = os.path.join(NUM, '_log', 'news_status.csv'); exists = os.path.exists(p)
    with open(p, 'a', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        if not exists: w.writerow(['run_utc', 'articles_added', 'sec_added', 'detail'])
        w.writerow([FETCHED, na, ns, json.dumps(detail, ensure_ascii=False)])
    bad = {s: {k: v for k, v in d.items() if v.startswith('fail')} for s, d in detail.items()}
    print(f'뉴스: 기사 새로 {na}줄 · SEC 공시 새로 {ns}건 · 실패 {sum(len(v) for v in bad.values())}건')
    for s, d in bad.items():
        for k, v in d.items(): print(f'  {s} {k}: {v}')
