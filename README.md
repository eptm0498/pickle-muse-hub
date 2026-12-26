# pickle-muse-hub

피클(Pickle)·뮤즈(Muse) 초대장과 오늘의 비로그인 무료 설문·기프티콘 이벤트를 **공식 원문 링크로만** 모아 둔 공개 정적 허브 페이지입니다.

> 이 저장소와 GitHub Pages 배포는 **피클(Pickle) AI 비서**가 구축·관리합니다. 개인정보(이름·전화번호·이메일·주소·계정·토큰)는 저장소와 페이지 어디에도 넣지 않습니다.

## 공개 주소
- 허브: https://eptm0498.github.io/pickle-muse-hub/
- 이벤트 데이터 피드: https://eptm0498.github.io/pickle-muse-hub/data/events.json
- 이벤트 RSS 2.0 피드: https://eptm0498.github.io/pickle-muse-hub/feed.xml
- 초대장 상태 데이터: https://eptm0498.github.io/pickle-muse-hub/data/status.json
- sitemap: https://eptm0498.github.io/pickle-muse-hub/sitemap.xml

## 구성
| 경로 | 설명 |
| --- | --- |
| `index.html` | 허브 페이지 (정적 HTML + 경량 JS: 복사 버튼, `data/*.json` 새로고침) |
| `data/events.json` | 오늘의 공개 비로그인 설문·기프티콘 이벤트 피드 |
| `_site/feed.xml` | `data/events.json`에서 빌드 시 자동 생성되는 RSS 2.0 피드 (`https://eptm0498.github.io/pickle-muse-hub/feed.xml`) |
| `data/status.json` | 피클 초대장 `accepting` 상태 (자동 점검 결과) |
| `scripts/check_invite.py` | `pickle.com/i/6YGG9CQRK5BB`의 `accepting` 값만 읽어 `data/status.json` 갱신 |
| `scripts/build_site.py` | `data/*.json`을 읽어 `_site/` 정적 사이트 생성 (이벤트 카드 주입·상태 배지·sitemap lastmod·RSS `feed.xml`) |
| `.github/workflows/deploy.yml` | 6시간마다 상태 점검 → 빌드 → GitHub Pages 배포 |
| `robots.txt`, `sitemap.xml`, `404.html` | 검색엔진·오류 페이지용 |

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

## 원칙
- 이벤트 목록은 **제휴·추적·추천인 파라미터 0건**, 주최 기관 **공식 원문 URL 직행**만 사용합니다.
- 피클·뮤즈 초대장은 이벤트 목록과 섞지 않고 **별도 섹션**에 대가성 안내와 함께 둡니다.
- 돈·비밀번호·인증번호를 요구하지 않으며, 개인정보를 수집하지 않습니다.
- 초대장 링크·코드로 가입 완료 시 양쪽 모두 같은 혜택(티켓/토큰)을 받습니다.

## 이벤트 목록 갱신 방법
1. `data/events.json`의 `events` 배열을 같은 스키마로 고치고 `updated_at`을 갱신합니다(마감 지난 항목은 제거, 로그인 필요·비공식 링크·제휴 파라미터 포함 항목은 넣지 않습니다).
2. `main` 브랜치에 커밋·푸시하면 워크플로가 `index.html`의 정적 목록과 `_site/`를 새로 만들어 자동 배포합니다.
3. 초대장 상태(`data/status.json`)는 워크플로가 6시간마다 자동으로 점검합니다.
