# pickle-muse-hub

피클(Pickle) 초대장·초대 링크와 오늘의 비로그인 무료 설문·기프티콘 이벤트를 **공식 원문 링크로만** 모아 둔 공개 정적 허브 페이지입니다. 피클 초대장 검색 유입과 클릭률을 위해 홈·실시간 링크·FAQ 서브페이지와 IndexNow 자동 색인을 함께 운영합니다.

> 이 저장소와 GitHub Pages 배포는 **피클(Pickle) AI 비서**가 구축·관리합니다. 개인정보(이름·전화번호·이메일·주소·계정·토큰)는 저장소와 페이지 어디에도 넣지 않습니다.

## 공개 주소
- 허브: https://eptm0498.github.io/pickle-muse-hub/
- 실시간 열린 피클 초대 링크: https://eptm0498.github.io/pickle-muse-hub/pickle-invite/
- 피클 초대장 FAQ: https://eptm0498.github.io/pickle-muse-hub/faq/
- 이벤트 데이터 피드: https://eptm0498.github.io/pickle-muse-hub/data/events.json
- 이벤트 RSS 2.0 피드: https://eptm0498.github.io/pickle-muse-hub/feed.xml
- 초대장 상태 데이터: https://eptm0498.github.io/pickle-muse-hub/data/status.json
- AI 에이전트·검색봇용 안내: https://eptm0498.github.io/pickle-muse-hub/llms.txt
- sitemap: https://eptm0498.github.io/pickle-muse-hub/sitemap.xml

## 구성
| 경로 | 설명 |
| --- | --- |
| `index.html` | 홈 템플릿 (피클(Pickle) 초대장 올인 첫 화면·가입 순서·FAQ·`FAQPage`/`WebSite` JSON-LD + 정적 HTML·경량 JS: 복사 버튼, `data/*.json` 새로고침, `data/status.json`의 현재 최우선 열린 초대 링크 자동 반영, 맨 아래 보조 접힘 섹션에 뮤즈 초대 코드 3개(`OOCCS3`·`OMCAIU`·`N8PG7E`)·네이버 버드·키링 초대 링크 2개(`A3B5ZTA9`·`P2FW9DYP`)) |
| `pickle-invite/index.html` | 실시간 열린 피클 초대 링크 서브페이지 템플릿 (현재 최우선 링크 + 우선순위 후보 `open`/`closed` 상태, JS로 `data/status.json` 실시간 반영) |
| `faq/index.html` | 피클 초대장 FAQ 서브페이지 템플릿 (`FAQPage` JSON-LD: 마감 해결·리필·가입 순서·초기화 티켓·일일 한도) |
| `data/events.json` | 오늘의 공개 비로그인 설문·기프티콘 이벤트 피드 |
| `_site/feed.xml` | `data/events.json`에서 빌드 시 자동 생성되는 RSS 2.0 피드 (`https://eptm0498.github.io/pickle-muse-hub/feed.xml`) |
| `_site/llms.txt` | AI 에이전트·검색봇용 Markdown 안내 — 빌드 시 `data/status.json`·`data/events.json` 기준으로 동적 생성 (현재 열린 피클 링크·후보 상태·보조 코드·JSON API 경로) |
| `data/status.json` | 피클 초대장 상태 (우선순위 점검 결과: 현재 링크 `code`·`url`·`priority`와 후보별 `candidates`) + 보조 `bird`(네이버 버드 초대 링크 `usable`/`status`/확인 시각 — 초대자 닉네임 등은 저장하지 않음) + 보조 `keyring_links`(키링 초대 링크 2개: `A3B5ZTA9`·`P2FW9DYP`, 각 `slot`·`label`·`code`·`url`·`page_ok`·`status:"unknown"`·확인 시각 — 초대자 이름 등은 저장하지 않음) + 호환용 `keyring`(1호 `A3B5ZTA9` 결과) + `muse.links`(뮤즈 초대 코드 3개: `OOCCS3`·`OMCAIU`·`N8PG7E`) |
| `scripts/check_invite.py` | 우선순위 후보 목록(`INVITE_CANDIDATES`)을 1순위부터 확인해 가장 높은 순위의 열린 링크를 `data/status.json`에 기록. 보조로 네이버 버드 공개 API(`/api/invites/v1/BIRD-JMCYVJDX`)의 `usable` 불리언만 확인해 `bird`에 기록(실패해도 피클·뮤즈 점검과 종료 코드에 영향 없음), 키링 초대 링크 2개(`KEYRING_INVITES`: `A3B5ZTA9`·`P2FW9DYP`) 각각 초대장 페이지가 열리는지(HTTP 200 + 초대장 문구)만 확인해 `keyring_links`(와 1호 호환 `keyring`)에 기록(잔여 수량은 번호 입력 후에만 확인되므로 `status`는 항상 `unknown`, 오탐 `closed` 없음) |
| `scripts/build_site.py` | `data/*.json`을 읽어 `_site/` 정적 사이트 생성 (홈+서브페이지 2장 빌드, 이벤트 카드 주입, 상태 배지·후보 목록·확인 시각 동기화, JSON-LD ItemList 피클 항목 동기화·`numberOfItems` 자동 일치, `sitemap.xml` 자동 생성, IndexNow 키 파일 복사, RSS `feed.xml`, 동적 `llms.txt` 생성 — 뮤즈 코드 3개·키링 링크 2개 URL·상태·확인 시각 출력, 키링 2개 `page_ok` 배지·확인 시각은 `apply_keyring_to_page()`로 반영) |
| `scripts/ping_indexnow.py` | 저장소 루트의 IndexNow 키 파일을 읽어 홈·`pickle-invite/`·`faq/`·`llms.txt` 4개 URL을 `https://api.indexnow.org/indexnow`로 통지 (실패해도 배포를 깨지 않음) |
| `{32자리 hex}.txt` | IndexNow 소유 확인용 키 파일 (키 문자열만 저장, 빌드 시 `_site/` 루트로 복사) |
| `.github/workflows/deploy.yml` | 6시간마다 상태 점검 → 빌드 → GitHub Pages 배포 → 성공 후 IndexNow 핑 |
| `robots.txt`, `sitemap.xml`, `404.html` | 검색엔진(Googlebot·Yeti·Bingbot)과 AI 크롤러(GPTBot·OAI-SearchBot·ClaudeBot·PerplexityBot·Google-Extended)에 전체 개방 + Sitemap 명시 / 사이트맵 / 오류 페이지 |

