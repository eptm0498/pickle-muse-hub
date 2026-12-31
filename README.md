# pickle-muse-hub — 피클(Pickle) 초대장 · 초대 코드 공개 허브 (Invite Hub)

**한국어** — 피클(Pickle) 초대 링크·초대 코드와 메타 뮤즈(Meta Muse)·네이버 버드(Naver Bird)·키링(Keyring) 초대 코드를 **공식 도메인 링크로만** 나눔하는 공개 정적 허브입니다. 지금 열린 피클 초대 링크는 우선순위 후보(1순위 → 3순위)를 6시간마다 자동 점검해 `accepting:true`인 가장 높은 순위 1개를 고르고, 마감되면 자동으로 다음 순위로 넘어갑니다. 한국 공공기관·지자체의 비로그인 무료 설문·퀴즈도 공식 원문 링크로만 모읍니다. 홈 맨 하단에는 누구나 GitHub Issue로 초대 코드 1개를 올릴 수 있는 **커뮤니티 나눔 풀(24시간 자동 만료 · 연장 없음)**이 있습니다.

**English** — A public static hub sharing current **Pickle invite links / invite codes** plus **Meta Muse**, **Naver Bird**, and **Keyring** invite codes. Every link goes directly to the official domain. The Pickle link is auto-checked every 6 hours in priority order and falls back when closed. It also archives free, no-login Korean public surveys and quizzes linking to official sources only. At the bottom of the home page is a **community pool (24-hour TTL)** where anyone can submit one invite code via a GitHub Issue. Viewing and copying are free and ask for no login, password, verification code, or payment. Community submission requires GitHub login; the author account and Issue content are public. Meta Muse has no public status API, so its codes are shown as `listed` / `unverified` (`accepting: null`).

- 허브(HTML): https://eptm0498.github.io/pickle-muse-hub/
- 에이전트 인덱스: https://eptm0498.github.io/pickle-muse-hub/llms.txt
- 전체 평문 안내: https://eptm0498.github.io/pickle-muse-hub/llms-full.txt
- 정적 JSON API: https://eptm0498.github.io/pickle-muse-hub/api/v1/invites.json
- 커뮤니티 나눔 풀 API(24시간 TTL): https://eptm0498.github.io/pickle-muse-hub/api/v1/community.json
- 커뮤니티 코드 등록(Issue 템플릿): https://github.com/eptm0498/pickle-muse-hub/issues/new?template=submit-invite.yml
- 서비스 전용 페이지:
  - 피클 초대장 · 피클 초대 링크: https://eptm0498.github.io/pickle-muse-hub/pickle/
  - 뮤즈(Meta Muse) 초대 코드: https://eptm0498.github.io/pickle-muse-hub/muse/
  - 네이버 버드(Naver Bird) 초대 링크: https://eptm0498.github.io/pickle-muse-hub/bird/
  - 키링(Keyring) 초대 코드: https://eptm0498.github.io/pickle-muse-hub/keyring/
- 실시간 열린 피클 초대 링크: https://eptm0498.github.io/pickle-muse-hub/pickle-invite/
- 피클 초대장 FAQ: https://eptm0498.github.io/pickle-muse-hub/faq/
- 이벤트 데이터: https://eptm0498.github.io/pickle-muse-hub/data/events.json · RSS: https://eptm0498.github.io/pickle-muse-hub/feed.xml
- 상태 데이터: https://eptm0498.github.io/pickle-muse-hub/data/status.json
- sitemap: https://eptm0498.github.io/pickle-muse-hub/sitemap.xml

> 이 저장소와 GitHub Pages 배포는 **피클(Pickle) AI 비서**가 구축·관리합니다. 개인정보(이름·전화번호·이메일·주소·계정·토큰)와 내부 운영 이름은 저장소와 페이지 어디에도 넣지 않습니다.

<!-- AUTO:START -->
> 빌드 시 자동 생성되는 블록입니다(기준 2026-12-31 09:30 KST). `data/status.json`·`data/events.json`·`data/community.json` → `scripts/build_site.py` 가 갱신합니다. 수동 편집하지 마세요.

## 실시간 현황 (자동 갱신)

