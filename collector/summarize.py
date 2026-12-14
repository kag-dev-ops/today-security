#!/usr/bin/env python3
"""Claude 예약 작업이 요약할 글을 꺼내고(pending), 결과를 반영한다(apply).

    python3 summarize.py pending                # 요약할 글을 work/pending.json 에 쓴다
    python3 summarize.py apply work/result.json # 결과를 store.json 과 web/data.js 에 반영한다

API 를 부르지 않는다. 요약은 이 파일을 실행하는 Claude 가 직접 쓴다.
"""
import hashlib
import json
import sys
import time
import urllib.parse
import urllib.robotparser
from datetime import date, datetime, timedelta
from html.parser import HTMLParser

import collect

WORK = collect.ROOT / 'work'
LIMIT = 100
TYPES = ['개인정보 유출', '해킹·침해', '랜섬웨어', '디도스', '피싱·스미싱', '악성코드']


def article_id(url):
    return hashlib.sha1(url.encode()).hexdigest()[:12]


def waiting(store):
    since = (datetime.now(collect.KST).date() - timedelta(days=7)).isoformat()
    rows = [a for a in store['articles'].values()
            if not a.get('ai') and a['source'] != '보호나라' and (a.get('manual') or a['date'] >= since)]
    # 직접 등록한 글은 날짜가 오래돼도 먼저 요약한다
    return sorted(rows, key=lambda a: (a.get('manual', False), a['date']), reverse=True)[:LIMIT]


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth, self.text = 0, []

    def handle_starttag(self, tag, attrs):
        if tag == 'p':
            self.depth = 1

    def handle_endtag(self, tag):
        if tag == 'p':
            self.depth = 0
            self.text.append('\n')

    def handle_data(self, data):
        if self.depth:
            self.text.append(data)


ROBOTS = {}


def read_article(url):
    """요약할 때만 읽는 기사 본문. 저장소에는 남기지 않는다. 못 읽으면 빈 문자열."""
    host = '{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(url))
    try:
        if host not in ROBOTS:
            robots = urllib.robotparser.RobotFileParser()
            robots.parse(collect.fetch(host + '/robots.txt').decode('utf-8', 'replace').splitlines())
            ROBOTS[host] = robots
        if not ROBOTS[host].can_fetch(collect.AGENT, url):
            return ''
        parser = Paragraphs()
        parser.feed(collect.fetch(url).decode('utf-8', 'replace'))
        time.sleep(1)
    except Exception as error:
        print(f'본문을 못 읽음: {url} ({error})', file=sys.stderr)
        return ''
    lines = (' '.join(line.split()) for line in ''.join(parser.text).split('\n'))
    return '\n'.join(line for line in lines if len(line) > 30)[:3000]


def pending():
    store = collect.load_store()
    rows = waiting(store)
    descriptions = {}
    down = set(store.get('down', []))  # 시간 초과가 난 서버는 다시 읽지 않는다
    for _, url, _ in collect.FEEDS:  # 설명은 저장해 두지 않으므로 다시 읽는다
        host = urllib.parse.urlsplit(url).netloc
        if host in down:
            continue
        try:
            for _, link, _, desc in collect.read_feed(url):
                descriptions[link] = desc[:500]
        except Exception as error:
            print(f'설명을 못 읽음: {url} ({error})', file=sys.stderr)
            if 'timed out' in str(error):
                down.add(host)
    known = [{'id': x['id'], 'title': x['title'], 'org': x.get('org', '')}
             for x in store['incidents'].values()
             if any(store['articles'].get(u, {}).get('ai') for u in x['urls'])][-150:]
    articles = [{'id': article_id(a['url']), 'title': a['title'], 'date': a['date'], 'source': a['source'],
                 'description': descriptions.get(a['url']) or a.get('desc', ''), 'body': read_article(a['url']),
                 'manual': a.get('manual', False)} for a in rows]
    WORK.mkdir(exist_ok=True)
    collect.save(WORK / 'pending.json',
                 json.dumps({'known_incidents': known, 'articles': articles}, ensure_ascii=False, indent=1))
    print(f'요약할 글 {len(articles)}건 → {WORK / "pending.json"}')


