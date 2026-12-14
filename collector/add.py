#!/usr/bin/env python3
"""대시보드의 '기사 추가' 창으로 만든 GitHub 이슈를 읽어 기사를 넣는다.

    python3 add.py          # 열려 있는 '[기사 추가]' 이슈의 링크를 넣는다
    python3 add.py report   # 결과를 이슈에 댓글로 남기고 닫는다 (GH_TOKEN 필요)

저장소 주인이 만든 이슈만 읽는다.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from html.parser import HTMLParser

import collect

REPO = os.environ.get('GITHUB_REPOSITORY', 'kag-dev-ops/today-security')
OWNER = REPO.split('/')[0]
PREFIX = '[기사 추가]'
TOKEN = os.environ.get('GH_TOKEN', '')
RESULTS = collect.ROOT / 'work' / 'added.json'
SUBDOMAIN = re.compile(r'^(www|rss|biz|view|feeds|m)\.')

def api(path, data=None, method=None):
    headers = {'User-Agent': collect.AGENT, 'Accept': 'application/vnd.github+json'}
    if TOKEN:
        headers['Authorization'] = 'Bearer ' + TOKEN
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(f'https://api.github.com/repos/{REPO}{path}', data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)

def clean_url(url):
    parts = urllib.parse.urlsplit(url)
    query = '&'.join(p for p in parts.query.split('&') if p and not p.startswith('utm_'))
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, query, ''))

class Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta, self.title, self.in_title = {}, '', False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'title' and not self.title:
            self.in_title = True
        if tag == 'meta' and attrs.get('content'):
            self.meta.setdefault(attrs.get('property') or attrs.get('name') or '', attrs['content'])

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data

def source_name(url, site):
    host = SUBDOMAIN.sub('', urllib.parse.urlsplit(url).netloc.lower())
    for name, feed, _ in collect.FEEDS:
        if SUBDOMAIN.sub('', urllib.parse.urlsplit(feed).netloc) == host:
            return name
    return site or host

def read_page(url):
    raw = collect.fetch(url)
    found = re.search(rb'charset=["\']?([\w-]+)', raw[:4000])
    try:
        text = raw.decode(found.group(1).decode() if found else 'utf-8', 'replace')
    except LookupError:
        text = raw.decode('utf-8', 'replace')
    page = Meta()
    page.feed(text)
    meta = page.meta
    site = collect.clean(meta.get('og:site_name', ''))
    title = collect.clean(meta.get('og:title') or page.title)
    if site:
        title = re.sub(r'\s*[-|<>:]\s*' + re.escape(site) + r'$', '', title)
    if not title:
        raise ValueError('제목을 찾지 못함')
    return {
        'url': url, 'title': title, 'date': collect.to_date(meta.get('article:published_time', '')),
        'source': source_name(url, site), 'lang': 'ko' if re.search(r'[가-힣]', title) else 'en',
        'cves': sorted({c.upper() for c in collect.CVE.findall(title)}),
        'desc': collect.clean(meta.get('og:description', ''))[:300],
    }

def add(store, url):
    """기사를 넣거나, 이미 있으면 화면에 보이도록 다시 요약 대상으로 돌린다."""
    article = store['articles'].get(url)
    if article is None:
        article = store['articles'][url] = read_page(url)
        message = f"추가했습니다: {article['title']}"
    elif article.get('ai') and article.get('kind') in ('incident', 'patch'):
        return f"이미 목록에 있는 기사입니다: {article['title']}"
    else:
        if article.get('kind') == 'other':
            article.pop('kind', None)
        article.pop('ai', None)
        message = f"이미 수집한 기사라 다시 요약합니다: {article['title']}"
    article['manual'] = True
    return message + '\n\nAI 요약은 몇 분 뒤에 붙습니다.'

def main():
    store = collect.load_store()
    results, changed = [], False
    for issue in api('/issues?state=open&per_page=50'):
        if issue['user']['login'] != OWNER or not issue['title'].startswith(PREFIX) or 'pull_request' in issue:
            continue
        found = re.search(r'https?://[^\s<>"\']+', f"{issue.get('body') or ''} {issue['title']}")
        try:
            if not found:
                raise ValueError('기사 주소가 없음')
            message = add(store, clean_url(found.group(0)))
            changed = True
        except Exception as error:
            message = f'추가하지 못했습니다: {error}\n\n주소를 확인하고 다시 등록해 주세요.'
        results.append({'number': issue['number'], 'message': message})
        print(issue['number'], message.split('\n')[0])

    RESULTS.parent.mkdir(exist_ok=True)
    collect.save(RESULTS, json.dumps(results, ensure_ascii=False))
    if not changed:
        return
    store['collected_at'] = datetime.now(collect.KST).strftime('%Y-%m-%d %H:%M')
    collect.classify(store)
    collect.save(collect.STORE, json.dumps(store, ensure_ascii=False, indent=1))
    collect.publish(store, set(store.get('kev', [])), [])

def report():
    for result in json.loads(RESULTS.read_text(encoding='utf-8')):
        api(f"/issues/{result['number']}/comments", {'body': result['message']})
        api(f"/issues/{result['number']}", {'state': 'closed'}, 'PATCH')

if __name__ == '__main__':
    report() if sys.argv[1:] == ['report'] else main()