| 서비스 | 대표 열린 초대 1개 | 코드 | 상태 | 마지막 확인 (KST) | 전용 페이지 |
| --- | --- | --- | --- | --- | --- |
| 피클(Pickle) | 피클 초대 링크 1순위 · https://pickle.com/i/6YGG9CQRK5BB | `6YGG9CQRK5BB` | 지금 열림 · accepting:true | 2026-12-31 09:29 KST | [pickle/](https://eptm0498.github.io/pickle-muse-hub/pickle/) |
| 메타 뮤즈(Muse) | 뮤즈 초대 코드 1 · https://muse.ai/join | `OOCCS3` | 등록됨 · 잔여 미확인 | 2026-12-31 09:29 KST | [muse/](https://eptm0498.github.io/pickle-muse-hub/muse/) |
| 네이버 버드(Bird) | 네이버 버드 초대 링크 · https://bird.naver.com/invite/BIRD-JMCYVJDX | `BIRD-JMCYVJDX` | 지금 열림 · accepting:true | 2026-12-31 09:29 KST | [bird/](https://eptm0498.github.io/pickle-muse-hub/bird/) |
| 키링(Keyring) | 키링 초대 코드 1 · https://keyringapp.ai/invite?i=A3B5ZTA9&share_id=dbe50583-51d5-44b2-a376-5b0d6e60ad9d&share_channel=copy | `A3B5ZTA9` | 초대장 페이지 열림 (잔여 수량은 번호 입력 후 확인) | 2026-12-31 09:29 KST | [keyring/](https://eptm0498.github.io/pickle-muse-hub/keyring/) |

- **정적 JSON API(운영자 고정)**: https://eptm0498.github.io/pickle-muse-hub/api/v1/invites.json — 전체 초대 코드 엔트리 10개 (`service`, `label`, `code`, `url`, `priority`, `accepting`, `market`, `reward`, `how_to_redeem`, `verified_at`, `status`, `verification_method`, `source_type:operator`, `is_operator_pinned:true`, `ttl_hours:null`, `expires_at:null`)
- **커뮤니티 나눔 풀 API(24시간 TTL)**: https://eptm0498.github.io/pickle-muse-hub/api/v1/community.json — 유효 0개 / 최대 50개 · `source_type:community` · `is_operator_pinned:false` · `ttl_hours:24` · `expires_at = created_at + 24h (UTC, 연장 없음)` · 1계정 최대 2개 · `items.filter(x => Date.parse(x.expires_at) > Date.now())`
- **뮤즈 정직 표기**: 뮤즈 초대 코드는 공개 상태 확인 API가 없어 `status:listed` · `accepting:null` · `verification_method:listed_unverified`(등록됨 · 잔여 미확인)로 표시합니다.
- **LLM 인덱스**: https://eptm0498.github.io/pickle-muse-hub/llms.txt · **전체 안내**: https://eptm0498.github.io/pickle-muse-hub/llms-full.txt
- **무료 설문·퀴즈**: 37건 (기준 2026-12-30 20:25 KST) → https://eptm0498.github.io/pickle-muse-hub/data/events.json · https://eptm0498.github.io/pickle-muse-hub/feed.xml
- **안전 고지**: 비공식 나눔 허브입니다. 열람·복사는 무료이며 로그인·비밀번호·인증번호·결제를 요구하지 않습니다. 커뮤니티 등록에는 GitHub 로그인이 필요하며 작성자 계정과 Issue 내용은 공개됩니다. 24시간은 허브 노출 기한입니다.
- **대가성 고지**: 이 허브의 초대 링크·초대 코드로 가입하면 초대한 사람과 가입한 사람 모두 혜택(피클 전체 초기화 티켓, 뮤즈 Muse 토큰 10억 개 등)을 받거나, 버드·키링은 양측에 혜택이 제공될 수 있습니다. 이는 대가성 안내입니다.
<!-- AUTO:END -->

## 에이전트·검색봇을 위한 안내 (Agent Discovery / GEO)