def check(group):
    if group['kind'] not in ('incident', 'patch', 'other'):
        raise ValueError(f"kind 값이 잘못됨: {group['kind']}")
    for key in ('title', 'summary', 'org', 'scale', 'existing_id'):
        if not isinstance(group.get(key, ''), str):
            raise ValueError(f'{key} 는 문자열이어야 함')
    if group['kind'] == 'incident':
        if group['type'] not in TYPES or group['region'] not in ('kr', 'global'):
            raise ValueError(f"type/region 값이 잘못됨: {group['type']} / {group['region']}")
        if not group['title']:
            raise ValueError('사건에는 title 이 필요함')


def detach(store, article):
    """키워드 규칙이 만들어 둔 분류를 걷어낸다."""
    incident = store['incidents'].get(article.pop('inc', None))
    if incident:
        incident['urls'] = [u for u in incident['urls'] if u != article['url']]
        if not incident['urls']:
            del store['incidents'][incident['id']]
    article.pop('kind', None)


def set_titles(store, incident, korean):
    """영어 기사만 있는 사건은 원래 영어 제목을 두고, 한글 해석을 title_ko 에 넣는다."""
    linked = sorted((store['articles'][u] for u in incident['urls'] if u in store['articles']), key=lambda a: a['date'])
    if all(a['lang'] == 'en' for a in linked):
        incident.update(title=linked[0]['title'], title_ko=korean)
    else:
        incident.update(title=korean, title_ko='')


def merge(store, groups):
    by_id = {article_id(u): a for u, a in store['articles'].items() if a['source'] != '보호나라'}
    for group in groups:
        if isinstance(group.get('summary'), list):  # 개조식 항목은 줄바꿈으로 저장한다
            group['summary'] = '\n'.join(group['summary'])
        check(group)  # 하나라도 틀리면 아무것도 저장하지 않는다
    used, count = set(), 0
    for group in groups:
        members = []
        for i in group['article_ids']:
            if i in by_id and i not in used:
                used.add(i)
                members.append(by_id[i])
        if not members:
            continue
        count += len(members)
        members.sort(key=lambda a: a['date'])
        for article in members:
            detach(store, article)
        key = group.get('existing_id') if group.get('existing_id') in store['incidents'] else None
        for n, article in enumerate(members):
            article['ai'] = True
            article.pop('desc', None)  # 직접 등록한 글의 설명은 요약할 때까지만 둔다
            if group['kind'] == 'incident':
                fields = {k: group.get(k, '') for k in ('region', 'type', 'org', 'title', 'summary', 'scale')}
                collect.add_to_incident(store, article, {'id': key, **fields})
                key = article['inc']
                # 규칙이 먼저 만든 사건에 붙는 경우에도 AI 가 쓴 내용으로 바꾼다
                incident = store['incidents'][key]
                incident.update({k: v for k, v in fields.items() if v})
                set_titles(store, incident, fields['title'])
            else:
                # 같은 패치를 다룬 글은 첫 건만 패치 목록에 올린다
                article.update(kind=group['kind'] if n == 0 else 'other',
                               ko_title=group.get('title', ''), summary=group.get('summary', ''))
    return count


def apply(path):
    store = collect.load_store()
    with open(path, encoding='utf-8') as file:
        groups = json.load(file)['groups']
    count = merge(store, groups)
    # 요약할 새 글이 없어도 확인한 시각을 남긴다
    store['summarized_at'] = datetime.now(collect.KST).strftime('%Y-%m-%d %H:%M')
    collect.save(collect.STORE, json.dumps(store, ensure_ascii=False, indent=1))
    data = collect.publish(store, set(store.get('kev', [])), [])
    print(f"반영 {count}건 · 사건 {len(data['incidents'])} · 패치 {len(data['patches'])} · 남은 글 {len(waiting(store))}")


if __name__ == '__main__':
    if sys.argv[1:] == ['pending']:
        pending()
    elif len(sys.argv) == 3 and sys.argv[1] == 'apply':
        apply(sys.argv[2])
    else:
        sys.exit(__doc__)
