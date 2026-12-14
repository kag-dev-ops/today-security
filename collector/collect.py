#!/usr/bin/env python3
"""보안 뉴스와 보호나라 공지를 모아 web/data.js 를 만든다.

    python3 collect.py            # 새 글만 수집해서 누적
    python3 collect.py --rebuild  # 저장된 글을 처음부터 다시 분류

분류는 키워드 규칙으로 한다. 요약과 정확한 묶기는 summarize.py 가 맡는다.
"""
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import rules

ROOT = Path(__file__).resolve().parent
STORE = ROOT / 'store.json'
OUTPUT = ROOT.parent / 'web' / 'data.js'
KST = timezone(timedelta(hours=9))
AGENT = 'security-trend-collector/0.1'
KEEP_DAYS = 400
MAX_BYTES = 8_000_000

# (이름, 주소, 언어). Google 뉴스 RSS 는 개인 리더 외 이용을 금지해 넣지 않는다.
FEEDS = [
    ('데일리시큐', 'https://www.dailysecu.com/rss/allArticle.xml', 'ko'),
    ('데일리시큐', 'https://www.dailysecu.com/rss/S1N2.xml', 'ko'),
    ('보안뉴스', 'https://www.boannews.com/rss/allArticle.xml', 'ko'),
    ('전자신문', 'https://rss.etnews.com/04046.xml', 'ko'),
    ('전자신문', 'https://rss.etnews.com/Section902.xml', 'ko'),
    ('ZDNet Korea', 'https://zdnet.co.kr/feed', 'ko'),
    ('IT조선', 'https://it.chosun.com/rss/allArticle.xml', 'ko'),
    # 종이신문 배달이 되는 일간지·경제지. 전체 기사 RSS 는 빨리 밀려나 분야별 RSS 를 쓴다.
    ('조선일보', 'https://www.chosun.com/arc/outboundfeeds/rss/category/national/?outputType=xml', 'ko'),
    ('조선일보', 'https://www.chosun.com/arc/outboundfeeds/rss/category/economy/?outputType=xml', 'ko'),
    ('동아일보', 'https://rss.donga.com/national.xml', 'ko'),
    ('동아일보', 'https://rss.donga.com/economy.xml', 'ko'),
    ('동아일보', 'https://rss.donga.com/science.xml', 'ko'),
    ('IT동아', 'https://it.donga.com/feeds/rss/', 'ko'),
    ('경향신문', 'https://www.khan.co.kr/rss/rssdata/society_news.xml', 'ko'),
    ('경향신문', 'https://www.khan.co.kr/rss/rssdata/economy_news.xml', 'ko'),
    ('경향신문', 'https://www.khan.co.kr/rss/rssdata/it_news.xml', 'ko'),
    ('국민일보', 'https://www.kmib.co.kr/rss/data/kmibSocRss.xml', 'ko'),
    ('국민일보', 'https://www.kmib.co.kr/rss/data/kmibEcoRss.xml', 'ko'),
    ('서울신문', 'https://www.seoul.co.kr/xml/rss/rss_society.xml', 'ko'),
    ('서울신문', 'https://www.seoul.co.kr/xml/rss/rss_economy.xml', 'ko'),
    ('세계일보', 'https://www.segye.com/Articles/RSSList/segye_society.xml', 'ko'),
    ('세계일보', 'https://www.segye.com/Articles/RSSList/segye_economy.xml', 'ko'),
    ('매일경제', 'https://www.mk.co.kr/rss/50300009/', 'ko'),
    ('매일경제', 'https://www.mk.co.kr/rss/50400012/', 'ko'),
    ('매일경제', 'https://www.mk.co.kr/rss/30100041/', 'ko'),
    ('한국경제', 'https://www.hankyung.com/feed/it', 'ko'),
    ('한국경제', 'https://www.hankyung.com/feed/society', 'ko'),
    ('서울경제', 'https://www.sedaily.com/rss/society', 'ko'),
    ('서울경제', 'https://www.sedaily.com/rss/finance', 'ko'),
    ('서울경제', 'https://www.sedaily.com/rss/newsall', 'ko'),
    ('머니투데이', 'https://rss.mt.co.kr/mt_news.xml', 'ko'),
    ('파이낸셜뉴스', 'https://www.fnnews.com/rss/r20/fn_realnews_it.xml', 'ko'),
    ('파이낸셜뉴스', 'https://www.fnnews.com/rss/r20/fn_realnews_society.xml', 'ko'),
    ('아시아경제', 'https://view.asiae.co.kr/rss/industry-IT.htm', 'ko'),
    ('아시아경제', 'https://view.asiae.co.kr/rss/society.htm', 'ko'),
    ('헤럴드경제', 'https://biz.heraldcorp.com/rss/google/it', 'ko'),
    ('헤럴드경제', 'https://biz.heraldcorp.com/rss/google/society', 'ko'),
    ('이데일리', 'http://rss.edaily.co.kr/edaily_news.xml', 'ko'),
    ('아주경제', 'https://www.ajunews.com/rss/industry.xml', 'ko'),
    ('아주경제', 'https://www.ajunews.com/rss/society.xml', 'ko'),
    ('The Hacker News', 'https://feeds.feedburner.com/TheHackersNews', 'en'),
    ('BleepingComputer', 'https://www.bleepingcomputer.com/feed/', 'en'),
]
BOHO = 'https://www.boho.or.kr/kr/rss.do?bbsId=B0000133'
KEV = 'https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json'
CVE = re.compile(r'CVE-\d{4}-\d{4,}', re.I)


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': AGENT})
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read(MAX_BYTES)