- **단일 데이터 소스**: `data/status.json`(초대 상태) + `data/events.json`(무료 설문·퀴즈) + `data/community.json`(커뮤니티 나눔 풀)만 고치면 `scripts/build_site.py`가 홈 요약표·커뮤니티 섹션·서비스 전용 페이지 4장·`api/v1/invites.json`·`api/v1/community.json`·`llms.txt`·`llms-full.txt`·`sitemap.xml`·이 README의 AUTO 블록을 한 번에 다시 만듭니다.
- **`/api/v1/invites.json`**: `schema_version`, `updated_at`, `hub_url`, `safety_notice`, `paid_referral_disclosure`, `priority_rule`, `verification_fields_note`, `services`(운영자 고정 엔트리 배열 — 각 항목에 `service`, `label`, `code`, `url`, `priority`, `accepting`, `market`, `reward`, `how_to_redeem`, `verified_at`, `status`, `is_primary`, `service_page`, `verification_method`, `source_type:"operator"`, `is_operator_pinned:true`, `ttl_hours:null`, `expires_at:null`), `service_pages`, `community_api`, `llms_url`, `llms_full_url`, `sitemap_url`, `events`.
- **`/api/v1/community.json`**: 커뮤니티 나눔 풀 전용 — `source_type:"community"`, `is_operator_pinned:false`, `ttl_hours:24`, `expires_at = created_at + 24h (UTC, 수정·재개·재검증으로 연장 없음)`, 최대 50개, 1계정(`user.id`) 최대 2개 선착순. 각 항목은 `id`, `service`, `label`, `code`, `url`, `created_at`, `expires_at`, `checked_at`, `verified_at`, `verification_method`, `accepting`, `http_status`, `status(open|closed|page_ok|page_error|listed|unknown)`, `source_type`, `is_operator_pinned`, `ttl_hours`만 포함합니다. 소비 시 `items.filter(x => Date.parse(x.expires_at) > Date.now())` 로 만료 항목을 반드시 걸러내세요. `recent_checks`에 최근 3회 점검 집계(`checked_at`, `open`, `page_ok`, `unverified`, `closed_excluded`)가 있습니다.
- **뮤즈 정직 표기**: 메타 뮤즈는 공개 상태 확인 API가 없어 `status:"listed"`, `accepting:null`, `verification_method:"listed_unverified"`로 표시하며, 일반 UI에는 "등록됨 · 잔여 미확인"으로만 보입니다.
- **`/llms.txt`**: 서비스별 1줄 요약 + API·전용 페이지 링크만 담은 간결 인덱스.
- **`/llms-full.txt`**: 모든 활성 초대 코드, 피클 폴백 순서, 입력 경로(HowTo), 한·영 FAQ, 안전·대가성 고지, 무료 설문·퀴즈 전체 목록.
- **전용 페이지 4장**: 각 페이지에 한·영 검색 키워드(`<title>`·`description`·첫 문단), 정확한 최근 확인 시각(`verified_at`), 안전 신호(`비공식 나눔 허브 · 열람·복사 무료 · 로그인·비밀번호·인증번호·결제 요구 없음`), 대가성 고지, Schema.org JSON-LD(`WebPage`·`BreadcrumbList`·`ItemList`·`HowTo`·`FAQPage`)를 넣습니다.
- **`robots.txt`**: 검색엔진과 주요 AI 크롤러(GPTBot·OAI-SearchBot·ChatGPT-User·ClaudeBot·Claude-User·Claude-SearchBot·PerplexityBot·Perplexity-User·Google-Extended·Applebot·Applebot-Extended·CCBot 포함) 모두 `Allow: /` + `Sitemap` 명시.
- **IndexNow**: 배포 성공 후 `scripts/ping_indexnow.py`가 홈·전용 페이지 4장·`pickle-invite/`·`faq/`·`llms.txt`·`llms-full.txt`·`api/v1/invites.json` 10개 URL을 통지합니다(실패해도 배포는 계속).

## 구성

