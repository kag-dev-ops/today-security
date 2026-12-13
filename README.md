# 오늘의 보안

해킹·유출 사건과 보안 패치 동향 대시보드.

| 폴더 | 내용 |
|---|---|
| `web/` | 화면. `data.js` 는 수집 프로그램이 만든다 |
| `collector/` | 수집·분류 프로그램. 누적 데이터는 `store.json` |
| `시안/` | 예시 데이터로 만든 처음 시안 |

## 새 소식 가져오기

    cd collector
    python3 collect.py

`web/index.html` 을 열면 결과가 보인다. 실행하지 않은 기간의 기사는 RSS 에서 밀려나 빠질 수 있다.

## 자동 갱신

| 시각 (한국) | 하는 일 |
|---|---|
| 00:50, 07:50, 16:50 | (보조) GitHub Actions 가 수집·키워드 분류 후 Pages 에 배포. 1~1.5시간 늦게 실행될 수 있다 (`.github/workflows/update.yml`) |
| 00:45, 07:45, 16:45 | Claude 예약 작업이 수집한 뒤 바로 요약 (`collector/ROUTINE.md`). Claude 구독 한도를 쓰고 API 키는 쓰지 않는다 |

## 출처

KISA 보호나라, 보안뉴스, 데일리시큐, 전자신문, 조선일보, 동아일보, 경향신문, 국민일보, 서울신문, 세계일보, 매일경제, 한국경제, 서울경제, 머니투데이, 파이낸셜뉴스, 아시아경제, 헤럴드경제, 이데일리, 아주경제, ZDNet Korea, The Hacker News, BleepingComputer, CISA KEV.
Google 뉴스 RSS 는 개인 리더 외 이용을 금지하므로 쓰지 않는다.
기사 본문은 싣지 않고 제목·요약·원문 링크만 보여준다.
