"""data/_목록.csv — 모든 수치 파일의 안내판 (매 수집 끝에 다시 만듦)
열: 파일, 설명, 출처, 줄수, 시작, 마지막, 마지막_받은시각
"""
import sys, os, csv, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numbers_common import *

DESC = {n: d for _, (n, d) in DAILY.items()}
FRED_D = {'BAMLH0A0HYM2': '하이일드 스프레드', 'BAMLH0A3HYC': 'CCC 스프레드', 'BAMLH0A1HYBB': 'BB 스프레드', 'BAMLC0A0CM': '투자등급 스프레드',
          'BAA10Y': 'Baa − 10년 국채', 'DGS2': '2년물 금리', 'DGS10': '10년물 금리', 'DTB3': '3개월물 금리', 'STLFSI4': '세인트루이스 금융스트레스(주간)',
          'WALCL': '연준 총자산(주간, 백만$)', 'WRESBAL': '지급준비금(주간, 백만$)', 'WTREGEN': 'TGA 재무부 통장(주간, 백만$)', 'RRPONTSYD': '역레포(일간, 십억$)',
          'RPONTSYD': '상설 레포 사용(십억$)', 'M2SL': 'M2(월간)', 'NFCI': '시카고 금융여건지수(주간, 과거값 개정됨)', 'SOFR': 'SOFR', 'IORB': '지준 이자율(IORB)',
          'DFEDTARU': '기준금리 상단', 'SAHMREALTIME': '샴 룰(월간)', 'ICSA': '신규 실업수당(주간)', 'T10YIE': '10년 기대인플레', 'T5YIE': '5년 기대인플레'}
FIXED = {
    'macro/treasury_par_yield.csv': ('미 재무부 공식 국채 수익률(만기별)', '재무부 Daily Treasury Par Yield'),
    'macro/rrp.csv': ('역레포 낙찰액(달러)', '뉴욕연은 API'),
    'sentiment/cnn_fear_greed_history.csv': ('CNN 공포탐욕 종합·세부 지표 일별 원값(약 1년, 회차마다 덧붙임)', 'CNN dataviz graphdata'),
    'sentiment/cnn_score_snapshots.csv': ('CNN 종합·세부 점수 — 수집 회차별 그때 값', 'CNN dataviz graphdata'),
    'sentiment/cnn_sub_scores.csv': ('CNN 세부 7개 점수 — 거래일별 마감 점수(확정·잠정 표시)', 'CNN(수집기가 매일 모음, 11/20~)'),
    'sentiment/putcall.csv': ('Cboe 풋/콜 비율(시장 전체·지수·ETP·주식 등)', 'Cboe 일일 통계'),
    'sentiment/vx_front.csv': ('VIX 선물 근월물 정산가', 'Cboe VX 과거 CSV'),
    'sentiment/vx_settlement.csv': ('VIX 선물 만기별 정산가(최근 5영업일씩)', 'Cboe 정산 CSV'),
    'options/qqq_spy_daily.csv': ('QQQ·SPY 옵션 자체 계산(감마 플립·풋 월·콜 월·Net GEX·풋/콜) — 수집 회차별 한 줄', '야후 옵션 목록 → 자체 계산(추정)'),
    'breadth/n100_breadth.csv': ('나스닥100 시장 폭(20·50·200일선 위 비율, 상승·하락 종목 수)', '야후 종목 일봉 → 자체 계산'),
    '_log/status.csv': ('collect_numbers.py 시세 수집 회차별 성공·실패', '자체'), '_log/collect_py_status.csv': ('collect.py(CNN·FRED·Cboe·옵션 등) 회차별 성공·실패', '자체'),
    '_log/migration_check.csv': ('옛 data/ 자료를 이 저장소로 옮길 때의 대조표(2026-11-29, 기록용)', '자체'),
}

def describe(rel):
    parts = rel.split('/')
    if rel in FIXED: return FIXED[rel]
    if parts[0] == 'daily' and parts[1] == 'stocks': t = parts[2][:-4]; return (f'{STOCKS.get(t, t)} 일봉(시가·고가·저가·종가·거래량)', '야후 차트 API')
    if parts[0] == 'daily' and parts[1] == '_events': return (f'{parts[2][:-4]} 배당·액면분할', '야후 차트 API')
    if parts[0] == 'daily': n = parts[1][:-4]; return (f'{DESC.get(n, n)} 일봉(시가·고가·저가·종가·거래량)', '야후 차트 API')
    if parts[0] == 'intraday': return (f'{parts[2]} {parts[1]}봉 ({parts[3][:-4]})', '야후 차트 API')
    if parts[0] == 'macro' and parts[1] == 'fred': s = parts[2][:-4]; return (FRED_D.get(s, s), f'FRED {s}')
    if parts[0] == 'manual':
        m = {r['file']: r['설명'] for r in read_csv(path('manual', '_설명.csv'))}
        return (m.get(parts[1], parts[1]) + ' — 손으로 적던 기록', '보고서 작업 중 기사·화면 확인')
    return ('', '')

rows = []
for f in sorted(glob.glob(os.path.join(NUM, '**', '*.csv'), recursive=True)):
    rel = os.path.relpath(f, NUM).replace(os.sep, '/')
    if rel in ('_목록.csv', 'manual/_설명.csv'): continue
    if rel.startswith('intraday/'):
        continue                                        # 분봉은 날짜 파일이 많아 묶어서 아래에
    data = read_csv(f); k = list(data[0].keys())[0] if data else ''
    vals = [r[k] for r in data if r.get(k)]
    d, s = describe(rel)
    rows.append({'파일': rel, '설명': d, '출처': s, '줄수': len(data), '시작': min(vals) if vals else '', '마지막': max(vals) if vals else '',
                 '마지막_받은시각': max((r.get('fetched_utc', '') for r in data), default='')})
for itv in ('1m', '5m', '60m'):
    for name in sorted(os.listdir(os.path.join(NUM, 'intraday', itv))) if os.path.isdir(os.path.join(NUM, 'intraday', itv)) else []:
        fs = sorted(glob.glob(os.path.join(NUM, 'intraday', itv, name, '*.csv')))
        if not fs: continue
        n = sum(max(0, sum(1 for _ in open(x)) - 1) for x in fs)
        first = read_csv(fs[0]); last = read_csv(fs[-1])
        rows.append({'파일': f'intraday/{itv}/{name}/', '설명': f'{name} {itv}봉 — 파일 {len(fs)}개(1분봉=UTC 날짜별, 5분봉=월별, 60분봉=연도별)',
                     '출처': '야후 차트 API', '줄수': n, '시작': first[0]['ts_utc'] if first else '', '마지막': last[-1]['ts_utc'] if last else '', '마지막_받은시각': ''})
write_csv(os.path.join(NUM, '_목록.csv'), ['파일', '설명', '출처', '줄수', '시작', '마지막', '마지막_받은시각'], rows)
print('목록', len(rows), '항목')