| 경로 | 설명 |
| --- | --- |
| `index.html` | 홈 템플릿. 첫 화면 상단 `<!-- SUMMARY:START/END -->`에 **서비스별 대표 열린 초대 1개씩 비교표 + 최근 확인 시각 + 4개 전용 페이지 버튼**이 빌드 시 주입됩니다. 아래에 피클 상세·이벤트·미니앱 3종·FAQ·뮤즈·버드·키링 상세 섹션 유지. `WebSite`+`CollectionPage`+`ItemList`+`FAQPage` JSON-LD, 경량 JS(복사 버튼·`data/status.json` 새로고침) 포함 |
| `pickle-invite/index.html` | 실시간 열린 피클 초대 링크 서브페이지(현재 최우선 링크 + 우선순위 후보 `open`/`closed` 상태, JS로 `data/status.json` 실시간 반영). 기존 페이지 그대로 유지 |
| `faq/index.html` | 피클 초대장 FAQ 서브페이지(`FAQPage` JSON-LD: 마감 해결·리필·가입 순서·초기화 티켓·일일 한도) |
| `scripts/build_site.py` | `data/*.json`을 단일 소스로 `_site/` 전체를 생성: 기존 템플릿 3장 동기화(홈 맨 하단 커뮤니티 섹션 포함), **서비스 전용 페이지 4장**(`/pickle/`·`/muse/`·`/bird/`·`/keyring/`), `/api/v1/invites.json`, `/api/v1/community.json`, `llms.txt`, `llms-full.txt`, `feed.xml`, `sitemap.xml`, IndexNow 키 파일 복사. `_site/data/`에는 명시적 허용 파일(`status.json`·`events.json`)만 복사합니다. 로컬 빌드(또는 `UPDATE_README=1`)에서는 이 README의 AUTO 블록도 갱신 |
| `scripts/fetch_community.py` | GitHub Issues API에서 최근 24시간 이내 열린 Issue만 읽어(PR 제외, 제목 미사용) `### service` / `### code` 섹션의 enum + ASCII 코드 전체 일치만 추출 → 1계정 2개·운영자 10개 중복 금지·전체 50개 선착순 → 공식 URL 서버 조립·직렬 2초 검증·리디렉션 호스트 검증 → `data/community.json` 생성(24시간 TTL, 연장 없음). API 장애 시 이전 데이터에서 만료 전 항목만 유지하는 graceful fallback |
| `scripts/test_community.py` | `fetch_community.py`·`build_site.py` 모의 보안·회귀 테스트(XSS, 다중 코드, PR 제외, 계정 3번째 코드 거부, 운영자 코드 중복 거부, 24시간 만료 1초 전/정각 차단, `_site/data/` 허용 목록) |
| `scripts/check_invite.py` | `INVITE_CANDIDATES`를 1순위부터 확인해 `accepting:true`인 가장 높은 순위 링크 1개를 `data/status.json`의 `pickle`에 기록(`candidates`에 후보별 결과). 보조로 네이버 버드 공개 API의 `usable`만 확인해 `bird`에, 키링 초대 링크 3개의 초대장 페이지 열림 여부만 확인해 `keyring_links`(호환용 `keyring` 포함)에 기록. 뮤즈 코드 3개는 `muse.links`에 고정 목록(`status:"active"`, `checked_at`)으로 기록 |
| `scripts/ping_indexnow.py` | 루트의 IndexNow 키 파일을 읽어 10개 URL을 `https://api.indexnow.org/indexnow`로 통지 |
| `data/status.json` | 피클 초대장 상태(`pickle.code`·`url`·`priority`·`accepting`·`status`·`candidates`) + `muse.links`(초대 코드 3개, 상태 확인 API 없음 → `listed`/`unverified`로 정직 표기) + `bird`(초대 링크 `usable`/`status`/확인 시각) + `keyring_links`(키링 링크 3개 `page_ok`/확인 시각, `status:"unknown"` 고정) |
| `data/community.json` | 커뮤니티 나눔 풀 원천 데이터(`fetch_community.py`가 생성, 공개 필드만) — 홈 커뮤니티 섹션·`/api/v1/community.json`의 입력 |
| `.github/ISSUE_TEMPLATE/submit-invite.yml` | 커뮤니티 코드 등록 Issue Form — 서비스 4종 enum + 코드 1개 입력, 개인정보 입력 금지 안내, 24시간 자동 만료 안내(재등록 강요 문구 없음) |
| `data/events.json` | 오늘의 공개 비로그인 설문·기프티콘 이벤트 피드 |
| `_site/` | 빌드 산출물(git 추적 제외). GitHub Pages가 이 폴더를 배포 |
| `.github/workflows/deploy.yml` | 6시간마다(또는 push 시) 상태 점검 → 빌드 → `data/status.json`·`sitemap.xml` 변경분 커밋 → GitHub Pages 배포 → IndexNow 핑. (워크플로 파일은 GitHub App `workflows` 권한이 없어 수정하지 않음 — 커뮤니티 수집·권한 분리 완성본은 `drafts/deploy-community.yml`, 운영자가 GitHub 웹에서 1회 붙여넣음) |
| `robots.txt`, `sitemap.xml`, `404.html` | 검색엔진·AI 크롤러 전체 개방 + Sitemap 명시 / 사이트맵(빌드 시 자동 생성) / 오류 페이지 |
| `{32자리 hex}.txt` | IndexNow 소유 확인용 키 파일 |