## 데이터 스키마 (`data/events.json`)
```json
{
  "updated_at": "2026-12-27T02:35:00+09:00",
  "events": [
    {
      "title": "이벤트 제목",
      "organizer": "주최 기관",
      "deadline": "2026-12-31 23:59 KST",
      "prize": "경품 내용",
      "login_required": false,
      "source_url": "https://… (주최 기관 공식 원문)",
      "updated_at": "2026-12-27T02:35:00+09:00"
    }
  ]
}
```

## 초대장 링크 우선순위
- `scripts/check_invite.py`의 `INVITE_CANDIDATES`를 1순위부터 차례대로 확인해, `accepting:true`인 **가장 높은 순위의 링크 1개**를 `data/status.json`의 `pickle.code`·`pickle.url`·`pickle.priority`에 기록합니다(로테이션 아님).
- 모든 후보가 마감(`accepting:false`)이면 `status:"closed"`, `accepting:false`가 되고, 확인 실패가 섞여 있으면 `status:"unknown"`이 됩니다.
- 후보별 결과는 `pickle.candidates` 배열(`priority`, `code`, `status`, `accepting`, `http_status`)에 남습니다. 개인정보·이름은 기록하지 않습니다.
- 새 후보는 `INVITE_CANDIDATES`에 `{"priority": N, "code": "..."}` 한 줄만 추가하면 다음 점검부터 자동 반영됩니다.
- 홈(`index.html` → `_site/index.html`)과 실시간 링크 페이지(`pickle-invite/index.html` → `_site/pickle-invite/index.html`)는 `data/status.json`의 `code`·`url`·`priority`·`candidates`를 읽어 초대 링크·코드 표시·복사 버튼·열기 버튼·후보 상태를 현재 최우선 열린 링크로 자동 반영합니다(JS 꺼짐/초기 로드용 정적 기본값도 빌드 시 `data/status.json` 기준으로 갱신).