def clean(text):
    text = re.sub(r'<[^>]+>', ' ', html.unescape(text or ''))
    return re.sub(r'\s+', ' ', text).strip()


def to_date(text):
    text = (text or '').strip()
    if re.match(r'\d{4}-\d{2}-\d{2}', text):
        return text[:10]
    try:
        return parsedate_to_datetime(text).astimezone(KST).date().isoformat()
    except (TypeError, ValueError):
        return datetime.now(KST).date().isoformat()


def read_feed(url):
    raw = fetch(url).lstrip()
    if b'<!DOCTYPE' in raw[:2000] or b'<!ENTITY' in raw[:2000]:
        raise ValueError('RSS 가 아닌 응답')
    for item in ET.fromstring(raw).findall('.//item'):
        title = clean(item.findtext('title'))
        link = (item.findtext('link') or '').strip()
        if title and link.startswith(('http://', 'https://')):
            yield title, link, to_date(item.findtext('pubDate')), clean(item.findtext('description'))


def load_store():
    if STORE.exists():
        return json.loads(STORE.read_text(encoding='utf-8'))
    return {'articles': {}, 'incidents': {}, 'since': datetime.now(KST).date().isoformat()}


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(text, encoding='utf-8')
    tmp.replace(path)


def gather(store):
    """새 글을 store 에 넣고, 실패한 출처를 돌려준다. 기사 설명은 저장하지 않는다."""
    failed, down = [], set()
    for name, url, lang in FEEDS:
        host = urllib.parse.urlsplit(url).netloc
        if host in down:  # 시간 초과가 난 서버는 다시 시도하지 않고 이번 실행에서 뺀다
            continue
        try:
            for title, link, date, desc in read_feed(url):
                if link in store['articles'] or not rules.is_relevant(title, lang):
                    continue
                store['articles'][link] = {
                    'url': link, 'title': title, 'date': date, 'source': name, 'lang': lang,
                    'cves': sorted({c.upper() for c in CVE.findall(title + ' ' + desc)}),
                }
        except Exception as error:  # 한 출처가 실패해도 나머지는 계속
            failed.append(f'{name}: {error}')
            if 'timed out' in str(error):
                down.add(host)
    store['down'] = sorted(down)

    try:
        for title, link, date, _ in read_feed(BOHO):
            if link in store['articles']:
                continue
            try:
                page = fetch(link).decode('utf-8', 'replace')
                cves = sorted({c.upper() for c in CVE.findall(page)})
                time.sleep(1)
            except Exception as error:
                failed.append(f'보호나라 본문: {error}')
                continue  # 다음 실행에서 다시 시도
            store['articles'][link] = {
                'url': link, 'title': title, 'date': date, 'source': '보호나라', 'lang': 'ko', 'cves': cves,
            }
    except Exception as error:
        failed.append(f'보호나라: {error}')
    return failed


def classify(store):
    """새 글은 일단 키워드 규칙으로 분류한다. 요약은 summarize.py 로 나중에 덧붙인다."""
    pending = sorted(
        (a for a in store['articles'].values() if 'kind' not in a and a['source'] != '보호나라'),
        key=lambda a: a['date'])
    rules.classify(store, pending)


