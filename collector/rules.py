"""AI 없이 제목 키워드만으로 분류하고 묶는다."""
import re
from datetime import date

INCIDENT = {
    'ko': re.compile(r'유출|해킹|랜섬웨어|디도스|DDoS|침해|탈취|악성코드|피싱|스미싱|사이버 ?공격|무단 ?접속', re.I),
    'en': re.compile(r'breach|hacked|ransomware|data leak|leaked|stolen|steals?\b|ddos|phishing|cyber ?attack|compromised', re.I),
}
PATCH = re.compile(r'취약점|패치|보안 ?업데이트|제로데이|CVE-\d|\bpatch|\bflaws?\b|vulnerabilit|zero-day', re.I)
# 사건 보도가 아닌 글 (행사, 홍보, 정책, 분석 기고 등)
NOISE = re.compile(
    r'세미나|웨비나|컨퍼런스|포럼|박람회|출시|MOU|업무협약|협약|수상|선정|채용|모집|칼럼|기고|인터뷰|'
    r'법안|개정안|토론회|캠페인|솔루션|특강|아카데미|대회|전망|기획|연재|신제품|투자 유치|웨비나|'
    r'상장|급증|모의해킹|지원 가동|대응 착수|산업시설 비상|꿈나무|학생|보상 프로그램|'
    r'자금[^,…]{0,6}(유출|탈출)|순유출|'  # 돈이 빠져나간다는 경제 기사
    r'\bwebinar\b|\bhow to\b|\bweekly\b|recap', re.I)
FOREIGN = re.compile(r'^(美|日|中|英)|일본|미국|중국|영국|유럽|프랑스|독일|체코|러시아|인도\b|대만|호주|캐나다|베트남|태국|싱가포르|글로벌 ')
DOMESTIC = re.compile(r'국내|한국|韓')
GENERIC = {
    '해킹', '개인정보', '유출', '랜섬웨어', '사이버', '사이버공격', '보안', '정부', '경찰', '국내', '해외', 'ai', '또', '잇단', '대규모',
    '고객', '회원', '북한', '中', '美', '日', '英', '중국', '미국', '일본', '영국', '단독', '속보', '피싱', '스미싱', '악성코드', '디도스',
    '데이터', '정보', '공격', '해커', '긴급', '최근', '올해', '기업', '소개팅', '전자금융', '알뜰폰', '공영장례', '체코', '태국', '대만', '더스트아이', '랜섬', '병원', '대학', '협회', '쇼핑몰',
    'the', 'a', 'new', 'hackers', 'how', 'why', 'us',
}
SCALE = re.compile(r'(?:약\s*)?\d[\d,.]*\s*(?:억|만|천)?(?:\s*\d[\d,]*)?\s*(?:만\s*)?(?:명|건)')
VENDORS = [
    ('Microsoft', r'microsoft|마이크로소프트|\bMS\b|windows|윈도우|exchange|sharepoint|\bIIS|ASP\.NET'),
    ('Apple', r'apple|애플|\biOS\b|macOS|아이폰'),
    ('Google', r'google|구글|chrome|크롬|android|안드로이드'),
    ('Cisco', r'cisco|시스코'), ('Fortinet', r'forti|포티'), ('Citrix', r'citrix|netscaler|시트릭스'),
    ('Adobe', r'adobe|어도비'), ('VMware', r'vmware'), ('Oracle', r'oracle|오라클'), ('SAP', r'\bSAP\b'),
    ('Ivanti', r'ivanti|이반티'), ('Palo Alto', r'palo alto|팔로알토'), ('F5', r'\bF5\b|BIG-IP'),
    ('Linux', r'linux|리눅스'), ('WordPress', r'wordpress|워드프레스'), ('Apache', r'apache|아파치'),
    ('Samsung', r'samsung|삼성'), ('ipTIME', r'iptime'), ('TP-Link', r'tp-link'), ('ASUS', r'\basus\b'),
    ('Synology', r'synology|시놀로지'), ('QNAP', r'qnap'),
]


def is_relevant(title, lang):
    return bool((INCIDENT[lang].search(title) or PATCH.search(title)) and not NOISE.search(title))


def vendor(title):
    return next((name for name, pattern in VENDORS if re.search(pattern, title, re.I)), '기타')


def incident_type(title):
    for name, pattern in (
        ('랜섬웨어', r'랜섬웨어|ransomware'),
        ('디도스', r'디도스|ddos'),
        ('피싱·스미싱', r'피싱|스미싱|phishing'),
        ('개인정보 유출', r'유출|개인정보|주민등록번호|data breach|leak'),
        ('악성코드', r'악성코드|malware|backdoor|trojan'),
    ):
        if re.search(pattern, title, re.I):
            return name
    return '해킹·침해'


def region(title, lang):
    if lang == 'en':
        return 'global'
    return 'global' if FOREIGN.search(strip_tags(title)) and not DOMESTIC.search(title) else 'kr'


def strip_tags(title):
    return re.sub(r'^\s*(?:\[[^\]]*\]\s*)+', '', title)


def org_of(title, lang):
    """제목 맨 앞 낱말을 기관명으로 본다. 국내 기사 제목의 흔한 형태에 기댄 추정이다."""
    if lang != 'ko':
        return ''
    words = re.split(r'[\s,…·“”"\'‘’:]+', strip_tags(title).strip('“"\'‘ '))
    word = re.sub(r'(에서|에게|까지|부터|으로|측)$', '', words[0]) if words else ''
    if len(word) < 2 or word.lower() in GENERIC or re.match(r'[\d“]', word):
        return ''
    return word


def shingles(title):
    text = re.sub(r'[^0-9a-z가-힣]', '', strip_tags(title).lower())
    return {text[i:i + 2] for i in range(len(text) - 1)}


def similar(a, b):
    x, y = shingles(a), shingles(b)
    return len(x & y) / len(x | y) if x | y else 0


def find_incident(store, article, org):
    day = date.fromisoformat(article['date'])
    best, score = None, 0.0
    for incident in store['incidents'].values():
        if abs((day - date.fromisoformat(incident['date'])).days) > 7:
            continue
        titles = [store['articles'][u]['title'] for u in incident['urls'] if u in store['articles']]
        value = max((similar(article['title'], t) for t in titles), default=0)
        name = incident.get('org', '')
        if name and (name == org or (len(name) >= 3 and name in article['title'])):
            value += 0.5
        if value > score:
            best, score = incident['id'], value
    return best if score >= 0.4 else None


def classify(store, articles):
    from collect import add_to_incident

    for article in articles:
        title, lang = article['title'], article['lang']
        breach = INCIDENT[lang].search(title)
        if NOISE.search(title):
            article['kind'] = 'other'
        elif PATCH.search(title) and not re.search(r'유출|breach|ransomware|랜섬웨어', title, re.I):
            article['kind'] = 'patch'
        elif breach:
            org = org_of(title, lang)
            scale = SCALE.search(title)
            add_to_incident(store, article, {
                'id': find_incident(store, article, org), 'region': region(title, lang),
                'type': incident_type(title), 'org': org, 'title': strip_tags(title), 'summary': '',
                'scale': scale.group(0) if scale else '',
            })
        else:
            article['kind'] = 'other'