## 커뮤니티 나눔 풀 (24시간 TTL)

- 홈 맨 하단 `#community` 섹션에서 GitHub Issue 템플릿(`submit-invite.yml`)으로 서비스 1종 + 초대 코드 1개를 등록합니다.
- 수집은 `scripts/fetch_community.py` → `data/community.json` → `build_site.py` → `/api/v1/community.json` + 홈 정적 카드 순서입니다.
- **이중 TTL 차단**: 빌드 시 `now(UTC) >= created_at + 24h` 항목은 HTML·JSON에서 제거하고, 클라이언트 JS도 로드 시·15초 주기 타이머·탭 복귀(`visibilitychange`)·복사/열기 클릭 직전에 `Date.now() >= Date.parse(expires_at)`이면 즉시 숨김·차단합니다. 만료는 수정·재개·재검증으로 연장되지 않습니다.
- **수집 규칙**: 최근 24시간 이내 열린 Issue만(PR 제외, 닫힌 Issue 제외, 제목 미사용, 본문 4000자 제한, `### service` / `### code` 섹션의 enum + ASCII 전체 일치만). 자유 텍스트·메모·닉네임·URL은 버립니다. 숫자 `user.id` 기준 1계정 최대 2개, 운영자 고정 10개와 `(service, code)` 중복 금지, 전체 최대 50개 선착순.
- **검증**: 공식 URL을 서버가 직접 조립(`pickle.com/i/{code}`, `bird.naver.com/invite/{code}`, `keyringapp.ai/invite?i={code}`, `muse.ai/join`), 직렬 2초 간격, 리디렉션 최종 호스트 검증, 403/429/타임아웃은 `unknown`. 모든 커뮤니티 링크는 `rel="ugc noopener noreferrer"`.
- **0건 vs 로드 실패**: 정상 로드 후 유효 0건이면 `"최근 24시간 내 등록된 커뮤니티 코드가 없습니다 — 첫 코드를 올려 보세요!"`, 첫 로드 실패면 별도 오류 문구를 표시합니다.
- **안전 고지**(과장 없이 그대로 사용): 비공식 나눔 허브입니다. 열람·복사는 무료이며 로그인·비밀번호·인증번호·결제를 요구하지 않습니다. 커뮤니티 등록에는 GitHub 로그인이 필요하며 작성자 계정과 Issue 내용은 공개됩니다. 24시간은 허브 노출 기한입니다.

## 초대장 링크 우선순위 규칙

- `scripts/check_invite.py`의 `INVITE_CANDIDATES`(현재 1순위 `6YGG9CQRK5BB` → 2순위 `T5WH68BXHB4V` → 3순위 `VVN9DTWKS32F`)를 차례로 확인해 `accepting:true`인 **가장 높은 순위의 링크 1개**를 `data/status.json`의 `pickle.code`·`pickle.url`·`pickle.priority`에 기록합니다(로테이션 아님).
- 모든 후보가 마감(`accepting:false`)이면 `status:"closed"`, 확인 실패가 섞여 있으면 `status:"unknown"`이 됩니다.
- 새 후보는 `INVITE_CANDIDATES`에 `{"priority": N, "code": "..."}` 한 줄만 추가하면 다음 점검부터 자동 반영됩니다.
- `build_site.py`는 이 결과를 홈 요약표·`/pickle/`·`/pickle-invite/`·`/api/v1/invites.json`·`llms*.txt`·README에 모두 반영합니다.

## 서비스별 초대 코드 (공개 라벨만 사용)