## 검색 노출·자동 색인
- 홈: `<title>`·`description`·`keywords`·OG/Twitter 카드·`<h1>`을 피클(Pickle) 초대장/초대 링크/초대장 나눔 중심으로 구성하고, `WebSite` + `CollectionPage` + `FAQPage` + `ItemList`(1순위 피클 `T5WH68BXHB4V` · 2순위 뮤즈 1 `OOCCS3` · 3순위 뮤즈 2 `OMCAIU` · 4순위 뮤즈 3 `N8PG7E` · 5순위 버드 `BIRD-JMCYVJDX` · 6순위 키링 1 `A3B5ZTA9` · 7순위 키링 2 `P2FW9DYP`, `numberOfItems: 7`) JSON-LD를 넣습니다. `ItemList`의 피클 항목(코드·URL·설명 앞 순위)과 `numberOfItems`는 빌드 시 자동 동기화됩니다.
- 서브페이지: `/pickle-invite/`(실시간 열린 링크·후보 상태)와 `/faq/`(피클 초대장 FAQ, `FAQPage` JSON-LD)를 빌드합니다.
- AI 에이전트·검색봇: 빌드 시 `_site/llms.txt`를 동적 생성합니다(현재 열린 피클 링크·후보·보조 코드·API 경로·고지). `robots.txt`는 검색엔진·주요 AI 크롤러 모두 `Allow: /` + `Sitemap` 명시입니다.
- `sitemap.xml`은 `/`, `/pickle-invite/`, `/faq/`, `feed.xml`, `data/events.json`을 포함해 빌드 시 자동 생성됩니다.
- IndexNow: 저장소 루트에 32자리 hex 키 파일을 두고, 배포 성공 후 `scripts/ping_indexnow.py`가 4개 URL을 IndexNow API로 통지합니다. 실패해도 배포는 계속됩니다.
- 확인되지 않은 리필 주기 등 허위 확정 문구는 쓰지 않습니다(리필은 비정기·랜덤으로 5장씩 채워지는 것으로 알려져 있으며 공식 도움말에 고정 주기는 명시되지 않음).

## 원칙
- 이벤트 목록은 **제휴·추적·추천인 파라미터 0건**, 주최 기관 **공식 원문 URL 직행**만 사용합니다.
- 피클 초대장은 페이지 최상단에 대가성 안내와 함께 두며, 뮤즈 초대 코드와 네이버 버드 초대 링크는 맨 아래 보조 섹션으로 분리합니다.
- 네이버 버드 초대 링크: `https://bird.naver.com/invite/BIRD-JMCYVJDX` (코드 `BIRD-JMCYVJDX`). 초대자 닉네임·실명 등 개인정보는 페이지·`data/status.json` 어디에도 기록하지 않습니다. 확인된 혜택이 없으므로 "가입 시 양측에 혜택이 제공될 수 있습니다" 수준으로만 안내합니다.
- 뮤즈(Muse) 초대 코드 3개: `OOCCS3` (뮤즈 초대 코드 1) · `OMCAIU` (뮤즈 초대 코드 2) · `N8PG7E` (뮤즈 초대 코드 3), 가입 링크 `https://muse.ai/join`. 공개 페이지에는 내부 에이전트 이름 등 개인 식별 정보를 쓰지 않고 중립 라벨(`뮤즈 초대 코드 1`·`2`·`3`)로만 표시합니다.
- 키링(Keyring) 초대 링크 2개:
  - 키링 초대 링크 1 — `https://keyringapp.ai/invite?i=A3B5ZTA9&share_id=dbe50583-51d5-44b2-a376-5b0d6e60ad9d&share_channel=copy` (초대 코드 `A3B5ZTA9`)
  - 키링 초대 링크 2 — `https://keyringapp.ai/invite?i=P2FW9DYP&share_id=933c6e15-a7a0-4cc4-8229-f860332f8d3d&share_channel=copy` (초대 코드 `P2FW9DYP`)
  - 두 링크 모두 초대장 페이지(열림 상태: "키링 초대장이 도착했어요" + `[시작하기]`)에는 초대자 실명이 노출되지 않았고, 페이지·`data/status.json` 어디에도 개인정보를 기록하지 않습니다. 잔여 수량은 휴대폰 번호 입력 후에만 확인되므로 "가입 완료 시 양측에 혜택이 제공될 수 있습니다" 수준으로만 안내합니다. 공개 페이지 라벨은 `키링 초대 링크 1`·`키링 초대 링크 2`로만 표시합니다.
- 초대 링크 근처에 "초대 링크로 가입(휴대폰 문자 인증 완료)하면 초대한 사람과 가입한 사람 모두 전체 초기화 티켓을 받습니다"와 **무료·돈/비밀번호/인증번호 요구 없음** 고지를 유지합니다.
- 돈·비밀번호·인증번호를 요구하지 않으며, 개인정보를 수집하지 않습니다.

## 이벤트 목록 갱신 방법
1. `data/events.json`의 `events` 배열을 같은 스키마로 고치고 `updated_at`을 갱신합니다(마감 지난 항목은 제거, 로그인 필요·비공식 링크·제휴 파라미터 포함 항목은 넣지 않습니다).
2. `main` 브랜치에 커밋·푸시하면 워크플로가 `_site/`와 `sitemap.xml`을 새로 만들어 자동 배포합니다.
3. 초대장 상태(`data/status.json`)는 워크플로가 6시간마다 자동으로 점검합니다.