def add_to_incident(store, article, fields):
    """article 을 사건에 붙인다. fields['id'] 가 없으면 새 사건."""
    key = fields.get('id') or hashlib.sha1(article['url'].encode()).hexdigest()[:10]
    incident = store['incidents'].get(key)
    if incident is None:
        incident = store['incidents'][key] = {**fields, 'id': key, 'date': article['date'], 'urls': []}
    incident['date'] = min(incident['date'], article['date'])
    incident['urls'].append(article['url'])
    if not incident.get('scale'):
        incident['scale'] = fields.get('scale', '')
    article.update(kind='incident', inc=key)


def patch_entry(article, kev):
    boho = article['source'] == '보호나라'
    title = article['title']  # 영어 제목은 그대로 두고 해석은 따로 보여준다
    if boho:
        kind = '보안 패치' if re.search(r'업데이트|패치|취약점', title) else '주의 권고'
        vendor = rules.vendor(title)
        if vendor == '기타' and ' 제품' in title:
            vendor = title.split(' 제품')[0]
    else:
        kind, vendor = '보안 패치', rules.vendor(article['title'])
    return {
        'date': article['date'], 'kind': kind, 'vendor': vendor, 'title': title, 'title_ko': article.get('ko_title', '') if article['lang'] == 'en' else '',
        'url': article['url'], 'source': article['source'], 'summary': article.get('summary', ''),
        'exploited': any(c in kev for c in article['cves']),
    }


def publish(store, kev, failed):
    articles = store['articles']
    incidents = []
    for incident in store['incidents'].values():
        linked = sorted((articles[u] for u in incident['urls'] if u in articles), key=lambda a: a['date'], reverse=True)
        if not linked:
            continue
        incidents.append({
            **{k: incident.get(k, '') for k in ('id', 'region', 'type', 'org', 'date', 'title', 'title_ko', 'summary', 'scale')},
            'articles': len(linked),
            'links': [{'title': a['title'], 'url': a['url'], 'source': a['source']} for a in linked[:5]],
        })
    incidents.sort(key=lambda x: (x['date'], x['articles']), reverse=True)
    patches = [patch_entry(a, kev) for a in articles.values() if a['source'] == '보호나라' or a.get('kind') == 'patch']
    patches.sort(key=lambda p: (p['date'], p['source'] == '보호나라'), reverse=True)
    now = datetime.now(KST)
    data = {
        'today': now.date().isoformat(), 'since': store['since'],
        'collected': store.get('collected_at', ''), 'summarized': store.get('summarized_at', ''),
        'ai': any(a.get('ai') for a in articles.values()), 'failed': len(failed),
        'incidents': incidents, 'patches': patches,
    }
    save(OUTPUT, 'window.DATA = ' + json.dumps(data, ensure_ascii=False) + ';\n')
    return data


def main():
    store = load_store()
    if '--rebuild' in sys.argv:
        store['incidents'] = {}
        for a in store['articles'].values():
            for k in ('kind', 'inc', 'ai', 'ko_title', 'summary'):
                a.pop(k, None)

    before = len(store['articles'])
    failed = gather(store)
    added = len(store['articles']) - before
    store['collected_at'] = datetime.now(KST).strftime('%Y-%m-%d %H:%M')
    classify(store)

    cutoff = (datetime.now(KST) - timedelta(days=KEEP_DAYS)).date().isoformat()
    store['articles'] = {u: a for u, a in store['articles'].items() if a['date'] >= cutoff}
    store['incidents'] = {k: v for k, v in store['incidents'].items() if any(u in store['articles'] for u in v['urls'])}
    try:
        store['kev'] = sorted(v['cveID'] for v in json.loads(fetch(KEV))['vulnerabilities'])
    except Exception as error:
        failed.append(f'CISA KEV: {error}')

    save(STORE, json.dumps(store, ensure_ascii=False, indent=1))
    data = publish(store, set(store.get('kev', [])), failed)
    for line in failed:
        print('실패:', line, file=sys.stderr)
    print(f"새 글 {added}건 · 누적 글 {len(store['articles'])} · "
          f"사건 {len(data['incidents'])} · 패치 {len(data['patches'])}")
    # 모든 뉴스 출처가 실패하면 자동 실행에서 알 수 있게 오류로 끝낸다
    sys.exit(1 if len(failed) > len(FEEDS) else 0)


if __name__ == '__main__':
    sys.modules.setdefault('collect', sys.modules[__name__])
    main()