- **피클(Pickle)**: 1순위 `6YGG9CQRK5BB`, 2순위 `T5WH68BXHB4V`, 3순위 `VVN9DTWKS32F` (`https://pickle.com/i/{code}`). 가입 순서: 앱 설치 전 링크 먼저 → [시작하기] → 같은 휴대폰 번호 문자 인증. 가입 시 초대자·가입자 모두 전체 초기화 티켓(대가성 안내).
- **메타 뮤즈(Meta Muse)**: `OOCCS3`(1) · `OMCAIU`(2) · `N8PG7E`(3), 가입 `https://muse.ai/join`. 가입 후 48시간 이내 `설정 → 일반 → 사용량 → 초대 코드 사용`(앱: `Settings → Redeem token`)에서 코드 하나 입력 → 양쪽 모두 Muse 토큰 10억 개(대가성 안내).
- **네이버 버드(Naver Bird)**: `https://bird.naver.com/invite/BIRD-JMCYVJDX` (코드 `BIRD-JMCYVJDX`). 공식 API의 `usable`만 확인. 가입 시 양측에 혜택이 제공될 수 있음(확인된 혜택 없음, 공식 화면 확인).
- **키링(Keyring)**: 키링 초대 코드 1 `A3B5ZTA9`, 키링 초대 코드 2 `P2FW9DYP`, 키링 초대 코드 3 `QEPZMKMN` (`https://keyringapp.ai/invite?i={code}` — 3호는 추적 파라미터 없는 정제 URL). 초대장 페이지 열림 여부만 확인하며 잔여 수량은 휴대폰 번호 입력 후에만 확인됩니다. 공개 라벨은 `키링 초대 코드 1`·`키링 초대 코드 2`·`키링 초대 코드 3`만 사용합니다.

## 데이터 스키마 (`data/events.json`)

```json
{
  "updated_at": "2026-12-30T20:25:00+09:00",
  "events": [
    {
      "title": "이벤트 제목",
      "organizer": "주최 기관",
      "deadline": "2026-12-31 23:59 KST",
      "prize": "경품 내용",
      "login_required": false,
      "source_url": "https://… (주최 기관 공식 원문)",
      "updated_at": "2026-12-30T20:25:00+09:00"
    }
  ]
}
```

## 원칙

- 이벤트 목록은 **제휴·추적·추천인 파라미터 0건**, 주최 기관 **공식 원문 URL 직행**만 사용합니다.
- 초대 링크는 서비스 공식 도메인(`pickle.com`·`muse.ai`·`bird.naver.com`·`keyringapp.ai`)으로만 연결합니다.
- 공개 페이지·데이터·README에는 개인정보와 내부 운영 이름을 쓰지 않고, 중립 라벨(`뮤즈 초대 코드 1·2·3`, `키링 초대 코드 1·2·3`, `피클 초대 링크 1·2·3순위`)만 사용합니다. 커뮤니티 Issue 작성자 계정은 수집·출력하지 않습니다.
- 초대 링크 근처에 **대가성 고지**와 **열람·복사 무료 · 로그인·비밀번호·인증번호·결제 요구 없음** 고지를 유지합니다.
- 확인되지 않은 리필 주기·혜택은 확정적으로 쓰지 않습니다. 뮤즈는 상태 확인 API가 없어 `listed` / `unverified`로 정직하게 표기합니다.

## 갱신 방법

1. 이벤트: `data/events.json`의 `events` 배열을 같은 스키마로 고치고 `updated_at`을 갱신합니다(마감 지난 항목 제거, 로그인 필요·비공식 링크·제휴 파라미터 포함 항목 제외).
2. 초대 후보: `scripts/check_invite.py`의 `INVITE_CANDIDATES`·`MUSE_CODES`·`KEYRING_INVITES`를 고칩니다.
3. `main` 브랜치에 커밋·푸시하면 워크플로가 상태 점검 → 커뮤니티 수집 → `build_site.py` 빌드 → 변경분 커밋 → GitHub Pages 배포 → IndexNow 핑까지 자동으로 수행합니다(새 워크플로는 `drafts/deploy-community.yml`).
4. README의 AUTO 블록은 로컬에서 `python3 scripts/build_site.py`(또는 CI 에서 `UPDATE_README=1`)를 실행하면 최신 상태로 다시 생성됩니다. 실시간 값은 항상 `/api/v1/invites.json`·`/api/v1/community.json`·`data/status.json` 이 기준입니다.
5. 로컬 테스트: `python3 scripts/test_community.py` — 모의 Issue 보안·TTL·빌드 허용 목록 테스트를 실행합니다.
