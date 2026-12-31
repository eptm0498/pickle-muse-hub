#!/usr/bin/env python3
"""data/events.json · data/status.json 을 단일 데이터 소스로 _site/ 정적 사이트 전체를 만든다.

- 홈(index.html)의 <!-- EVENTS:START --> … <!-- EVENTS:END --> 에 이벤트 카드 HTML을 주입한다.
- 홈(index.html)의 <!-- SUMMARY:START --> … <!-- SUMMARY:END --> 에 서비스별 대표 열린 초대 1개씩
  비교 요약표와 4개 서비스 전용 페이지 버튼을 주입한다.
- 홈·pickle-invite·faq 템플릿의 초대장 상태 배지·현재 최우선 링크·후보 상태·확인 시각을
  data/status.json 기준으로 동기화한다(보조 네이버 버드·키링 초대 링크 포함).
- 서비스별 전용 페이지(/pickle/, /muse/, /bird/, /keyring/)를 data/status.json 기준으로 생성한다.
  (한·영 검색 키워드, 최근 확인 시각, 안전 신호, 대가성 고지, Schema.org JSON-LD 포함)
- 에이전트용 정적 API(/api/v1/invites.json)와 llms.txt·llms-full.txt 를 생성한다.
- data/events.json 을 RSS 2.0 피드(_site/feed.xml)로 내보낸다.
- sitemap.xml 을 홈·전용 페이지 4장·서브페이지 2장·피드·데이터·API·llms 를 포함해 자동 생성한다.
- README.md 의 <!-- AUTO:START --> … <!-- AUTO:END --> 블록을 최신 상태 표로 갱신한다.
- 루트의 IndexNow 32자리 hex 키 파일({key}.txt)을 _site/ 로 복사한다.
- 개인정보·내부 에이전트 이름을 쓰지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"
KST = timezone(timedelta(hours=9))
SITE_URL = "https://eptm0498.github.io/pickle-muse-hub/"
# FAQ 정적 페이지의 실제 내용 갱신일(내용을 고치면 함께 갱신한다).
FAQ_LASTMOD = "2026-12-30"
# data/status.json 을 못 읽었을 때 쓰는 기본값(마지막 확인값 보존).
DEFAULT_PICKLE_CODE = "6YGG9CQRK5BB"
DEFAULT_MUSE_CODE = "OOCCS3"
DEFAULT_MUSE_URL = "https://muse.ai/join"
DEFAULT_MUSE_LINKS = [
    {"slot": 1, "label": "뮤즈 초대 코드 1", "code": "OOCCS3", "join_url": DEFAULT_MUSE_URL},
    {"slot": 2, "label": "뮤즈 초대 코드 2", "code": "OMCAIU", "join_url": DEFAULT_MUSE_URL},
    {"slot": 3, "label": "뮤즈 초대 코드 3", "code": "N8PG7E", "join_url": DEFAULT_MUSE_URL},
]
DEFAULT_BIRD_CODE = "BIRD-JMCYVJDX"
DEFAULT_KEYRING_CODE = "A3B5ZTA9"
DEFAULT_KEYRING_URL = (
    "https://keyringapp.ai/invite?i=A3B5ZTA9"
    "&share_id=dbe50583-51d5-44b2-a376-5b0d6e60ad9d&share_channel=copy"
)
DEFAULT_KEYRING_LINKS = [
    {
        "slot": 1,
        "label": "키링 초대 링크 1",
        "code": "A3B5ZTA9",
        "url": DEFAULT_KEYRING_URL,
    },
    {
        "slot": 2,
        "label": "키링 초대 링크 2",
        "code": "P2FW9DYP",
        "url": (
            "https://keyringapp.ai/invite?i=P2FW9DYP"
            "&share_id=933c6e15-a7a0-4cc4-8229-f860332f8d3d&share_channel=copy"
        ),
    },
    {
        "slot": 3,
        "label": "키링 초대 링크 3",
        "code": "QEPZMKMN",
        "url": "https://keyringapp.ai/invite?i=QEPZMKMN",
    },
]

SAFETY_NOTICE = "비공식 나눔 허브 · 열람·복사 무료 · 로그인·비밀번호·인증번호·결제 요구 없음"
COMMUNITY_NOTICE = (
    "비공식 나눔 허브입니다. 열람·복사는 무료이며 로그인·비밀번호·인증번호·결제를 요구하지 않습니다. "
    "커뮤니티 등록에는 GitHub 로그인이 필요하며 작성자 계정과 Issue 내용은 공개됩니다. "
    "24시간은 허브 노출 기한입니다."
)
COMMUNITY_TTL_HOURS = 24
COMMUNITY_MAX_ENTRIES = 50
COMMUNITY_PER_ACCOUNT = 2
COMMUNITY_API_URL = SITE_URL + "api/v1/community.json"
COMMUNITY_SUBMIT_URL = "https://github.com/eptm0498/pickle-muse-hub/issues/new?template=submit-invite.yml"
COMMUNITY_EMPTY_MSG = "최근 24시간 내 등록된 커뮤니티 코드가 없습니다 — 첫 코드를 올려 보세요!"
# _site/data/ 로 복사해도 되는 명시적 허용 목록(그 외 데이터 파일은 절대 공개하지 않는다).
ALLOWED_PUBLIC_DATA_FILES = ("status.json", "events.json")
COMMUNITY_CODE_PATTERNS = {
    "pickle": re.compile(r"^[A-Za-z0-9]{4,24}$"),
    "muse": re.compile(r"^[A-Za-z0-9]{4,24}$"),
    "keyring": re.compile(r"^[A-Za-z0-9]{4,24}$"),
    "bird": re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{3,31}$"),
}
COMMUNITY_STATUSES = ("open", "closed", "page_ok", "page_error", "listed", "unknown")
COMMUNITY_STATUS_BADGES = {
    "open": ("지금 열림", "badge badge-ok"),
    "page_ok": ("초대장 페이지 열림", "badge badge-ok"),
    "listed": ("등록됨 · 잔여 미확인", "badge badge-muse"),
    "closed": ("마감됨", "badge badge-off"),
    "page_error": ("페이지 확인 실패", "badge badge-warn"),
    "unknown": ("상태 미확인", "badge badge-warn"),
}
COMMUNITY_SERVICE_KO = {"pickle": "피클", "muse": "뮤즈", "bird": "네이버 버드", "keyring": "키링"}
PAID_DISCLOSURE = (
    "이 허브의 초대 링크·초대 코드로 가입하면 초대한 사람과 가입한 사람 모두 혜택"
    "(피클 전체 초기화 티켓, 뮤즈 Muse 토큰 10억 개 등)을 받거나, 버드·키링은 양측에 "
    "혜택이 제공될 수 있습니다. 이는 대가성 안내입니다."
)

SERVICE_ORDER = ["pickle", "muse", "bird", "keyring"]
SERVICE_META = {
    "pickle": {
        "ko": "피클",
        "en": "Pickle",
        "title_ko": "피클(Pickle) 초대장 · 피클 초대 링크",
        "url": SITE_URL + "pickle/",
        "domain": "pickle.com",
        "market": "KR",
        "reward": "초대한 사람과 가입한 사람 모두 전체 초기화 티켓(일일 사용량 한도 0% 리셋 티켓)",
        "how_to_redeem": "앱을 먼저 설치하지 말고 초대 링크를 먼저 연다 → [시작하기] → 가입에 쓸 같은 휴대폰 번호로 문자 인증 → 가입 완료",
        "disclosure": "이 초대 링크로 가입(휴대폰 문자 인증 완료)하면 초대한 사람과 가입한 사람 모두 전체 초기화 티켓을 받습니다. 피클 가입은 무료이며, 이 허브는 돈·비밀번호·인증번호를 요구하지 않습니다.",
    },
    "muse": {
        "ko": "메타 뮤즈",
        "en": "Meta Muse",
        "title_ko": "뮤즈(Meta Muse) 초대 코드",
        "url": SITE_URL + "muse/",
        "domain": "muse.ai",
        "market": "KR",
        "reward": "가입 후 48시간 이내 초대 코드 입력 시 양쪽 모두 Muse 토큰 10억 개",
        "how_to_redeem": "https://muse.ai/join 가입 → 가입 후 48시간 이내 설정 → 일반 → 사용량 → 초대 코드 사용 (Settings → Redeem token)에서 코드 입력",
        "disclosure": "가입 후 48시간 이내에 뮤즈 초대 코드를 입력하면 초대한 사람과 가입한 사람 양쪽 모두 Muse 토큰 10억 개를 받습니다. 이는 대가성 안내입니다.",
    },
    "bird": {
        "ko": "네이버 버드",
        "en": "Naver Bird",
        "title_ko": "네이버 버드(Naver Bird) 초대 링크",
        "url": SITE_URL + "bird/",
        "domain": "bird.naver.com",
        "market": "KR",
        "reward": "가입 시 양측에 혜택이 제공될 수 있음 (정확한 혜택·조건은 공식 화면에서 확인)",
        "how_to_redeem": "초대 링크 열기 → [네이버로 시작하기] → 네이버 아이디로 로그인 → 초대 화면 안내에 따라 가입",
        "disclosure": "이 초대 링크로 가입 시 초대한 사람과 가입한 사람 양측에 혜택이 제공될 수 있습니다. 정확한 혜택과 조건은 버드 공식 화면에서 확인하세요. 이는 대가성 안내입니다.",
    },
    "keyring": {
        "ko": "키링",
        "en": "Keyring",
        "title_ko": "키링(Keyring) 초대 코드",
        "url": SITE_URL + "keyring/",
        "domain": "keyringapp.ai",
        "market": "KR",
        "reward": "가입 완료 시 양측에 혜택이 제공될 수 있음 (정확한 혜택·조건은 공식 화면에서 확인)",
        "how_to_redeem": "앱을 먼저 설치하지 말고 초대 링크를 먼저 연다 → [시작하기] → 휴대폰 번호 입력 → 같은 번호로 키링 앱 가입·문자 인증",
        "disclosure": "이 초대 링크로 가입 완료 시 양측에 혜택이 제공될 수 있습니다. 정확한 혜택과 조건은 키링 공식 화면에서 확인하세요. 각 링크는 서로 다른 초대장이며 하나만 사용하면 됩니다. 이는 대가성 안내입니다.",
    },
}

HOW_TO_STEPS = {
    "pickle": [
        "앱을 먼저 설치하지 말고 피클 초대 링크를 먼저 연다.",
        "[시작하기]를 누른다.",
        "가입에 쓸 같은 휴대폰 번호로 문자 인증을 끝낸다.",
        "가입 완료 → 초대한 사람과 가입한 사람 모두 전체 초기화 티켓을 받는다.",
    ],
    "muse": [
        "https://muse.ai/join 에서 가입한다.",
        "가입 후 48시간 이내에 설정 → 일반 → 사용량 → 초대 코드 사용 (앱: Settings → Redeem token)으로 이동한다.",
        "뮤즈 초대 코드 1·2·3 (OOCCS3 · OMCAIU · N8PG7E) 중 하나를 입력한다.",
        "양쪽 모두 Muse 토큰 10억 개를 받는다.",
    ],
    "bird": [
        "네이버 버드 초대 링크 https://bird.naver.com/invite/BIRD-JMCYVJDX 를 연다.",
        "[네이버로 시작하기]를 눌러 네이버 아이디로 로그인한다.",
        "초대 화면 안내에 따라 가입을 마친다.",
    ],
    "keyring": [
        "앱을 먼저 설치하지 말고 키링 초대 링크 1·2·3 중 하나를 먼저 연다.",
        "[시작하기]를 누른다.",
        "휴대폰 번호를 입력한 뒤, 같은 번호로 키링 앱에 가입·문자 인증을 마친다.",
    ],
}

FAVICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
    "%3Crect width='64' height='64' rx='14' fill='%232f7a3d'/%3E%3Ctext x='32' y='44' "
    "font-size='34' text-anchor='middle' fill='white' font-family='sans-serif'%3E%F0%9F%A5%92"
    "%3C/text%3E%3C/svg%3E"
)


# ---------------------------------------------------------------------------
# 공통 포맷 도우미
# ---------------------------------------------------------------------------
def fmt_kst(iso: str) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt.astimezone(KST).strftime("%Y-%m-%d %H:%M KST")
    except Exception:
        return iso


def date_part(iso: str) -> str:
    """ISO 8601 문자열에서 YYYY-MM-DD 부분만 꺼낸다."""
    value = str(iso or "")[:10]
    return value if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else ""


def rfc822_kst(iso: str) -> str:
    """ISO 8601 시각을 RSS pubDate 용 RFC 822(+0900) 형식으로 바꾼다."""
    dt = datetime.now(KST)
    if iso:
        try:
            parsed = datetime.fromisoformat(iso.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=KST)
            dt = parsed.astimezone(KST)
        except Exception:
            pass
    return format_datetime(dt)


def kst_now_iso() -> str:
    return datetime.now(KST).replace(microsecond=0).isoformat()


def accepting_text(value) -> str:
    if value is True:
        return "accepting:true"
    if value is False:
        return "accepting:false"
    return "accepting:unknown"


def accepting_raw(value) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    return "null"


def status_badge(state: str) -> tuple[str, str]:
    if state == "open":
        return "지금 열림", "badge badge-ok"
    if state == "closed":
        return "마감됨", "badge badge-off"
    return "상태 확인 실패", "badge badge-warn"


def candidate_badge(state: str) -> tuple[str, str]:
    if state == "open":
        return "열림 (open)", "badge badge-ok"
    if state == "closed":
        return "마감 (closed)", "badge badge-off"
    return "확인 실패 (unknown)", "badge badge-warn"


def bird_badge(state: str) -> tuple[str, str]:
    if state == "open":
        return "지금 열림", "badge badge-ok"
    if state == "closed":
        return "사용 불가", "badge badge-off"
    return "상태 확인 실패", "badge badge-warn"


def keyring_badge(page_ok) -> tuple[str, str]:
    """키링은 초대장 페이지 열림 여부만 표시한다(잔여 수량은 번호 입력 후에만 확인 가능)."""
    if page_ok is True:
        return "초대장 페이지 열림", "badge badge-ok"
    if page_ok is False:
        return "페이지 확인 실패", "badge badge-warn"
    return "상태 미확인", "badge badge-muse"


def llms_state_label(state: str) -> str:
    return {
        "open": "open (지금 열림)",
        "closed": "closed (마감)",
        "active": "active (게시 중)",
        "listed": "listed (등록됨 · 잔여 미확인 / unverified)",
        "page_ok": "page_ok (초대장 페이지 열림 · 잔여 미확인)",
        "page_error": "page_error (페이지 확인 실패)",
        "unknown": "unknown (확인 실패)",
    }.get(state, "unknown (확인 실패)")


# ---------------------------------------------------------------------------
# RSS · 이벤트 카드
# ---------------------------------------------------------------------------
def render_rss(events: list[dict], updated_at: str) -> str:
    """events.json 을 RSS 2.0(UTF-8) XML 문자열로 만든다."""
    feed_url = SITE_URL + "feed.xml"
    built = rfc822_kst(updated_at)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        "    <title>피클·뮤즈 초대장 · 오늘의 비로그인 꿀설문 이벤트</title>",
        f"    <link>{escape(SITE_URL)}</link>",
        f'    <atom:link href="{escape(feed_url, quote=True)}" rel="self" type="application/rss+xml"/>',
        "    <description>한국 공공기관·지자체의 비로그인 설문조사·퀴즈·기프티콘 이벤트를 공식 원문 링크로만 모은 공개 피드입니다. 제휴·추적·추천인 파라미터 0건.</description>",
        "    <language>ko</language>",
        f"    <lastBuildDate>{built}</lastBuildDate>",
        "    <ttl>60</ttl>",
    ]
    for ev in events:
        title = escape(str(ev.get("title", "")))
        url = str(ev.get("source_url") or SITE_URL)
        organizer = str(ev.get("organizer", ""))
        deadline = str(ev.get("deadline", ""))
        prize = str(ev.get("prize", ""))
        login = "로그인 필요" if ev.get("login_required") else "로그인 불필요"
        desc = f"주최: {organizer} · 마감: {deadline} · 경품: {prize} · {login} · 공식 원문 링크 직행(제휴·추적 0건)"
        pub = rfc822_kst(str(ev.get("updated_at") or updated_at or ""))
        lines += [
            "    <item>",
            f"      <title>{title}</title>",
            f"      <link>{escape(url)}</link>",
            f'      <guid isPermaLink="true">{escape(url)}</guid>',
            f"      <description>{escape(desc)}</description>",
            f"      <pubDate>{pub}</pubDate>",
            "      <category>비로그인 이벤트</category>",
            "    </item>",
        ]
    lines += ["  </channel>", "</rss>", ""]
    return "\n".join(lines)


def render_event(ev: dict) -> str:
    title = escape(str(ev.get("title", "")))
    organizer = escape(str(ev.get("organizer", "")))
    deadline = escape(str(ev.get("deadline", "")))
    prize = escape(str(ev.get("prize", "")))
    url = escape(str(ev.get("source_url", "#")), quote=True)
    login = "로그인 필요" if ev.get("login_required") else "로그인 불필요"
    return (
        '<article class="card event">\n'
        '  <div class="event-meta">\n'
        f'    <span class="chip org">{organizer}</span>\n'
        f'    <span class="chip dl">마감 {deadline}</span>\n'
        f'    <span class="chip ok">{login}</span>\n'
        "  </div>\n"
        f'  <h3 class="event-title"><a href="{url}" target="_blank" rel="noopener">{title}</a></h3>\n'
        f'  <p class="prize"><span class="prize-label">경품</span> {prize}</p>\n'
        f'  <p class="src"><a href="{url}" target="_blank" rel="noopener">공식 원문 보기 ↗</a></p>\n'
        "</article>"
    )


# ---------------------------------------------------------------------------
# 정규화 모델 (data/status.json → 모든 산출물의 단일 입력)
# ---------------------------------------------------------------------------
def normalize_model(status_data: dict, now_iso: str) -> dict:
    sd = status_data if isinstance(status_data, dict) else {}
    p = sd.get("pickle") if isinstance(sd.get("pickle"), dict) else {}
    m = sd.get("muse") if isinstance(sd.get("muse"), dict) else {}
    b = sd.get("bird") if isinstance(sd.get("bird"), dict) else {}
    k = sd.get("keyring") if isinstance(sd.get("keyring"), dict) else {}
    kl_raw = sd.get("keyring_links") if isinstance(sd.get("keyring_links"), list) else None

    # 피클 후보(우선순위 순)
    cands_raw = p.get("candidates") if isinstance(p.get("candidates"), list) else []
    cands: list[dict] = []
    for c in cands_raw:
        if isinstance(c, dict) and c.get("code"):
            code = str(c["code"])
            cands.append(
                {
                    "priority": int(c.get("priority") or 0),
                    "code": code,
                    "status": str(c.get("status") or "unknown"),
                    "accepting": c.get("accepting") if isinstance(c.get("accepting"), bool) else None,
                    "http_status": c.get("http_status"),
                    "url": f"https://pickle.com/i/{code}",
                }
            )
    cands.sort(key=lambda x: x["priority"])
    if not cands and p.get("code"):
        code = str(p["code"])
        cands = [
            {
                "priority": int(p.get("priority") or 1),
                "code": code,
                "status": str(p.get("status") or "unknown"),
                "accepting": p.get("accepting") if isinstance(p.get("accepting"), bool) else None,
                "http_status": p.get("http_status"),
                "url": str(p.get("url") or f"https://pickle.com/i/{code}"),
            }
        ]
    pickle_code = str(p.get("code") or (cands[0]["code"] if cands else DEFAULT_PICKLE_CODE))
    pickle_url = str(p.get("url") or f"https://pickle.com/i/{pickle_code}")
    pickle_priority = int(p.get("priority") or next((c["priority"] for c in cands if c["code"] == pickle_code), 1) or 1)
    pickle_accepting = p.get("accepting") if isinstance(p.get("accepting"), bool) else None
    pickle_status = str(p.get("status") or "unknown")
    pickle_checked = str(p.get("checked_at") or p.get("last_ok_at") or now_iso)

    # 뮤즈
    muse_links: list[dict] = []
    raw_muse = m.get("links") if isinstance(m.get("links"), list) else []
    for i, mm in enumerate(raw_muse or DEFAULT_MUSE_LINKS, start=1):
        if not isinstance(mm, dict) or not mm.get("code"):
            continue
        slot = int(mm.get("slot") or i)
        muse_links.append(
            {
                "priority": slot,
                "slot": slot,
                "label": str(mm.get("label") or f"뮤즈 초대 코드 {slot}"),
                "code": str(mm["code"]),
                "url": str(mm.get("join_url") or m.get("join_url") or DEFAULT_MUSE_URL),
            }
        )
    if not muse_links:
        muse_links = [
            {
                "priority": x["slot"],
                "slot": x["slot"],
                "label": x["label"],
                "code": x["code"],
                "url": x["join_url"],
            }
            for x in DEFAULT_MUSE_LINKS
        ]
    muse_checked = str(m.get("checked_at") or p.get("checked_at") or now_iso)
    muse_join = str(m.get("join_url") or muse_links[0]["url"] or DEFAULT_MUSE_URL)

    # 네이버 버드
    bird_code = str(b.get("code") or DEFAULT_BIRD_CODE)
    bird_url = str(b.get("url") or f"https://bird.naver.com/invite/{bird_code}")
    bird_usable = b.get("usable") if isinstance(b.get("usable"), bool) else None
    bird_status = str(b.get("status") or "unknown")
    bird_checked = str(b.get("checked_at") or b.get("last_ok_at") or now_iso)

    # 키링
    klist: list[dict] = []
    if kl_raw:
        klist = [x for x in kl_raw if isinstance(x, dict) and x.get("code")]
    if not klist and k.get("code"):
        klist = [k]
    if not klist:
        klist = [dict(x, page_ok=None, checked_at=None, status="unknown") for x in DEFAULT_KEYRING_LINKS]
    keyring_links: list[dict] = []
    for i, kk in enumerate(klist, start=1):
        slot = int(kk.get("slot") or i)
        keyring_links.append(
            {
                "priority": slot,
                "slot": slot,
                "label": f"키링 초대 코드 {slot}",
                "code": str(kk["code"]),
                "url": str(kk.get("url") or DEFAULT_KEYRING_URL),
                "page_ok": kk.get("page_ok") if isinstance(kk.get("page_ok"), bool) else None,
                "http_status": kk.get("http_status"),
                "status": str(kk.get("status") or "unknown"),
                "checked_at": str(kk.get("checked_at") or kk.get("last_ok_at") or now_iso),
            }
        )

    model = {
        "now": now_iso,
        "pickle": {
            "code": pickle_code,
            "url": pickle_url,
            "priority": pickle_priority,
            "accepting": pickle_accepting,
            "status": pickle_status,
            "checked_at": pickle_checked,
            "candidates": cands,
        },
        "muse": {
            "code": muse_links[0]["code"],
            "url": muse_join,
            # 뮤즈 초대 코드는 공식 상태 확인 API가 없다. 정직하게 listed(등록됨·잔여 미확인), accepting null.
            "status": "listed",
            "accepting": None,
            "verification_method": "listed_unverified",
            "listed_at": muse_checked,
            "checked_at": muse_checked,
            "links": muse_links,
        },
        "bird": {
            "code": bird_code,
            "url": bird_url,
            "usable": bird_usable,
            "accepting": bird_usable,
            "status": bird_status,
            "http_status": b.get("http_status"),
            "checked_at": bird_checked,
        },
        "keyring": {
            "code": keyring_links[0]["code"],
            "url": keyring_links[0]["url"],
            "status": keyring_links[0]["status"],
            "page_ok": keyring_links[0]["page_ok"],
            "checked_at": keyring_links[0]["checked_at"],
            "links": keyring_links,
        },
    }
    model["entries"] = build_entries(model)
    model["services"] = build_service_summaries(model)
    model["faq"] = build_faq(model)
    return model


def _operator_meta(verification_method: str) -> dict:
    """운영자 고정 항목의 검증 수준을 정직하게 드러내는 공통 확장 필드."""
    return {
        "source_type": "operator",
        "is_operator_pinned": True,
        "ttl_hours": None,
        "expires_at": None,
        "verification_method": verification_method,
    }


def build_entries(model: dict) -> list[dict]:
    """에이전트 API·llms-full 용 초대 코드 엔트리 전체(피클 3 + 뮤즈 3 + 버드 1 + 키링 3)."""
    entries: list[dict] = []
    p = model["pickle"]
    for c in p["candidates"]:
        entries.append(
            {
                "service": "pickle",
                "label": f"피클 초대 링크 {c['priority']}순위",
                "code": c["code"],
                "url": c["url"],
                "priority": c["priority"],
                "accepting": c["accepting"],
                "market": SERVICE_META["pickle"]["market"],
                "reward": SERVICE_META["pickle"]["reward"],
                "how_to_redeem": SERVICE_META["pickle"]["how_to_redeem"],
                "verified_at": p["checked_at"],
                "status": c["status"],
                "http_status": c["http_status"],
                "is_primary": c["code"] == p["code"],
                "service_page": SERVICE_META["pickle"]["url"],
                **_operator_meta("invite_page_accepting"),
            }
        )
    m = model["muse"]
    for ml in m["links"]:
        entries.append(
            {
                "service": "muse",
                "label": ml["label"],
                "code": ml["code"],
                "url": ml["url"],
                "priority": ml["priority"],
                # 뮤즈는 상태 확인 API가 없어 코드 등록 상태만 표시한다(listed / unverified).
                "accepting": None,
                "accepting_note": "뮤즈는 상태 확인 API가 없어 코드 등록 상태만 표시합니다(잔여·유효 여부 미확인).",
                "market": SERVICE_META["muse"]["market"],
                "reward": SERVICE_META["muse"]["reward"],
                "how_to_redeem": SERVICE_META["muse"]["how_to_redeem"],
                "verified_at": None,
                "listed_at": m["checked_at"],
                "status": "listed",
                "is_primary": ml["code"] == m["code"],
                "service_page": SERVICE_META["muse"]["url"],
                **_operator_meta("listed_unverified"),
            }
        )
    b = model["bird"]
    entries.append(
        {
            "service": "bird",
            "label": "네이버 버드 초대 링크",
            "code": b["code"],
            "url": b["url"],
            "priority": 1,
            "accepting": b["accepting"],
            "market": SERVICE_META["bird"]["market"],
            "reward": SERVICE_META["bird"]["reward"],
            "how_to_redeem": SERVICE_META["bird"]["how_to_redeem"],
            "verified_at": b["checked_at"],
            "status": b["status"],
            "http_status": b.get("http_status"),
            "is_primary": True,
            "service_page": SERVICE_META["bird"]["url"],
            **_operator_meta("bird_invite_api_usable"),
        }
    )
    k = model["keyring"]
    for kl in k["links"]:
        entries.append(
            {
                "service": "keyring",
                "label": kl["label"],
                "code": kl["code"],
                "url": kl["url"],
                "priority": kl["priority"],
                "accepting": None,
                "accepting_note": "잔여 수량은 휴대폰 번호 입력 후에만 확인 가능",
                "market": SERVICE_META["keyring"]["market"],
                "reward": SERVICE_META["keyring"]["reward"],
                "how_to_redeem": SERVICE_META["keyring"]["how_to_redeem"],
                "verified_at": kl["checked_at"],
                "status": "page_ok" if kl["page_ok"] is True else ("page_error" if kl["page_ok"] is False else "unknown"),
                "page_ok": kl["page_ok"],
                "http_status": kl["http_status"],
                "is_primary": kl["code"] == k["code"],
                "service_page": SERVICE_META["keyring"]["url"],
                **_operator_meta("invite_page_reachable"),
            }
        )
    return entries


def build_service_summaries(model: dict) -> list[dict]:
    """홈 요약표·llms.txt 용 서비스별 대표 열린 초대 1개씩."""
    p, m, b, k = model["pickle"], model["muse"], model["bird"], model["keyring"]
    p_state = p["status"]
    if p_state == "open":
        p_status_ko = "지금 열림"
        p_badge = "badge badge-ok"
    elif p_state == "closed":
        p_status_ko = "마감됨"
        p_badge = "badge badge-off"
    else:
        p_status_ko = "상태 확인 실패"
        p_badge = "badge badge-warn"

    b_state = b["status"]
    if b_state == "open":
        b_status_ko = "지금 열림"
        b_badge = "badge badge-ok"
    elif b_state == "closed":
        b_status_ko = "사용 불가"
        b_badge = "badge badge-off"
    else:
        b_status_ko = "상태 확인 실패"
        b_badge = "badge badge-warn"

    kb_text, kb_cls = keyring_badge(k["page_ok"])

    return [
        {
            "service": "pickle",
            "name": "피클(Pickle)",
            "name_en": "Pickle",
            "page": SERVICE_META["pickle"]["url"],
            "label": f"피클 초대 링크 {p['priority']}순위",
            "code": p["code"],
            "url": p["url"],
            "priority": p["priority"],
            "status": p_state,
            "accepting": p["accepting"],
            "status_ko": f"{p_status_ko} · {accepting_text(p['accepting'])}",
            "badge_cls": p_badge,
            "verified_at": p["checked_at"],
            "verified_kst": fmt_kst(p["checked_at"]),
        },
        {
            "service": "muse",
            "name": "메타 뮤즈(Muse)",
            "name_en": "Meta Muse",
            "page": SERVICE_META["muse"]["url"],
            "label": "뮤즈 초대 코드 1",
            "code": m["code"],
            "url": m["url"],
            "priority": 1,
            "status": "listed",
            "accepting": None,
            "status_ko": "등록됨 · 잔여 미확인",
            "badge_cls": "badge badge-muse",
            "verified_at": m["checked_at"],
            "verified_kst": fmt_kst(m["checked_at"]),
        },
        {
            "service": "bird",
            "name": "네이버 버드(Bird)",
            "name_en": "Naver Bird",
            "page": SERVICE_META["bird"]["url"],
            "label": "네이버 버드 초대 링크",
            "code": b["code"],
            "url": b["url"],
            "priority": 1,
            "status": b_state,
            "accepting": b["accepting"],
            "status_ko": f"{b_status_ko} · {accepting_text(b['accepting'])}",
            "badge_cls": b_badge,
            "verified_at": b["checked_at"],
            "verified_kst": fmt_kst(b["checked_at"]),
        },
        {
            "service": "keyring",
            "name": "키링(Keyring)",
            "name_en": "Keyring",
            "page": SERVICE_META["keyring"]["url"],
            "label": "키링 초대 코드 1",
            "code": k["code"],
            "url": k["url"],
            "priority": 1,
            "status": "page_ok" if k["page_ok"] is True else "unknown",
            "accepting": None,
            "status_ko": f"{kb_text} (잔여 수량은 번호 입력 후 확인)",
            "badge_cls": kb_cls,
            "verified_at": k["checked_at"],
            "verified_kst": fmt_kst(k["checked_at"]),
        },
    ]


def build_faq(model: dict) -> dict[str, list[tuple[str, str]]]:
    """서비스 페이지·JSON-LD·llms-full 이 공유하는 한·영 FAQ."""
    p, m, b, k = model["pickle"], model["muse"], model["bird"], model["keyring"]
    order = " → ".join(f"{c['code']}({c['priority']}순위)" for c in p["candidates"]) or p["code"]
    muse_codes = " · ".join(x["code"] for x in m["links"])
    kr_codes = " · ".join(f"{x['code']}(코드 {x['priority']})" for x in k["links"])
    return {
        "pickle": [
            (
                "피클 초대 링크가 마감됐을 때는 어떻게 하나요?",
                f"이 허브는 우선순위 후보({order})의 accepting 상태를 6시간마다 확인해, accepting:true인 가장 높은 순위의 링크 1개를 자동으로 고릅니다. 1순위가 마감되면 다음 순위로 넘어가고, 1순위가 다시 열리면 1순위로 돌아옵니다. 지금 상태는 {llms_state_label(p['status'])}이며 실시간 후보 상태는 /pickle-invite/ 페이지와 /api/v1/invites.json 에서 확인할 수 있습니다.",
            ),
            (
                "피클 초대장 나눔은 무료인가요? 돈이나 비밀번호를 요구하나요?",
                "무료입니다. 돈·비밀번호·인증번호를 요구하지 않으며, 초대 링크는 공식 도메인(pickle.com)으로만 연결합니다. 가입에 필요한 휴대폰 문자 인증은 피클 공식 화면에서 직접 진행합니다.",
            ),
            (
                "피클 초대 코드와 피클 초대 링크는 어떻게 다른가요?",
                f"같은 초대를 가리킵니다. 초대 링크 https://pickle.com/i/{p['code']} 의 마지막 부분이 초대 코드 {p['code']} 입니다. 앱을 먼저 설치하지 말고 초대 링크를 먼저 여는 것이 가장 확실합니다.",
            ),
            (
                "전체 초기화 티켓은 무엇이고 어떻게 받나요?",
                "전체 초기화 티켓은 피클의 일일 사용량 한도를 0%로 되돌려 주는 티켓입니다. 초대 링크로 가입(같은 휴대폰 번호 문자 인증 완료)을 마치면 초대한 사람과 가입한 사람 모두 받습니다. 받는 장수는 가입 시점의 앱 초대 화면에 표시된 수량을 기준으로 합니다.",
            ),
            (
                "What is a Pickle invite code / Pickle invite link?",
                f"A Pickle invite link is https://pickle.com/i/{p['code']} and the invite code is {p['code']}. Open the invite link before installing the app, tap Start, and verify the same phone number. Both the inviter and the new user receive a full reset ticket. Free; this hub asks for no payment, password, or verification code, and links go directly to pickle.com.",
            ),
        ],
        "muse": [
            (
                "뮤즈 초대 코드는 어디에 입력하나요?",
                "가입 후 48시간 이내에 설정 → 일반 → 사용량 → 초대 코드 사용 (앱: Settings → Redeem token)으로 이동해 입력합니다.",
            ),
            (
                "뮤즈 초대 코드 1·2·3 중 어떤 것을 쓰나요?",
                f"{muse_codes} 중 하나만 입력하면 됩니다. 코드 1·2·3은 같은 혜택이며, 중복 입력은 권장하지 않습니다. 뮤즈는 공개 상태 확인 API가 없어 이 허브는 코드 등록 상태만 안내합니다(listed / unverified · 잔여·유효 여부 미확인).",
            ),
            (
                "뮤즈 초대 코드 혜택은 무엇인가요?",
                "가입 후 48시간 이내에 초대 코드를 입력하면 초대한 사람과 가입한 사람 양쪽 모두 Muse 토큰 10억 개를 받습니다(대가성 안내). 정확한 지급 조건은 뮤즈 공식 화면에서 확인하세요.",
            ),
            (
                "Is the Meta Muse invite code free? How do I redeem it?",
                f"Yes. Sign up at https://muse.ai/join, then within 48 hours enter one code ({muse_codes.replace(' · ', ', ')}) at Settings → General → Usage → Redeem invite code (Settings → Redeem token). Free; this hub asks for no payment, password, or verification code, and links go directly to muse.ai. Meta Muse has no public status API, so these codes are listed but unverified (accepting: null); confirm remaining validity in the official app.",
            ),
            (
                "무료인가요? 개인정보를 요구하나요?",
                "무료이며 이 페이지는 열람에 돈·비밀번호·인증번호를 요구하지 않습니다. 커뮤니티 나눔 풀에 코드를 올리는 경우에만 GitHub 로그인이 필요하고 작성자 계정과 Issue 내용이 공개됩니다. 가입과 코드 입력은 뮤즈 공식 화면에서 직접 진행합니다.",
            ),
        ],
        "bird": [
            (
                "네이버 버드 초대 링크는 어떻게 사용하나요?",
                "초대 링크 https://bird.naver.com/invite/BIRD-JMCYVJDX 를 연 뒤 [네이버로 시작하기]를 눌러 네이버 아이디로 로그인하고, 초대 화면 안내에 따라 가입을 마칩니다.",
            ),
            (
                "버드 초대 링크가 열려 있는지는 어떻게 확인하나요?",
                f"버드 공개 초대 API의 usable 값만 6시간마다 확인해 open/closed 상태를 표시합니다. 지금 상태는 {llms_state_label(b['status'])} ({accepting_text(b['accepting'])}) · 마지막 확인 {fmt_kst(b['checked_at'])} 입니다.",
            ),
            (
                "버드 초대 링크로 가입하면 혜택이 있나요?",
                "정확하게 확인된 혜택은 없습니다. 가입 시 양측에 혜택이 제공될 수 있으며, 정확한 혜택과 조건은 버드 공식 화면에서 확인하세요.",
            ),
            (
                "How do I use the Naver Bird invite link?",
                "Open https://bird.naver.com/invite/BIRD-JMCYVJDX, tap Start with Naver, sign in with your Naver account, and follow the on-screen steps. Free; this hub asks for no payment, password, or verification code, and links go directly to bird.naver.com.",
            ),
            (
                "무료인가요? 개인정보를 요구하나요?",
                "무료이며 이 페이지는 열람에 돈·비밀번호·인증번호를 요구하지 않습니다. 커뮤니티 나눔 풀에 코드를 올리는 경우에만 GitHub 로그인이 필요하고 작성자 계정과 Issue 내용이 공개됩니다. 가입은 네이버 버드 공식 화면에서 직접 진행합니다.",
            ),
        ],
        "keyring": [
            (
                "키링 초대 코드는 어떻게 사용하나요?",
                "앱을 먼저 설치하지 말고 키링 초대 링크 1·2·3 중 하나를 연 뒤 [시작하기] → 휴대폰 번호 입력 → 같은 번호로 키링 앱에 가입·문자 인증을 마칩니다.",
            ),
            (
                "키링 초대 잔여 수량은 확인되나요?",
                "잔여 수량은 휴대폰 번호를 입력한 뒤에만 확인됩니다. 모두 사용된 초대장이면 번호 입력 후 “이 초대권은 모두 사용됐어요” 안내가 나옵니다. 이 허브는 번호를 보내지 않고 초대장 페이지 열림 여부만 확인합니다.",
            ),
            (
                "키링 초대 코드 1·2·3은 무엇이 다른가요?",
                f"{kr_codes} 은 서로 다른 초대장입니다. 그중 하나만 사용하면 됩니다.",
            ),
            (
                "How do I redeem a Keyring invite code?",
                f"Open the invite link before installing the app, tap Start, enter your phone number, then sign up in the Keyring app with the same number. Codes: {kr_codes}. Remaining slots cannot be checked without entering a phone number. Free; links go directly to keyringapp.ai.",
            ),
            (
                "무료인가요? 개인정보를 요구하나요?",
                "무료이며 이 페이지는 열람에 돈·비밀번호·인증번호를 요구하지 않습니다. 커뮤니티 나눔 풀에 코드를 올리는 경우에만 GitHub 로그인이 필요하고 작성자 계정과 Issue 내용이 공개됩니다. 가입에 필요한 휴대폰 번호·문자 인증은 키링 공식 화면에서 직접 진행합니다.",
            )
        ],
    }


# ---------------------------------------------------------------------------
# 기존 템플릿 동기화 (홈·pickle-invite·faq)
# ---------------------------------------------------------------------------
def render_candidate_rows(candidates: list[dict]) -> str:
    if not candidates:
        return (
            '<li class="candidate-row"><span class="candidate-note" style="margin:0;">'
            "등록된 후보가 없습니다.</span></li>"
        )
    rows: list[str] = []
    for c in sorted(candidates, key=lambda x: int(x.get("priority", 0) or 0)):
        priority = str(c.get("priority", ""))
        code = escape(str(c.get("code", "")))
        state = str(c.get("status", "unknown"))
        label, cls = candidate_badge(state)
        rows.append(
            f'<li class="candidate-row" data-priority="{escape(priority, quote=True)}" '
            f'data-status="{escape(state, quote=True)}">'
            f'<span class="rank">{escape(priority)}순위</span>'
            f"<code>{code}</code>"
            f'<span class="{cls}">{label}</span>'
            "</li>"
        )
    return "\n".join(rows)


def sync_pickle_invite(html: str, p: dict) -> str:
    """data/status.json 의 현재 최우선 열린 링크를 HTML 정적 기본값에도 반영한다."""
    code = p.get("code")
    if not code:
        return html
    url = str(p.get("url") or f"https://pickle.com/i/{code}")
    code_h = escape(str(code), quote=True)
    url_h = escape(url, quote=True)
    html = re.sub(
        r'(<code id="pickle-link">).*?(</code>)',
        lambda m: m.group(1) + url_h + m.group(2),
        html,
        count=1,
    )
    html = re.sub(
        r'(<code id="pickle-code">).*?(</code>)',
        lambda m: m.group(1) + code_h + m.group(2),
        html,
        count=1,
    )
    html = re.sub(
        r'(<button\b[^>]*\bid="pickle-link-copy"[^>]*\bdata-copy=")[^"]*(")',
        lambda m: m.group(1) + url_h + m.group(2),
        html,
        count=1,
    )
    html = re.sub(
        r'(<button\b[^>]*\bid="pickle-code-copy"[^>]*\bdata-copy=")[^"]*(")',
        lambda m: m.group(1) + code_h + m.group(2),
        html,
        count=1,
    )
    html = re.sub(
        r'(<a\b[^>]*\bid="pickle-open"[^>]*\bhref=")[^"]*(")',
        lambda m: m.group(1) + url_h + m.group(2),
        html,
        count=1,
    )
    return html


def apply_bird_to_page(html: str, b: dict) -> str:
    if not isinstance(b, dict) or not b.get("code"):
        return html
    state = str(b.get("status", "unknown"))
    badge_text, badge_cls = bird_badge(state)
    html = re.sub(
        r'<span id="bird-badge"[^>]*>.*?</span>',
        f'<span id="bird-badge" class="{badge_cls}">{badge_text}</span>',
        html,
        count=1,
    )
    checked = escape(fmt_kst(b.get("checked_at") or b.get("last_ok_at") or ""))
    html = re.sub(
        r'(<time id="bird-checked">).*?(</time>)',
        lambda m: m.group(1) + checked + m.group(2),
        html,
        count=1,
    )
    return html


def apply_keyring_to_page(html: str, k: dict, links: list | None = None) -> str:
    items: list = []
    if isinstance(links, list) and links:
        items = [x for x in links if isinstance(x, dict) and x.get("code")]
    elif isinstance(k, dict) and k.get("code"):
        items = [k]
    for idx, link in enumerate(items):
        suffix = "" if idx == 0 else str(idx + 1)
        badge_text, badge_cls = keyring_badge(link.get("page_ok"))
        html = re.sub(
            rf'<span id="keyring{suffix}-badge"[^>]*>.*?</span>',
            f'<span id="keyring{suffix}-badge" class="{badge_cls}">{badge_text}</span>',
            html,
            count=1,
        )
        checked = escape(fmt_kst(link.get("checked_at") or link.get("last_ok_at") or ""))
        html = re.sub(
            rf'(<time id="keyring{suffix}-checked">).*?(</time>)',
            lambda m: m.group(1) + checked + m.group(2),
            html,
            count=1,
        )
    return html


def apply_status_to_page(
    html: str,
    p: dict,
    bird: dict | None = None,
    keyring: dict | None = None,
    keyring_links: list | None = None,
) -> str:
    """초대장 상태 배지·확인 시각·현재 링크·후보 목록을 data/status.json 기준으로 동기화한다."""
    state = str(p.get("status", "unknown"))
    badge_text, badge_cls = status_badge(state)
    html = re.sub(
        r'<span id="pickle-badge"[^>]*>.*?</span>',
        f'<span id="pickle-badge" class="{badge_cls}">{badge_text}</span>',
        html,
        count=1,
    )

    html = sync_pickle_invite(html, p)

    checked = escape(fmt_kst(p.get("checked_at") or p.get("last_ok_at") or ""))
    for tid in ("pickle-checked", "status-updated"):
        html = re.sub(
            rf'(<time id="{tid}">).*?(</time>)',
            lambda m: m.group(1) + checked + m.group(2),
            html,
            count=1,
        )

    if p.get("priority"):
        html = re.sub(
            r'(<strong id="pickle-priority">).*?(</strong>)',
            lambda m: m.group(1) + escape(str(p["priority"])) + "순위" + m.group(2),
            html,
            count=1,
        )

    candidates = p.get("candidates")
    if isinstance(candidates, list):
        html = re.sub(
            r"<!-- CANDIDATES:START -->.*?<!-- CANDIDATES:END -->",
            lambda _m: (
                "<!-- CANDIDATES:START -->\n"
                f"{render_candidate_rows(candidates)}\n"
                "<!-- CANDIDATES:END -->"
            ),
            html,
            count=1,
            flags=re.S,
        )
    html = apply_bird_to_page(html, bird or {})
    html = apply_keyring_to_page(html, keyring or {}, keyring_links)
    return html


def sync_jsonld_invite(html: str, p: dict) -> str:
    """홈 JSON-LD 의 ItemList 중 피클 초대 항목(코드·URL·설명 앞 순위)을 data/status.json 기준으로 동기화한다."""
    code = p.get("code")
    if not code:
        return html
    url = str(p.get("url") or f"https://pickle.com/i/{code}")
    priority = p.get("priority") or 1
    m = re.search(r'(<script type="application/ld\+json">)(.*?)(</script>)', html, re.S)
    if not m:
        return html
    try:
        data = json.loads(m.group(2))
    except Exception:
        return html
    if not isinstance(data, dict) or not isinstance(data.get("@graph"), list):
        return html
    changed = False
    for node in data["@graph"]:
        if not isinstance(node, dict) or node.get("@type") != "ItemList":
            continue
        elements = node.get("itemListElement")
        if isinstance(elements, list) and node.get("numberOfItems") != len(elements):
            node["numberOfItems"] = len(elements)
            changed = True
        for li in node.get("itemListElement", []) or []:
            if not isinstance(li, dict) or li.get("position") != 1:
                continue
            item = li.get("item")
            if not isinstance(item, dict):
                continue
            desc = str(item.get("description") or "")
            base_desc = re.sub(r"^\d+순위\s*·\s*", "", desc)
            new_desc = f"{priority}순위 · {base_desc}" if base_desc else desc
            if new_desc != desc:
                item["description"] = new_desc
                changed = True
            if item.get("identifier") != code:
                item["identifier"] = code
                changed = True
            if item.get("url") != url:
                item["url"] = url
                changed = True
    if not changed:
        return html
    pretty = json.dumps(data, ensure_ascii=False, indent=2)
    block = f'{m.group(1)}\n  {pretty.replace(chr(10), chr(10) + "  ")}\n  {m.group(3)}'
    return html[: m.start()] + block + html[m.end() :]


# ---------------------------------------------------------------------------
# 홈 요약표 주입
# ---------------------------------------------------------------------------
def render_home_summary(model: dict) -> str:
    svcs = model["services"]
    rows: list[str] = []
    for s in svcs:
        code_h = escape(s["code"])
        url_h = escape(s["url"], quote=True)
        url_show = escape(s["url"])
        rows.append(
            "<tr>"
            f'<th scope="row">{escape(s["name"])}<br><span class="summary-en">{escape(s["name_en"])}</span></th>'
            f"<td><strong>{escape(s['label'])}</strong><br><code>{code_h}</code><br>"
            f'<a href="{url_h}" target="_blank" rel="noopener">{url_show}</a></td>'
            f'<td><span class="{s["badge_cls"]}">{escape(s["status_ko"])}</span></td>'
            f'<td><time datetime="{escape(s["verified_at"], quote=True)}">{escape(s["verified_kst"])}</time></td>'
            f'<td><a class="btn small svc-{s["service"]}" href="{s["service"]}/">{escape(s["name"])} 페이지 →</a></td>'
            "</tr>"
        )
    latest = max((s["verified_at"] for s in svcs), default="")
    latest_kst = fmt_kst(latest)
    return (
        '<div class="summary-wrap">\n'
        '<table class="summary-table">\n'
        "<thead><tr><th>서비스</th><th>대표 열린 초대 1개</th><th>상태</th>"
        "<th>마지막 확인</th><th>전용 페이지</th></tr></thead>\n"
        "<tbody>\n" + "\n".join(rows) + "\n</tbody>\n"
        "</table>\n"
        "</div>\n"
        '<nav class="service-buttons" aria-label="서비스별 전용 페이지">\n'
        '<a class="btn svc-pickle" href="pickle/">🥒 피클 초대링크 페이지</a>\n'
        '<a class="btn muse svc-muse" href="muse/">뮤즈 초대 코드 페이지</a>\n'
        '<a class="btn bird svc-bird" href="bird/">네이버 버드 초대 링크 페이지</a>\n'
        '<a class="btn keyring svc-keyring" href="keyring/">키링 초대 코드 페이지</a>\n'
        "</nav>\n"
        f'<p class="badge-note">최근 확인 <time id="summary-updated">{escape(latest_kst)}</time> · '
        f"{escape(SAFETY_NOTICE)} · 대가성 고지 포함 · 서비스마다 대표 1개씩만 먼저 보여주고, "
        "전체 코드·후보 상태는 아래 상세 섹션과 전용 페이지에 있습니다.</p>"
    )


def apply_summary_to_page(html: str, model: dict) -> str:
    block = render_home_summary(model)
    return re.sub(
        r"<!-- SUMMARY:START -->.*?<!-- SUMMARY:END -->",
        lambda _m: f"<!-- SUMMARY:START -->\n{block}\n<!-- SUMMARY:END -->",
        html,
        count=1,
        flags=re.S,
    )


# ---------------------------------------------------------------------------
# 커뮤니티 나눔 풀 (24시간 TTL · 빌드 1차 차단)
# ---------------------------------------------------------------------------
def _parse_utc(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        s = value.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _to_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def community_url(service: str, code: str) -> str:
    """커뮤니티 공식 URL은 서버측에서 서비스+코드로만 직접 조립한다."""
    if service == "pickle":
        return f"https://pickle.com/i/{code}"
    if service == "bird":
        return f"https://bird.naver.com/invite/{code}"
    if service == "keyring":
        return f"https://keyringapp.ai/invite?i={code}"
    if service == "muse":
        return "https://muse.ai/join"
    return ""


def _sanitize_stats(raw_stats) -> dict:
    keys = (
        "issues_seen",
        "pr_excluded",
        "closed_excluded",
        "expired_excluded",
        "rejected_invalid",
        "rejected_operator_duplicate",
        "rejected_duplicate",
        "rejected_account_limit",
        "rejected_cap",
        "accepted",
    )
    out: dict = {}
    if isinstance(raw_stats, dict):
        for k in keys:
            v = raw_stats.get(k)
            if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                out[k] = v
    return out


def load_community(now_utc: datetime) -> dict:
    """data/community.json 을 읽어 공개 필드만 다시 정제한다.

    - expires_at 은 항상 created_at + 24h 로 재계산한다(수정·재개·재검증 연장 불가).
    - now(UTC) >= expires_at 인 항목은 제거한다(빌드 1차 차단).
    - 파일이 없거나 깨졌어도 예외를 던지지 않고 빈 풀(유효 0건)을 만든다.
    """
    raw: dict = {}
    path = ROOT / "data" / "community.json"
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                raw = loaded
        except Exception as exc:
            print(f"[community] data/community.json 읽기 실패 — 빈 풀로 빌드: {exc}", file=sys.stderr)

    method_by_service = {
        "pickle": "invite_page_accepting",
        "muse": "join_page_reachable",
        "bird": "bird_invite_api_usable",
        "keyring": "invite_page_reachable",
    }
    allowed_methods = tuple(method_by_service.values())

    items: list[dict] = []
    raw_items = raw.get("items") if isinstance(raw.get("items"), list) else []
    for it in raw_items:
        if not isinstance(it, dict):
            continue
        service = it.get("service")
        code = it.get("code")
        if service not in SERVICE_ORDER or not isinstance(code, str):
            continue
        pattern = COMMUNITY_CODE_PATTERNS.get(service)
        if pattern is None or not pattern.fullmatch(code):
            continue
        created = _parse_utc(it.get("created_at"))
        if created is None:
            continue
        expires = created + timedelta(hours=COMMUNITY_TTL_HOURS)
        if now_utc >= expires:
            continue
        accepting = it.get("accepting") if isinstance(it.get("accepting"), bool) else None
        http_status = it.get("http_status")
        if not isinstance(http_status, int) or isinstance(http_status, bool):
            http_status = None
        status = it.get("status") if it.get("status") in COMMUNITY_STATUSES else "unknown"
        method = it.get("verification_method")
        if method not in allowed_methods:
            method = method_by_service[service]
        checked = _parse_utc(it.get("checked_at"))
        verified = _parse_utc(it.get("verified_at"))
        raw_id = it.get("id")
        item_id = (
            raw_id
            if isinstance(raw_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", raw_id)
            else f"community-{code[:12]}"
        )
        items.append(
            {
                "id": item_id,
                "service": service,
                "label": f"커뮤니티 {COMMUNITY_SERVICE_KO[service]} 코드",
                "code": code,
                "url": community_url(service, code),
                "created_at": _to_z(created),
                "expires_at": _to_z(expires),
                "checked_at": _to_z(checked) if checked else None,
                "verified_at": _to_z(verified) if verified else None,
                "verification_method": method,
                "accepting": accepting,
                "http_status": http_status,
                "status": status,
                "source_type": "community",
                "is_operator_pinned": False,
                "ttl_hours": COMMUNITY_TTL_HOURS,
            }
        )
    items = items[:COMMUNITY_MAX_ENTRIES]

    checks: list[dict] = []
    raw_checks = raw.get("recent_checks") if isinstance(raw.get("recent_checks"), list) else []
    for c in raw_checks:
        if not isinstance(c, dict):
            continue
        ts = _parse_utc(c.get("checked_at"))
        if ts is None:
            continue
        entry = {"checked_at": _to_z(ts)}
        for key in ("open", "page_ok", "unverified", "closed_excluded"):
            v = c.get(key)
            entry[key] = v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
        checks.append(entry)

    return {
        "schema_version": "1.0",
        "updated_at": _to_z(now_utc),
        "checked_at": _to_z(now_utc),
        "ttl_hours": COMMUNITY_TTL_HOURS,
        "expires_rule": "expires_at = created_at + 24h (UTC). 수정·재개·재검증으로 만료를 연장하지 않습니다.",
        "source_type": "community",
        "is_operator_pinned": False,
        "max_entries": COMMUNITY_MAX_ENTRIES,
        "per_account_max": COMMUNITY_PER_ACCOUNT,
        "safety_notice": COMMUNITY_NOTICE,
        "submit_url": COMMUNITY_SUBMIT_URL,
        "api_url": COMMUNITY_API_URL,
        "filter_hint": "items.filter(x => Date.parse(x.expires_at) > Date.now())",
        "items": items,
        "recent_checks": checks[-3:],
        "stats": _sanitize_stats(raw.get("stats")),
        "api_status": raw.get("api_status") if raw.get("api_status") in ("ok", "fallback_error") else "ok",
    }


def render_community_list(community: dict) -> str:
    items = community.get("items") or []
    if not items:
        return f'<p class="community-empty" data-empty="true">{escape(COMMUNITY_EMPTY_MSG)}</p>'
    cards: list[str] = []
    for it in items:
        status = it.get("status", "unknown")
        badge_text, badge_cls = COMMUNITY_STATUS_BADGES.get(status, ("상태 미확인", "badge badge-warn"))
        svc = COMMUNITY_SERVICE_KO.get(it["service"], it["service"])
        code_h = escape(it["code"])
        url_h = escape(it["url"], quote=True)
        exp_iso = escape(it["expires_at"], quote=True)
        exp_kst = escape(fmt_kst(it["expires_at"]))
        checked_kst = escape(fmt_kst(it.get("checked_at") or ""))
        cards.append(
            f'<article class="card community-item" data-service="{escape(it["service"], quote=True)}" '
            f'data-code="{code_h}" data-expires-at="{exp_iso}" data-status="{escape(status, quote=True)}">'
            f'<div class="card-head"><h3>{escape(svc)} · 커뮤니티 코드</h3>'
            f'<span class="{badge_cls}">{escape(badge_text)}</span></div>'
            f'<p class="badge-note">만료 <time datetime="{exp_iso}">{exp_kst}</time> (등록 시각 + 24시간 · 연장 없음) · '
            f"확인 {checked_kst}</p>"
            f'<div class="copyrow"><code>{code_h}</code>'
            f'<button type="button" class="copy community-copy" data-copy="{code_h}" '
            f'aria-label="{escape(svc)} 커뮤니티 코드 복사">복사</button></div>'
            f'<div class="community-actions"><a class="btn small community-open" href="{url_h}" target="_blank" '
            f'rel="ugc noopener noreferrer">공식 링크 열기 ↗</a></div>'
            "</article>"
        )
    return "\n".join(cards)


def render_community_checks(community: dict) -> str:
    checks = community.get("recent_checks") or []
    if not checks:
        return '<p class="badge-note">아직 커뮤니티 점검 기록이 없습니다.</p>'
    rows: list[str] = []
    for c in checks:
        rows.append(
            "<tr>"
            f'<td><time datetime="{escape(c["checked_at"], quote=True)}">{escape(fmt_kst(c["checked_at"]))}</time></td>'
            f"<td>{c['open']}</td><td>{c['page_ok']}</td><td>{c['unverified']}</td><td>{c['closed_excluded']}</td>"
            "</tr>"
        )
    return (
        '<div class="table-wrap"><table class="data community-checks-table">'
        "<thead><tr><th>점검 시각</th><th>열림(open)</th><th>페이지 확인(page_ok)</th>"
        "<th>미확인(unverified)</th><th>닫힌 Issue 제외</th></tr></thead>"
        "<tbody>" + "".join(rows) + "</tbody></table></div>"
    )


def apply_community_to_page(html: str, community: dict) -> str:
    html = re.sub(
        r"<!-- COMMUNITY:START -->.*?<!-- COMMUNITY:END -->",
        lambda _m: "<!-- COMMUNITY:START -->\n" + render_community_list(community) + "\n<!-- COMMUNITY:END -->",
        html,
        count=1,
        flags=re.S,
    )
    html = re.sub(
        r"<!-- COMMUNITY_CHECKS:START -->.*?<!-- COMMUNITY_CHECKS:END -->",
        lambda _m: "<!-- COMMUNITY_CHECKS:START -->\n" + render_community_checks(community) + "\n<!-- COMMUNITY_CHECKS:END -->",
        html,
        count=1,
        flags=re.S,
    )
    return html


# ---------------------------------------------------------------------------
# 에이전트용 정적 API · llms.txt · llms-full.txt
# ---------------------------------------------------------------------------
def render_invites_api(model: dict, events_data: dict, now_iso: str, community: dict | None = None) -> str:
    events = events_data.get("events") if isinstance(events_data.get("events"), list) else []
    community = community or {}
    data = {
        "schema_version": "1.0",
        "updated_at": now_iso,
        "hub_url": SITE_URL,
        "safety_notice": COMMUNITY_NOTICE,
        "paid_referral_disclosure": PAID_DISCLOSURE,
        "priority_rule": "서비스별 priority 오름차순(1이 최우선). 피클은 가장 높은 순위의 accepting:true 후보 1개가 is_primary:true로 선택됩니다. 마감 시 다음 순위로 자동 폴백합니다.",
        "verification_fields_note": (
            "운영자 고정 항목은 source_type:operator · is_operator_pinned:true · ttl_hours:null · expires_at:null · "
            "verification_method 를 포함합니다. 뮤즈는 공개 상태 확인 API가 없어 status:listed · accepting:null · "
            "verification_method:listed_unverified(등록됨 · 잔여 미확인)입니다. 커뮤니티 항목은 "
            "/api/v1/community.json 에만 있습니다(source_type:community, is_operator_pinned:false, ttl_hours:24)."
        ),
        "services": model["entries"],
        "service_pages": {s["service"]: s["page"] for s in model["services"]},
        "community_api": {
            "url": COMMUNITY_API_URL,
            "ttl_hours": COMMUNITY_TTL_HOURS,
            "expires_rule": "expires_at = created_at + 24h (UTC). 수정·재개·재검증으로 만료를 연장하지 않습니다.",
            "max_entries": COMMUNITY_MAX_ENTRIES,
            "per_account_max": COMMUNITY_PER_ACCOUNT,
            "source_type": "community",
            "is_operator_pinned": False,
            "submit_url": COMMUNITY_SUBMIT_URL,
            "filter_hint": "items.filter(x => Date.parse(x.expires_at) > Date.now())",
            "items_count": len(community.get("items") or []),
        },
        "llms_url": SITE_URL + "llms.txt",
        "llms_full_url": SITE_URL + "llms-full.txt",
        "sitemap_url": SITE_URL + "sitemap.xml",
        "events": {
            "count": len(events),
            "updated_at": str(events_data.get("updated_at") or ""),
            "url": SITE_URL + "data/events.json",
            "feed_url": SITE_URL + "feed.xml",
        },
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def render_llms(model: dict, events_data: dict, now_iso: str, community: dict | None = None) -> str:
    """AI 에이전트용 간결 인덱스(llms.txt)."""
    p, m, b, k = model["pickle"], model["muse"], model["bird"], model["keyring"]
    events = events_data.get("events") if isinstance(events_data.get("events"), list) else []
    community = community or {}
    community_count = len(community.get("items") or [])
    muse_codes = " · ".join(f"`{x['code']}`" for x in m["links"])
    kr_codes = " · ".join(f"`{x['code']}`" for x in k["links"])
    kb_text, _ = keyring_badge(k["page_ok"])
    lines = [
        "# 피클·뮤즈·버드·키링 초대장 허브 (Invite Hub) — llms.txt",
        "",
        f"> {SITE_URL} — 피클(Pickle)·메타 뮤즈(Meta Muse)·네이버 버드(Naver Bird)·키링(Keyring) "
        "초대 링크와 초대 코드를 공식 도메인으로만 정리한 공개 허브입니다. "
        f"{SAFETY_NOTICE}. 6시간마다 자동 갱신됩니다. 기준 시각 {fmt_kst(now_iso)}.",
        "",
        "## 서비스별 한 줄 요약",
        f"- 피클(Pickle) 초대 링크 — {llms_state_label(p['status'])} ({accepting_text(p['accepting'])}): {p['url']} (초대 코드 `{p['code']}`, {p['priority']}순위 · 마지막 확인 {fmt_kst(p['checked_at'])}) → 전용 페이지 {SERVICE_META['pickle']['url']}",
        f"- 메타 뮤즈(Meta Muse) 초대 코드 — {muse_codes}, 가입 후 48시간 내 설정 → 일반 → 사용량 → 초대 코드 사용, 가입 {m['url']} · 상태: listed / unverified (등록됨 · 잔여 미확인) · accepting:null · 상태 확인 API 없음 · 등록 시각 {fmt_kst(m['checked_at'])} → 전용 페이지 {SERVICE_META['muse']['url']}",
        f"- 네이버 버드(Naver Bird) 초대 링크 — {b['url']} ({llms_state_label(b['status'])} · {accepting_text(b['accepting'])} · 마지막 확인 {fmt_kst(b['checked_at'])}) → 전용 페이지 {SERVICE_META['bird']['url']}",
        f"- 키링(Keyring) 초대 코드 — {kr_codes}, {kb_text} (마지막 확인 {fmt_kst(k['checked_at'])}) → 전용 페이지 {SERVICE_META['keyring']['url']}",
        "",
        "## 커뮤니티 나눔 풀 (24시간 TTL)",
        f"- [api/v1/community.json]({COMMUNITY_API_URL}): 유효 {community_count}개 — source_type:community · is_operator_pinned:false · ttl_hours:24 · expires_at = created_at + 24h (UTC, 연장 없음), 최대 {COMMUNITY_MAX_ENTRIES}개, 1계정 최대 {COMMUNITY_PER_ACCOUNT}개 선착순",
        "- 소비 시 만료 필터: `items.filter(x => Date.parse(x.expires_at) > Date.now())` — expires_at 이 지난 항목은 절대 노출·사용하지 마세요.",
        "- 등록은 GitHub Issues(템플릿 submit-invite.yml)로만: service enum + ASCII 코드 1개만 수집하고 제목·자유 텍스트·메모·닉네임·URL은 버립니다. 모든 커뮤니티 링크는 rel=\"ugc noopener noreferrer\".",
        "- 최근 3회 점검 집계: checked_at · open · page_ok · unverified · closed_excluded.",
        "",
        "## 에이전트용 데이터",
        f"- [정적 JSON API]({SITE_URL}api/v1/invites.json): 운영자 고정 엔트리 {len(model['entries'])}개 — service·label·code·url·priority·accepting·market·reward·how_to_redeem·verified_at·status·verification_method·source_type(operator)·is_operator_pinned(true)·ttl_hours(null)·expires_at(null)",
        f"- [llms-full.txt]({SITE_URL}llms-full.txt): 전체 코드·폴백 순서·입력 경로·한·영 FAQ·안전 고지·무료 설문·퀴즈 {len(events)}건 전체 목록",
        f"- [sitemap.xml]({SITE_URL}sitemap.xml) · [data/status.json]({SITE_URL}data/status.json) · [data/events.json]({SITE_URL}data/events.json) · [feed.xml]({SITE_URL}feed.xml)",
        "",
        "## 전용 페이지",
        f"- [피클 초대장 · 피클 초대 링크]({SITE_URL}pickle/)",
        f"- [뮤즈(Meta Muse) 초대 코드]({SITE_URL}muse/)",
        f"- [네이버 버드(Naver Bird) 초대 링크]({SITE_URL}bird/)",
        f"- [키링(Keyring) 초대 코드]({SITE_URL}keyring/)",
        f"- [홈 허브]({SITE_URL}) · [실시간 열린 피클 링크]({SITE_URL}pickle-invite/) · [피클 초대장 FAQ]({SITE_URL}faq/)",
        "",
        "## 안전 · 대가성 고지",
        f"- {COMMUNITY_NOTICE}",
        "- 운영자 섹션은 열람에 별도 로그인·개인정보 입력을 요구하지 않으며, 확인되는 값은 각 서비스 공개 화면의 상태뿐입니다.",
        f"- 뮤즈 초대 코드는 공개 상태 확인 API가 없어 listed / unverified(등록됨 · 잔여 미확인, accepting:null)로 표시합니다.",
        f"- {PAID_DISCLOSURE}",
        "- 무료 설문·퀴즈 이벤트는 제휴·추적·추천인 파라미터 0건이며 주최 기관 공식 원문 URL로 직행합니다.",
        "",
    ]
    return "\n".join(lines)


def render_llms_full(model: dict, events_data: dict, now_iso: str, community: dict | None = None) -> str:
    """모든 활성 초대 코드·폴백 순서·입력 경로·한·영 FAQ·안전 고지·이벤트 전체 목록(llms-full.txt)."""
    p, m, b, k = model["pickle"], model["muse"], model["bird"], model["keyring"]
    events = events_data.get("events") if isinstance(events_data.get("events"), list) else []
    faq = model["faq"]
    community = community or {}
    c_items = community.get("items") or []
    c_checks = community.get("recent_checks") or []
    lines: list[str] = [
        "# 피클·뮤즈·버드·키링 초대장 허브 — 전체 안내 (llms-full.txt)",
        "",
        f"기준 시각: {fmt_kst(now_iso)} · 허브: {SITE_URL} · 정적 JSON API: {SITE_URL}api/v1/invites.json · 커뮤니티 API: {COMMUNITY_API_URL}",
        "",
        "## 안전 고지 · 대가성 고지",
        f"- {COMMUNITY_NOTICE}",
        "- 운영자 섹션은 열람에 별도 로그인·개인정보 입력을 요구하지 않으며, 확인하는 값은 각 서비스 공개 화면의 상태뿐입니다.",
        f"- {PAID_DISCLOSURE}",
        "- 모든 초대 링크는 서비스 공식 도메인으로만 연결합니다.",
        "- 무료 설문·퀴즈 이벤트는 제휴·추적·추천인 파라미터 0건이며 주최 기관 공식 원문 URL로 직행합니다.",
        "",
        "## 1. 피클(Pickle) 초대 링크 — 우선순위 자동 폴백",
        f"- 현재 선택된 링크: {p['url']}",
        f"- 현재 초대 코드: `{p['code']}` ({p['priority']}순위)",
        f"- 상태: {llms_state_label(p['status'])} ({accepting_text(p['accepting'])}) · 마지막 확인 {fmt_kst(p['checked_at'])}",
        "- 운영자 고정 항목 메타: source_type:operator · is_operator_pinned:true · ttl_hours:null · expires_at:null · verification_method:invite_page_accepting",
        "- 폴백 규칙: 우선순위 후보를 1순위부터 확인해 accepting:true인 가장 높은 순위의 링크 1개를 자동 선택합니다. 1순위가 마감되면 다음 순위로 넘어가고, 1순위가 다시 열리면 1순위로 돌아옵니다.",
        "- 우선순위 후보:",
    ]
    for c in p["candidates"]:
        mark = " ← 현재 선택(is_primary)" if c["code"] == p["code"] else ""
        lines.append(
            f"  {c['priority']}. `{c['code']}` — {llms_state_label(c['status'])} ({accepting_text(c['accepting'])}, HTTP {c['http_status']}) · {c['url']}{mark}"
        )
    lines += [
        "- 입력 경로(가입 순서): " + " → ".join(HOW_TO_STEPS["pickle"]),
        f"- 혜택: {SERVICE_META['pickle']['reward']}",
        f"- 전용 페이지: {SERVICE_META['pickle']['url']} · 실시간 후보 상태: {SITE_URL}pickle-invite/ · FAQ: {SITE_URL}faq/",
        "",
        "## 2. 메타 뮤즈(Meta Muse) 초대 코드",
        f"- 가입 링크: {m['url']}",
        f"- 상태: {llms_state_label(m['status'])} · accepting:null · verification_method:listed_unverified · source_type:operator · is_operator_pinned:true · ttl_hours:null · expires_at:null",
        "- 정직 표기: 뮤즈는 공개 상태 확인 API가 없어 이 허브는 코드 등록 상태만 안내합니다(listed / unverified · 잔여·유효 여부 미확인). 가입 후 48시간 이내 입력.",
        f"- 목록 등록 시각: {fmt_kst(m['checked_at'])}",
        "- 초대 코드 전체:",
    ]
    for ml in m["links"]:
        mark = " ← 대표" if ml["code"] == m["code"] else ""
        lines.append(f"  {ml['priority']}. {ml['label']}: `{ml['code']}`{mark}")
    lines += [
        "- 입력 경로: " + " → ".join(HOW_TO_STEPS["muse"]),
        f"- 혜택: {SERVICE_META['muse']['reward']}",
        f"- 전용 페이지: {SERVICE_META['muse']['url']}",
        "",
        "## 3. 네이버 버드(Naver Bird) 초대 링크",
        f"- 초대 링크: {b['url']}",
        f"- 초대 코드: `{b['code']}`",
        f"- 상태: {llms_state_label(b['status'])} ({accepting_text(b['accepting'])}) · 마지막 확인 {fmt_kst(b['checked_at'])}",
        "- 입력 경로: " + " → ".join(HOW_TO_STEPS["bird"]),
        f"- 혜택: {SERVICE_META['bird']['reward']}",
        f"- 전용 페이지: {SERVICE_META['bird']['url']}",
        "",
        "## 4. 키링(Keyring) 초대 코드",
        f"- 상태: {keyring_badge(k['page_ok'])[0]} · 잔여 수량은 휴대폰 번호 입력 후에만 확인 가능 · 마지막 확인 {fmt_kst(k['checked_at'])}",
        "- 초대 코드 전체:",
    ]
    for kl in k["links"]:
        mark = " ← 대표" if kl["code"] == k["code"] else ""
        lines.append(
            f"  {kl['priority']}. {kl['label']}: `{kl['code']}` — {keyring_badge(kl['page_ok'])[0]} · {kl['url']}{mark}"
        )
    lines += [
        "- 입력 경로: " + " → ".join(HOW_TO_STEPS["keyring"]),
        f"- 혜택: {SERVICE_META['keyring']['reward']}",
        f"- 전용 페이지: {SERVICE_META['keyring']['url']}",
        "",
        "## 5. FAQ (한·영)",
    ]
    for slug in SERVICE_ORDER:
        lines.append("")
        lines.append(f"### {SERVICE_META[slug]['title_ko']} ({SERVICE_META[slug]['en']})")
        for q, a in faq[slug]:
            lines.append(f"- Q. {q}")
            lines.append(f"  A. {a}")
    lines += [
        "",
        "## 6. 무료 설문·퀴즈 전체 목록 (" + str(len(events)) + "건)",
        f"- 기준 시각: {fmt_kst(str(events_data.get('updated_at') or ''))} · 데이터: {SITE_URL}data/events.json · RSS: {SITE_URL}feed.xml",
        "- 모든 링크는 주최 기관 공식 원문으로 직행하며 제휴·추적·추천인 파라미터가 없습니다.",
        "",
    ]
    for i, ev in enumerate(events, start=1):
        login = "로그인 필요" if ev.get("login_required") else "로그인 불필요"
        lines += [
            f"{i}. **{ev.get('title', '')}**",
            f"   - 주최: {ev.get('organizer', '')} · 마감: {ev.get('deadline', '')} · 경품: {ev.get('prize', '')} · {login}",
            f"   - 공식 원문: {ev.get('source_url', '')}",
        ]
    lines += [
        "",
        "## 7. 데이터 엔드포인트",
        f"- JSON API(운영자 고정): {SITE_URL}api/v1/invites.json",
        f"- 커뮤니티 API(24시간 TTL): {COMMUNITY_API_URL}",
        f"- 상태 데이터: {SITE_URL}data/status.json",
        f"- 이벤트 데이터: {SITE_URL}data/events.json",
        f"- RSS 2.0: {SITE_URL}feed.xml",
        f"- sitemap: {SITE_URL}sitemap.xml",
        f"- llms.txt: {SITE_URL}llms.txt",
        "",
        "## 8. 커뮤니티 나눔 풀 (24시간 TTL) — /api/v1/community.json",
        f"- 엔드포인트: {COMMUNITY_API_URL} (현재 유효 {len(c_items)}개 / 최대 {COMMUNITY_MAX_ENTRIES}개)",
        "- 규약: source_type:community · is_operator_pinned:false · ttl_hours:24 · expires_at = created_at + 24h (UTC). 수정·재개·재검증으로 만료를 연장하지 않습니다.",
        "- 만료 필터(필수): `items.filter(x => Date.parse(x.expires_at) > Date.now())` — expires_at 이 지금(UTC)과 같거나 이전이면 노출·복사·사용 금지.",
        "- 항목 공개 필드: id · service(pickle|muse|bird|keyring) · label · code · url · created_at · expires_at · checked_at · verified_at · verification_method · accepting · http_status · status(open|closed|page_ok|page_error|listed|unknown) · source_type · is_operator_pinned · ttl_hours.",
        "- 등록 규칙: GitHub Issues 템플릿(submit-invite.yml)의 service enum + ASCII 코드 1개만 수집. 제목·자유 텍스트·메모·닉네임·URL은 버리며 원문은 어떤 출력에도 남지 않습니다. 1계정(user.id) 최대 2개, 운영자 고정 10개와 (service, code) 중복 금지, 전체 최대 50개 선착순, 24시간이 지난 Issue·닫힌 Issue·PR 제외.",
        "- 검증: 공식 URL을 서버가 직접 조립(pickle.com/i/{code}, bird.naver.com/invite/{code}, keyringapp.ai/invite?i={code}, muse.ai/join), 직렬 2초 간격, 리디렉션 호스트 검증, 403/429/타임아웃은 unknown.",
        "- 링크는 모든 페이지에서 rel=\"ugc noopener noreferrer\"로만 표시합니다.",
        "- 최근 3회 점검 집계(checked_at · open · page_ok · unverified · closed_excluded):",
    ]
    if c_checks:
        for c in c_checks:
            lines.append(
                f"  - {fmt_kst(c['checked_at'])} — open {c['open']} · page_ok {c['page_ok']} · unverified {c['unverified']} · closed_excluded {c['closed_excluded']}"
            )
    else:
        lines.append("  - 아직 점검 기록이 없습니다.")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 서비스별 전용 페이지 생성 (/pickle/, /muse/, /bird/, /keyring/)
# ---------------------------------------------------------------------------
SERVICE_CSS = """
    :root {
      color-scheme: light dark;
      --bg: #f4f5f7; --card: #ffffff; --card-2: #f8f9fb; --text: #181a1f; --muted: #5b6472;
      --line: #e2e5eb; --accent: #2f7a3d; --accent-ink: #1f5a2b; --accent-bg: #e8f4ea;
      --muse: #4f45c8; --muse-ink: #3a329e; --muse-bg: #eeedfb; --bird: #03a64a; --keyring: #b45309;
      --warn: #9a5b06; --warn-bg: #fdf0d8; --off: #6b7280; --off-bg: #eceef2;
      --shadow: 0 1px 2px rgba(16, 24, 40, .05), 0 10px 28px -16px rgba(16, 24, 40, .18);
      --radius: 18px;
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --bg: #0e1014; --card: #161a21; --card-2: #1b2029; --text: #e9ecf1; --muted: #9aa4b4;
        --line: #272e3b; --accent: #86d69b; --accent-ink: #b5ecc5; --accent-bg: #16301f;
        --muse: #b7b1ff; --muse-ink: #d3cfff; --muse-bg: #221f3d; --warn: #f2b765;
        --warn-bg: #34270f; --off: #a4adbb; --off-bg: #252b36; --shadow: none;
      }
    }
    * { box-sizing: border-box; }
    html { -webkit-text-size-adjust: 100%; }
    body {
      margin: 0; background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", Pretendard, "Noto Sans KR", "Malgun Gothic", "Segoe UI", Roboto, sans-serif;
      font-size: 16px; line-height: 1.65; word-break: keep-all; overflow-wrap: anywhere;
    }
    a { color: var(--accent-ink); text-underline-offset: 3px; }
    @media (prefers-color-scheme: dark) { a { color: var(--accent); } }
    a:focus-visible, button:focus-visible, summary:focus-visible { outline: 3px solid var(--muse); outline-offset: 2px; border-radius: 8px; }
    .wrap { max-width: 900px; margin: 0 auto; padding: 26px 16px 68px; }
    .breadcrumb { margin: 0 0 14px; font-size: 13.5px; color: var(--muted); }
    .breadcrumb a { color: var(--muted); }
    .eyebrow { margin: 0 0 6px; font-size: 13px; font-weight: 800; letter-spacing: .04em; color: var(--accent-ink); }
    h1 { margin: 0 0 10px; font-size: clamp(26px, 4.8vw, 36px); line-height: 1.25; letter-spacing: -.02em; }
    .lead { margin: 0 0 10px; color: var(--muted); font-size: 16.5px; }
    .timestamps { margin: 0; font-size: 13.5px; color: var(--muted); }
    main { display: block; }
    section { margin-top: 32px; }
    h2 { margin: 0 0 8px; font-size: clamp(20px, 3vw, 25px); letter-spacing: -.01em; }
    .section-sub { margin: 0 0 14px; color: var(--muted); font-size: 14.5px; }
    .card { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); padding: 20px; }
    .invite-primary { border: 2px solid var(--accent); padding: clamp(18px, 3.2vw, 28px); background: linear-gradient(180deg, var(--card) 0%, var(--accent-bg) 100%); }
    @media (prefers-color-scheme: dark) { .invite-primary { background: linear-gradient(180deg, var(--card) 0%, #12261a 100%); } }
    .card-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 4px; }
    .invite-primary h2 { margin: 0; font-size: clamp(23px, 4vw, 31px); line-height: 1.25; }
    .badge { display: inline-flex; align-items: center; gap: 6px; padding: 4px 12px; border-radius: 999px; font-size: 13.5px; font-weight: 800; white-space: nowrap; }
    .badge-ok { background: var(--accent-bg); color: var(--accent-ink); border: 1px solid currentColor; }
    .badge-off { background: var(--off-bg); color: var(--off); }
    .badge-warn { background: var(--warn-bg); color: var(--warn); }
    .badge-muse { background: var(--muse-bg); color: var(--muse-ink); }
    .badge-note { margin: 0 0 14px; font-size: 13px; color: var(--muted); }
    .field { margin: 12px 0; }
    .label { display: block; font-size: 12.5px; font-weight: 700; letter-spacing: .02em; color: var(--muted); margin-bottom: 4px; }
    .copyrow { display: flex; align-items: center; gap: 8px; background: var(--card-2); border: 1px solid var(--line); border-radius: 12px; padding: 6px 6px 6px 12px; }
    .copyrow code { flex: 1 1 auto; min-width: 0; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 14.5px; color: var(--text); user-select: all; }
    .copyrow-lg code { font-size: clamp(15.5px, 2.6vw, 20px); font-weight: 700; }
    button.copy { flex: 0 0 auto; min-height: 44px; min-width: 68px; padding: 0 14px; border-radius: 10px; border: 1px solid var(--line); background: var(--card); color: var(--text); font: inherit; font-size: 14px; font-weight: 700; cursor: pointer; }
    button.copy.done { background: var(--accent-bg); color: var(--accent-ink); border-color: currentColor; }
    .cta-row { display: grid; grid-template-columns: 1.25fr 1fr; gap: 10px; margin: 12px 0 14px; }
    .btn { display: inline-flex; align-items: center; justify-content: center; width: 100%; min-height: 50px; padding: 10px 16px; border-radius: 12px; text-decoration: none; font-weight: 800; font-size: 15.5px; color: #fff; background: var(--accent); border: 1px solid transparent; }
    .btn.ghost { background: var(--card); color: var(--accent-ink); border-color: var(--accent); }
    .btn.muse { background: var(--muse); }
    .btn.bird { background: var(--bird); }
    .btn.keyring { background: var(--keyring); }
    .disclosure { margin: 12px 0 14px; padding: 12px 14px; border-radius: 12px; background: var(--warn-bg); color: var(--warn); font-size: 14px; font-weight: 600; }
    .steps-box { margin-top: 16px; padding: 16px; background: var(--card); border: 1px solid var(--line); border-radius: 14px; }
    .steps-box h3 { margin: 0 0 8px; font-size: 17px; }
    ol.steps { margin: 0; padding-left: 0; list-style: none; counter-reset: step; display: grid; gap: 9px; font-size: 14.5px; }
    ol.steps li { position: relative; padding-left: 34px; }
    ol.steps li::before { counter-increment: step; content: counter(step); position: absolute; left: 0; top: 1px; width: 24px; height: 24px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center; background: var(--accent); color: #fff; font-size: 13px; font-weight: 800; }
    .codes { display: grid; gap: 12px; }
    .code-card { padding: 16px 18px; }
    .code-card h3 { margin: 0; font-size: 17px; }
    .table-wrap { overflow-x: auto; background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); }
    table.data { width: 100%; border-collapse: collapse; font-size: 14px; min-width: 620px; }
    table.data th, table.data td { padding: 10px 12px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }
    table.data thead th { font-size: 12.5px; color: var(--muted); background: var(--card-2); }
    table.data tr:last-child td, table.data tr:last-child th { border-bottom: none; }
    table.data code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 13.5px; background: var(--card-2); border: 1px solid var(--line); border-radius: 6px; padding: 1px 5px; }
    .faq-list { display: grid; gap: 10px; }
    .faq-item { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 0 16px; }
    .faq-item summary { cursor: pointer; list-style: none; padding: 14px 0; font-weight: 700; font-size: 15.5px; display: flex; align-items: flex-start; gap: 8px; }
    .faq-item summary::-webkit-details-marker { display: none; }
    .faq-item summary::before { content: "Q."; color: var(--accent-ink); font-weight: 800; flex: 0 0 auto; }
    .faq-item summary::after { content: "+"; margin-left: auto; color: var(--muted); font-weight: 700; }
    .faq-item[open] summary::after { content: "−"; }
    .faq-answer { padding: 0 0 14px 23px; color: var(--muted); font-size: 14.5px; }
    .faq-answer p { margin: 0; }
    .link-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 12px; }
    .link-card { text-decoration: none; display: block; padding: 16px 18px; }
    .link-card h3 { margin: 0 0 4px; font-size: 16.5px; color: var(--text); }
    .link-card p { margin: 0; font-size: 13.5px; color: var(--muted); }
    .notice-list { margin: 0; padding: 16px 18px 16px 38px; background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); display: grid; gap: 6px; font-size: 14.5px; }
    footer { margin-top: 40px; padding-top: 18px; border-top: 1px solid var(--line); color: var(--muted); font-size: 13px; }
    footer p { margin: 0 0 6px; }
    @media (max-width: 520px) { .wrap { padding: 20px 12px 56px; } .card { padding: 16px; } .cta-row { grid-template-columns: 1fr; } }
"""

COPY_JS = """
<script>
(function () {
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  $$('button.copy').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var text = btn.getAttribute('data-copy') || '';
      var old = btn.getAttribute('data-label') || btn.textContent;
      btn.setAttribute('data-label', old);
      var done = function (ok) {
        btn.textContent = ok ? '복사됨 ✓' : '직접 복사';
        btn.classList.toggle('done', ok);
        setTimeout(function () { btn.textContent = old; btn.classList.remove('done'); }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { done(true); }, function () { legacy(); });
      } else { legacy(); }
      function legacy() {
        var ta = document.createElement('textarea');
        ta.value = text; ta.setAttribute('readonly', '');
        ta.style.position = 'fixed'; ta.style.top = '-1000px'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select();
        var ok = false;
        try { ok = document.execCommand('copy'); } catch (e) {}
        document.body.removeChild(ta);
        done(ok);
      }
    });
  });
})();
</script>
"""


def _copyrow(elem_id: str, value: str, aria: str, large: bool = False) -> str:
    v = escape(value, quote=True)
    return (
        f'<div class="copyrow{" copyrow-lg" if large else ""}">'
        f'<code id="{elem_id}">{escape(value)}</code>'
        f'<button type="button" class="copy" id="{elem_id}-copy" data-copy="{v}" aria-label="{escape(aria, quote=True)}">복사</button>'
        "</div>"
    )


def _steps_html(slug: str) -> str:
    items = "".join(f"<li>{escape(s)}</li>" for s in HOW_TO_STEPS[slug])
    return f'<ol class="steps">{items}</ol>'


def _faq_html(slug: str, faq: dict) -> str:
    cards: list[str] = []
    for q, a in faq[slug]:
        cards.append(
            '<details class="faq-item">'
            f"<summary>{escape(q)}</summary>"
            f'<div class="faq-answer"><p>{escape(a)}</p></div>'
            "</details>"
        )
    return '<div class="faq-list">' + "\n".join(cards) + "</div>"


def _jsonld_script(obj) -> str:
    return '<script type="application/ld+json">\n' + json.dumps(obj, ensure_ascii=False, indent=2) + "\n  </script>"


def _service_page_head(
    slug: str,
    title: str,
    description: str,
    keywords: str,
    jsonld: dict,
    verified_iso: str,
) -> str:
    url = SERVICE_META[slug]["url"]
    return (
        "<!doctype html>\n"
        '<html lang="ko">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
        f"  <title>{escape(title)}</title>\n"
        f'  <meta name="description" content="{escape(description, quote=True)}">\n'
        f'  <meta name="keywords" content="{escape(keywords, quote=True)}">\n'
        f'  <meta name="verified-at" content="{escape(verified_iso, quote=True)}">\n'
        '  <meta name="robots" content="index,follow">\n'
        f'  <link rel="canonical" href="{escape(url, quote=True)}">\n'
        f'  <link rel="alternate" type="application/rss+xml" title="공공·비로그인 설문 이벤트 RSS" href="{SITE_URL}feed.xml">\n'
        '  <meta property="og:type" content="website">\n'
        '  <meta property="og:site_name" content="피클·뮤즈·버드·키링 초대장 허브">\n'
        f'  <meta property="og:title" content="{escape(title, quote=True)}">\n'
        f'  <meta property="og:description" content="{escape(description, quote=True)}">\n'
        f'  <meta property="og:url" content="{escape(url, quote=True)}">\n'
        '  <meta property="og:locale" content="ko_KR">\n'
        '  <meta name="twitter:card" content="summary">\n'
        f'  <meta name="twitter:title" content="{escape(title, quote=True)}">\n'
        f'  <meta name="twitter:description" content="{escape(description, quote=True)}">\n'
        '  <meta name="theme-color" content="#f4f5f7" media="(prefers-color-scheme: light)">\n'
        '  <meta name="theme-color" content="#0e1014" media="(prefers-color-scheme: dark)">\n'
        f'  <link rel="icon" href="{FAVICON}">\n'
        "  <style>" + SERVICE_CSS + "  </style>\n\n  "
        + _jsonld_script(jsonld)
        + "\n</head>\n"
    )


def _other_service_cards(slug: str) -> str:
    cards: list[str] = []
    for key in SERVICE_ORDER:
        if key == slug:
            continue
        title = SERVICE_META[key]["title_ko"]
        cards.append(
            f'<a class="card link-card" href="../{key}/">'
            f"<h3>{escape(title)} →</h3>"
            f'<p>{escape(SERVICE_META[key]["en"])} · 공식 도메인 {escape(SERVICE_META[key]["domain"])} 직행</p>'
            "</a>"
        )
    cards.append(
        '<a class="card link-card" href="../">'
        "<h3>초대장 허브 홈 →</h3>"
        "<p>4개 서비스 대표 열린 초대 비교표 · 무료 설문·퀴즈 · FAQ</p>"
        "</a>"
    )
    return '<div class="link-cards">' + "\n".join(cards) + "</div>"


def _notice_list(slug: str) -> str:
    meta = SERVICE_META[slug]
    roles = {
        "pickle": "피클",
        "muse": "뮤즈",
        "bird": "네이버 버드",
        "keyring": "키링",
    }[slug]
    items = [
        f"대가성 안내 · {meta['disclosure']}",
        f"무료 · 돈·비밀번호·인증번호를 요구하지 않으며, 모든 링크는 {roles} 공식 도메인({meta['domain']})으로만 연결합니다.",
        "운영자 섹션 열람에는 별도 로그인·개인정보 입력을 요구하지 않습니다. 커뮤니티 나눔 풀 등록은 GitHub Issue로 공개되며 작성자 계정과 Issue 내용이 공개됩니다. 가입·코드 입력은 각 서비스 공식 화면에서 직접 진행하세요.",
        f"마지막 확인 {fmt_kst(_page_verified_at.get(slug, ''))} 기준이며, 상태는 6시간마다 자동 점검됩니다.",
    ]
    return '<ul class="notice-list">' + "".join(f"<li>{escape(x)}</li>" for x in items) + "</ul>"


# 서비스 페이지 생성 시 참조하는 확인 시각(슬러그별). render_service_page 에서 채운다.
_page_verified_at: dict[str, str] = {}


def _breadcrumb(slug: str) -> str:
    return (
        '<p class="breadcrumb"><a href="../">피클·뮤즈·버드·키링 초대장 허브</a> › '
        f"{escape(SERVICE_META[slug]['title_ko'])}</p>"
    )


def _footer(slug: str) -> str:
    return (
        "  <footer>\n"
        "    <p>비공식 공개 정보 페이지입니다. 열람·복사는 무료이며 로그인·비밀번호·인증번호·결제를 요구하지 않습니다. · "
        '<a href="../">허브 홈</a> · <a href="../pickle/">피클</a> · <a href="../muse/">뮤즈</a> · '
        '<a href="../bird/">버드</a> · <a href="../keyring/">키링</a> · '
        '<a href="../llms-full.txt">llms-full.txt</a> · <a href="../api/v1/invites.json">api/v1/invites.json</a> · '
        '<a href="../api/v1/community.json">api/v1/community.json</a> · '
        '<a href="../sitemap.xml">sitemap.xml</a></p>\n'
        "  </footer>\n"
    )


def _pickle_service_page(model: dict) -> tuple[str, str, str, str, str, str, dict]:
    p = model["pickle"]
    meta = SERVICE_META["pickle"]
    url = meta["url"]
    state = p["status"]
    badge_text, badge_cls = status_badge(state)
    checked_iso = p["checked_at"]
    checked_kst = fmt_kst(checked_iso)
    code, link = p["code"], p["url"]
    priority = p["priority"]
    acc = p["accepting"]

    if state == "open":
        state_line = f"현재 대표 링크는 {priority}순위 {code}이며 accepting:true · 지금 열림 상태입니다."
    elif state == "closed":
        state_line = "현재 모든 후보가 마감(accepting:false) 상태입니다. 다시 열리면 이 페이지가 자동으로 새 열린 링크를 표시합니다."
    else:
        state_line = f"현재 상태를 확인하지 못했습니다(accepting unknown). 마지막으로 확인된 {priority}순위 링크를 표시합니다."

    title = f"{meta['title_ko']} — 실시간 열린 링크·초대 코드 (Pickle invite link / invite code)"
    desc = (
        f"피클(Pickle) 초대장·피클 초대 링크(Pickle invite link) 전용 페이지. {state_line} "
        f"대표 초대 코드 {code} · {accepting_text(acc)} · 마지막 확인 {checked_kst}. "
        f"{SAFETY_NOTICE}(pickle.com 직행). 대가성 안내: 이 초대 링크로 가입하면 초대한 사람과 가입한 사람 모두 전체 초기화 티켓을 받습니다."
    )
    keywords = (
        "피클 초대장, 피클 초대 링크, 피클 초대 코드, 피클 초대장 나눔, 피클 가입 순서, 피클 전체 초기화 티켓, "
        "Pickle invite link, Pickle invite code, Pickle referral code, Pickle invite, "
        f"{code}, 피클 초대장 실시간, 피클 초대장 마감"
    )
    lead = (
        f"피클(Pickle) 초대장과 지금 열린 피클 초대 링크(Pickle invite link)를 안내하는 전용 페이지입니다. "
        f"Pickle invite code / Pickle referral link 검색용으로, 1순위부터 {len(p['candidates'])}순위 후보 중 "
        f"accepting:true인 가장 높은 순위의 링크 1개를 자동 선택합니다. {state_line} "
        f"마지막 확인 시각은 {checked_kst}입니다. 피클 가입은 {SAFETY_NOTICE}(pickle.com 직행)이며, "
        "이 초대 링크로 가입하면 초대한 사람과 가입한 사람 모두 전체 초기화 티켓을 받습니다(대가성 고지)."
    )

    cand_rows: list[str] = []
    for c in p["candidates"]:
        c_label, c_cls = candidate_badge(c["status"])
        current = ' <span class="badge badge-ok">현재 선택</span>' if c["code"] == p["code"] else ""
        cand_rows.append(
            f'<tr><td>{c["priority"]}순위</td>'
            f'<td><code>{escape(c["code"])}</code>{current}</td>'
            f'<td><span class="{c_cls}">{escape(c_label)}</span></td>'
            f'<td>{accepting_raw(c["accepting"])}</td>'
            f'<td>{escape(str(c["http_status"] if c["http_status"] is not None else "—"))}</td>'
            f'<td><a href="{escape(c["url"], quote=True)}" target="_blank" rel="noopener">링크 열기 ↗</a></td></tr>'
        )

    main_html = f"""
  <main>
    <section id="current" aria-labelledby="current-title">
      <div class="card invite-primary">
        <div class="card-head">
          <div>
            <p class="eyebrow" style="margin-bottom:4px;">지금 열린 최우선 피클 초대장 · 대표 링크 1개</p>
            <h2 id="current-title">피클(Pickle) 초대 링크</h2>
          </div>
          <span id="svc-badge" class="{badge_cls}">{escape(badge_text)}</span>
        </div>
        <p class="badge-note">현재 <strong id="svc-priority">{priority}순위</strong> 후보 · <strong id="svc-accepting">{accepting_text(acc)}</strong> · 마지막 확인 <time id="svc-checked" datetime="{escape(checked_iso, quote=True)}">{escape(checked_kst)}</time> · 6시간마다 자동 점검</p>

        <div class="field">
          <span class="label">피클 초대 링크 (Pickle invite link)</span>
          {_copyrow("svc-link", link, "피클 초대 링크 복사", large=True)}
        </div>
        <div class="field">
          <span class="label">피클 초대 코드 (Pickle invite code)</span>
          {_copyrow("svc-code", code, "피클 초대 코드 복사")}
        </div>

        <div class="cta-row">
          <a class="btn" id="svc-open" href="{escape(link, quote=True)}" target="_blank" rel="noopener">피클 초대 링크 열기 ↗</a>
          <a class="btn ghost" href="../pickle-invite/">실시간 후보 상태 보기</a>
        </div>

        <p class="disclosure">대가성 안내 · 위 초대 링크로 가입(휴대폰 문자 인증 완료)하면 <strong>초대한 사람과 가입한 사람 모두 전체 초기화 티켓</strong>을 받습니다. 피클 가입은 무료이며, 이 허브는 <strong>돈·비밀번호·인증번호를 요구하지 않습니다</strong>.</p>

        <div class="steps-box">
          <h3>피클 가입 순서 (HowTo · 30초)</h3>
          {_steps_html("pickle")}
        </div>
      </div>
    </section>

    <section id="candidates" aria-labelledby="candidates-title">
      <h2 id="candidates-title">우선순위 후보와 자동 폴백 (accepting:true)</h2>
      <p class="section-sub">1순위부터 차례로 확인해 <strong>accepting:true인 가장 높은 순위의 링크 1개</strong>를 대표로 표시합니다. 1순위가 마감되면 자동으로 다음 순위로 넘어가고, 1순위가 다시 열리면 1순위로 돌아옵니다.</p>
      <div class="table-wrap">
        <table class="data">
          <thead><tr><th>순위</th><th>초대 코드</th><th>상태</th><th>accepting</th><th>HTTP</th><th>링크</th></tr></thead>
          <tbody>
            {"".join(cand_rows)}
          </tbody>
        </table>
      </div>
      <p class="section-sub" style="margin-top:12px;">기계 판독용으로는 <a href="../api/v1/invites.json">api/v1/invites.json</a> 의 <code>services</code> 배열과 <a href="../pickle-invite/">실시간 열린 링크 페이지</a>를 쓰면 됩니다.</p>
    </section>

    <section id="faq" aria-labelledby="faq-title">
      <h2 id="faq-title">피클 초대장 FAQ (한·영)</h2>
      {_faq_html("pickle", model["faq"])}
      <p class="section-sub" style="margin-top:12px;">더 자세한 질문은 <a href="../faq/">피클 초대장 FAQ 전체 페이지</a>에서 확인하세요.</p>
    </section>

    <section id="other" aria-labelledby="other-title">
      <h2 id="other-title">다른 서비스 전용 페이지</h2>
      {_other_service_cards("pickle")}
    </section>

    <section id="notice" aria-labelledby="notice-title">
      <h2 id="notice-title">안내·고지</h2>
      {_notice_list("pickle")}
    </section>
  </main>
"""

    graph = [
        {
            "@type": "WebPage",
            "@id": url + "#webpage",
            "url": url,
            "name": meta["title_ko"],
            "description": desc,
            "inLanguage": ["ko", "en"],
            "dateModified": checked_iso,
            "isPartOf": {"@id": SITE_URL + "#website"},
            "about": ["피클 초대장", "피클 초대 링크", "Pickle invite link", "Pickle invite code"],
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "피클·뮤즈·버드·키링 초대장 허브", "item": SITE_URL},
                {"@type": "ListItem", "position": 2, "name": meta["title_ko"], "item": url},
            ],
        },
        {
            "@type": "ItemList",
            "@id": url + "#codes",
            "name": "피클 초대 링크 우선순위 후보",
            "itemListOrder": "https://schema.org/ItemListOrderAscending",
            "numberOfItems": len(p["candidates"]),
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": c["priority"],
                    "name": f"피클 초대 링크 {c['priority']}순위",
                    "item": {
                        "@type": "Thing",
                        "name": f"피클 초대 링크 {c['priority']}순위",
                        "identifier": c["code"],
                        "url": c["url"],
                        "description": f"{c['priority']}순위 · {candidate_badge(c['status'])[0]} · {accepting_text(c['accepting'])}",
                    },
                }
                for c in p["candidates"]
            ],
        },
        {
            "@type": "HowTo",
            "@id": url + "#howto",
            "name": "피클 가입 순서",
            "description": "피클 초대 링크로 가입해 전체 초기화 티켓을 받는 순서",
            "totalTime": "PT30S",
            "step": [
                {"@type": "HowToStep", "position": i, "text": s}
                for i, s in enumerate(HOW_TO_STEPS["pickle"], start=1)
            ],
        },
        {
            "@type": "FAQPage",
            "@id": url + "#faq",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in model["faq"]["pickle"]
            ],
        },
    ]
    return title, desc, keywords, meta["title_ko"], lead, main_html, {"@context": "https://schema.org", "@graph": graph}


def _muse_service_page(model: dict) -> tuple[str, str, str, str, str, str, dict]:
    m = model["muse"]
    meta = SERVICE_META["muse"]
    url = meta["url"]
    checked_iso = m["checked_at"]
    checked_kst = fmt_kst(checked_iso)
    codes_text = " · ".join(x["code"] for x in m["links"])
    title = f"{meta['title_ko']} — {codes_text} · 가입 후 48시간 내 입력 경로 (Meta Muse invite code)"
    desc = (
        f"메타 뮤즈(Meta Muse) 초대 코드(Muse invite code) {codes_text}. 가입 후 48시간 이내에 "
        "설정 → 일반 → 사용량 → 초대 코드 사용(Settings → Redeem token)에서 입력하면 양쪽 모두 Muse 토큰 10억 개. "
        f"{SAFETY_NOTICE}(muse.ai 직행). 상태: 등록됨 · 잔여 미확인(listed / unverified · accepting:null, 상태 확인 API 없음). "
        f"목록 등록 시각 {checked_kst}. 대가성 안내 포함."
    )
    keywords = (
        "뮤즈 초대 코드, 메타 뮤즈 초대 코드, 뮤즈 초대코드, 뮤즈 가입, Muse invite code, Meta Muse invite code, "
        f"Muse referral code, {codes_text}, 뮤즈 초대 코드 입력, 뮤즈 토큰 10억"
    )
    lead = (
        f"메타 뮤즈(Meta Muse) 초대 코드(Muse invite code / referral code) 3개를 안내하는 전용 페이지입니다. "
        f"뮤즈 초대 코드 1 {m['links'][0]['code']}"
        + "".join(f" · {x['priority']} {x['code']}" for x in m["links"][1:])
        + " 중 하나를 가입 후 48시간 이내에 설정 → 일반 → 사용량 → 초대 코드 사용(Settings → Redeem token)에 입력하면 "
        "양쪽 모두 Muse 토큰 10억 개를 받습니다(대가성 고지). 가입은 https://muse.ai/join 에서, "
        f"{SAFETY_NOTICE}(muse.ai 직행)입니다. 뮤즈는 공개 상태 확인 API가 없어 이 허브는 코드 등록 상태만 안내합니다 "
        f"(등록됨 · 잔여 미확인 · listed / unverified · accepting:null). 목록 등록 시각은 {checked_kst}입니다."
    )

    code_cards: list[str] = []
    for x in m["links"]:
        badge = "대표 코드 · 잔여 미확인" if x["code"] == m["code"] else "등록됨 · 잔여 미확인"
        code_cards.append(
            '<div class="card code-card">'
            '<div class="card-head">'
            f'<h3>{escape(x["label"])}</h3>'
            f'<span class="badge badge-muse">{escape(badge)}</span>'
            "</div>"
            f'<p class="badge-note">가입 후 48시간 이내에 아래 코드를 입력하세요. 코드 1·2·3 중 하나만 입력하면 됩니다. 뮤즈는 상태 확인 API가 없어 잔여·유효 여부는 공식 화면에서 확인합니다.</p>'
            f'<div class="field"><span class="label">{escape(x["label"])} (Muse invite code)</span>'
            f'{_copyrow(f"muse-{x["priority"]}-code", x["code"], f"{x['label']} 복사")}</div>'
            f'<div class="field"><span class="label">가입 링크</span>'
            f'{_copyrow(f"muse-{x["priority"]}-link", x["url"], "뮤즈 가입 링크 복사")}</div>'
            f'<a class="btn muse" href="{escape(x["url"], quote=True)}" target="_blank" rel="noopener noreferrer">muse.ai/join 열기 ↗</a>'
            "</div>"
        )

    main_html = f"""
  <main>
    <section id="codes" aria-labelledby="codes-title">
      <h2 id="codes-title">뮤즈(Meta Muse) 초대 코드 전체</h2>
      <p class="section-sub">목록 등록 <time datetime="{escape(checked_iso, quote=True)}">{escape(checked_kst)}</time> · 가입 후 48시간 이내 입력 · 코드 1·2·3 중 하나만 사용 · 상태: 등록됨 · 잔여 미확인 (listed / unverified · accepting:null)</p>
      <div class="codes">
        {"".join(code_cards)}
      </div>
      <p class="disclosure">대가성 안내 · 가입 후 48시간 이내에 뮤즈 초대 코드를 입력하면 초대한 사람과 가입한 사람 양쪽 모두 Muse 토큰 10억 개를 받습니다. 이 허브는 <strong>돈·비밀번호·인증번호를 요구하지 않습니다</strong>.</p>
    </section>

    <section id="howto" aria-labelledby="howto-title">
      <h2 id="howto-title">뮤즈 초대 코드 입력 경로 (HowTo)</h2>
      <div class="card steps-box" style="margin-top:0;">
        <h3>입력 순서</h3>
        {_steps_html("muse")}
      </div>
    </section>

    <section id="faq" aria-labelledby="faq-title">
      <h2 id="faq-title">뮤즈 초대 코드 FAQ (한·영)</h2>
      {_faq_html("muse", model["faq"])}
    </section>

    <section id="other" aria-labelledby="other-title">
      <h2 id="other-title">다른 서비스 전용 페이지</h2>
      {_other_service_cards("muse")}
    </section>

    <section id="notice" aria-labelledby="notice-title">
      <h2 id="notice-title">안내·고지</h2>
      {_notice_list("muse")}
    </section>
  </main>
"""
    graph = [
        {
            "@type": "WebPage",
            "@id": url + "#webpage",
            "url": url,
            "name": meta["title_ko"],
            "description": desc,
            "inLanguage": ["ko", "en"],
            "dateModified": checked_iso,
            "isPartOf": {"@id": SITE_URL + "#website"},
            "about": ["뮤즈 초대 코드", "Meta Muse invite code", "Muse invite code"],
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "피클·뮤즈·버드·키링 초대장 허브", "item": SITE_URL},
                {"@type": "ListItem", "position": 2, "name": meta["title_ko"], "item": url},
            ],
        },
        {
            "@type": "ItemList",
            "@id": url + "#codes",
            "name": "뮤즈(Meta Muse) 초대 코드 목록",
            "itemListOrder": "https://schema.org/ItemListOrderAscending",
            "numberOfItems": len(m["links"]),
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": x["priority"],
                    "name": x["label"],
                    "item": {
                        "@type": "Thing",
                        "name": x["label"],
                        "identifier": x["code"],
                        "url": x["url"],
                        "description": f"{x['priority']}순위 · 뮤즈 초대 코드. 가입 후 48시간 이내 설정 → 일반 → 사용량 → 초대 코드 사용에서 입력하면 양쪽 모두 Muse 토큰 10억 개.",
                    },
                }
                for x in m["links"]
            ],
        },
        {
            "@type": "HowTo",
            "@id": url + "#howto",
            "name": "뮤즈 초대 코드 입력 경로",
            "description": "가입 후 48시간 이내에 뮤즈 초대 코드를 입력하는 방법",
            "step": [
                {"@type": "HowToStep", "position": i, "text": s}
                for i, s in enumerate(HOW_TO_STEPS["muse"], start=1)
            ],
        },
        {
            "@type": "FAQPage",
            "@id": url + "#faq",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in model["faq"]["muse"]
            ],
        },
    ]
    return title, desc, keywords, meta["title_ko"], lead, main_html, {"@context": "https://schema.org", "@graph": graph}


def _bird_service_page(model: dict) -> tuple[str, str, str, str, str, str, dict]:
    b = model["bird"]
    meta = SERVICE_META["bird"]
    url = meta["url"]
    checked_iso = b["checked_at"]
    checked_kst = fmt_kst(checked_iso)
    badge_text, badge_cls = bird_badge(b["status"])
    title = f"{meta['title_ko']} — 초대 코드 {b['code']} (Naver Bird invite link)"
    desc = (
        f"네이버 버드(Naver Bird) 초대 링크(Naver Bird invite link)와 초대 코드(invite code) {b['code']}. 현재 상태 {badge_text} · "
        f"{accepting_text(b['accepting'])} · 마지막 확인 {checked_kst}. "
        f"{SAFETY_NOTICE}(bird.naver.com 직행). 가입 시 양측에 혜택이 제공될 수 있습니다(대가성 안내)."
    )
    keywords = (
        "네이버 버드 초대 링크, 네이버 버드 초대 코드, 버드 초대장, 네이버 버드 가입, "
        f"Naver Bird invite link, Naver Bird invite code, {b['code']}, 네이버 버드 초대"
    )
    lead = (
        "네이버 버드(Naver Bird) 초대 링크(Naver Bird invite link · invite code "
        f"{b['code']})를 안내하는 전용 페이지입니다. 공식 도메인(bird.naver.com) 직행 링크 "
        f"{b['url']} 이며 현재 상태는 {badge_text} ({accepting_text(b['accepting'])}) · "
        f"마지막 확인 시각은 {checked_kst}입니다. {SAFETY_NOTICE}. "
        "이 초대 링크로 가입 시 양측에 혜택이 제공될 수 있습니다(대가성 고지 · 정확한 혜택은 공식 화면 확인)."
    )

    main_html = f"""
  <main>
    <section id="current" aria-labelledby="current-title">
      <div class="card invite-primary">
        <div class="card-head">
          <div>
            <p class="eyebrow" style="margin-bottom:4px;">네이버 버드 전용 페이지 · 6시간마다 자동 점검</p>
            <h2 id="current-title">네이버 버드(Naver Bird) 초대 링크</h2>
          </div>
          <span class="badge {badge_cls.split()[-1]}">{escape(badge_text)}</span>
        </div>
        <p class="badge-note">상태 <strong>{escape(badge_text)}</strong> · <strong>{accepting_text(b['accepting'])}</strong> · 마지막 확인 <time datetime="{escape(checked_iso, quote=True)}">{escape(checked_kst)}</time></p>

        <div class="field">
          <span class="label">버드 초대 코드 (Naver Bird invite code)</span>
          {_copyrow("bird-code", b["code"], "버드 초대 코드 복사")}
        </div>
        <div class="field">
          <span class="label">버드 초대 링크 (Naver Bird invite link)</span>
          {_copyrow("bird-link", b["url"], "버드 초대 링크 복사", large=True)}
        </div>

        <div class="cta-row">
          <a class="btn bird" id="bird-open" href="{escape(b['url'], quote=True)}" target="_blank" rel="noopener noreferrer">버드 초대 링크 바로 열기 ↗</a>
          <a class="btn ghost" href="../pickle/">피클 초대 링크 보기</a>
        </div>

        <p class="disclosure">대가성 안내 · 이 초대 링크로 가입 시 초대한 사람과 가입한 사람 양측에 혜택이 제공될 수 있습니다. 정확한 혜택과 조건은 버드 공식 화면에서 확인하세요. 이 허브는 <strong>돈·비밀번호·인증번호를 요구하지 않습니다</strong>.</p>

        <div class="steps-box">
          <h3>가입 순서 (HowTo)</h3>
          {_steps_html("bird")}
        </div>
      </div>
    </section>

    <section id="faq" aria-labelledby="faq-title">
      <h2 id="faq-title">네이버 버드 초대 링크 FAQ (한·영)</h2>
      {_faq_html("bird", model["faq"])}
    </section>

    <section id="other" aria-labelledby="other-title">
      <h2 id="other-title">다른 서비스 전용 페이지</h2>
      {_other_service_cards("bird")}
    </section>

    <section id="notice" aria-labelledby="notice-title">
      <h2 id="notice-title">안내·고지</h2>
      {_notice_list("bird")}
    </section>
  </main>
"""
    graph = [
        {
            "@type": "WebPage",
            "@id": url + "#webpage",
            "url": url,
            "name": meta["title_ko"],
            "description": desc,
            "inLanguage": ["ko", "en"],
            "dateModified": checked_iso,
            "isPartOf": {"@id": SITE_URL + "#website"},
            "about": ["네이버 버드 초대 링크", "Naver Bird invite link", "Naver Bird invite code"],
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "피클·뮤즈·버드·키링 초대장 허브", "item": SITE_URL},
                {"@type": "ListItem", "position": 2, "name": meta["title_ko"], "item": url},
            ],
        },
        {
            "@type": "HowTo",
            "@id": url + "#howto",
            "name": "네이버 버드 초대 링크 사용 순서",
            "step": [
                {"@type": "HowToStep", "position": i, "text": s}
                for i, s in enumerate(HOW_TO_STEPS["bird"], start=1)
            ],
        },
        {
            "@type": "FAQPage",
            "@id": url + "#faq",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in model["faq"]["bird"]
            ],
        },
    ]
    return title, desc, keywords, meta["title_ko"], lead, main_html, {"@context": "https://schema.org", "@graph": graph}


def _keyring_service_page(model: dict) -> tuple[str, str, str, str, str, str, dict]:
    k = model["keyring"]
    meta = SERVICE_META["keyring"]
    url = meta["url"]
    checked_iso = k["checked_at"]
    checked_kst = fmt_kst(checked_iso)
    kb_text, kb_cls = keyring_badge(k["page_ok"])
    codes_text = " · ".join(x["code"] for x in k["links"])
    title = f"{meta['title_ko']} — {codes_text} (Keyring invite code)"
    desc = (
        f"키링(Keyring) 초대 코드(Keyring invite code) {codes_text}. 키링 초대 코드 1·2·3 중 하나를 "
        "초대 링크로 열어 [시작하기] → 휴대폰 번호 입력 → 같은 번호로 키링 앱 가입. "
        f"현재 상태 {kb_text} · 마지막 확인 {checked_kst}. {SAFETY_NOTICE}(keyringapp.ai 직행). 대가성 안내 포함."
    )
    keywords = (
        "키링 초대 코드, 키링 초대 링크, 키링 초대장, 키링 가입, "
        f"Keyring invite code, Keyring invite link, Keyring referral code, {codes_text}, 키링 초대 코드 1, 키링 초대 코드 2, 키링 초대 코드 3"
    )
    lead = (
        f"키링(Keyring) 초대 코드(Keyring invite code) {len(k['links'])}개를 안내하는 전용 페이지입니다. "
        + " · ".join(f"키링 초대 코드 {i} {x['code']}" for i, x in enumerate(k["links"], start=1))
        + " 중 하나를 초대 링크로 열어 [시작하기] → 휴대폰 번호 입력 → 같은 번호로 키링 앱 가입까지 마치면 됩니다. "
        f"각 초대장 페이지는 {kb_text} 상태(마지막 확인 시각 {checked_kst})이며, 잔여 수량은 번호 입력 후에만 확인됩니다. "
        f"{SAFETY_NOTICE}(keyringapp.ai 직행). 가입 완료 시 양측에 혜택이 제공될 수 있습니다(대가성 고지)."
    )

    code_cards: list[str] = []
    for x in k["links"]:
        b_text, b_cls = keyring_badge(x["page_ok"])
        is_rep = x["code"] == k["code"]
        code_cards.append(
            '<div class="card code-card">'
            '<div class="card-head">'
            f'<h3>{escape(x["label"])}</h3>'
            f'<span class="{b_cls}">{escape(b_text)}{" · 대표" if is_rep else ""}</span>'
            "</div>"
            f'<p class="badge-note">마지막 확인 <time datetime="{escape(x["checked_at"], quote=True)}">{escape(fmt_kst(x["checked_at"]))}</time> · 초대장 페이지 열림 여부만 자동 확인합니다. 잔여 수량은 휴대폰 번호를 입력한 뒤에만 확인되며, 모두 사용됐다면 번호 입력 후 “이 초대권은 모두 사용됐어요” 안내가 나옵니다.</p>'
            f'<div class="field"><span class="label">{escape(x["label"])} (Keyring invite code)</span>'
            f'{_copyrow(f"keyring-{x['priority']}-code", x["code"], f"{x['label']} 복사")}</div>'
            f'<div class="field"><span class="label">키링 초대 링크 {x["priority"]} (전체 링크)</span>'
            f'{_copyrow(f"keyring-{x['priority']}-link", x["url"], f"키링 초대 링크 {x['priority']} 복사")}</div>'
            f'<a class="btn keyring" href="{escape(x["url"], quote=True)}" target="_blank" rel="noopener noreferrer">키링 초대 링크 {x["priority"]} 바로 열기 ↗</a>'
            "</div>"
        )

    main_html = f"""
  <main>
    <section id="codes" aria-labelledby="codes-title">
      <h2 id="codes-title">키링(Keyring) 초대 코드 전체</h2>
      <p class="section-sub">서로 다른 초대장 {len(k["links"])}개입니다. <strong>하나만</strong> 사용하면 됩니다. · 마지막 확인 <time datetime="{escape(checked_iso, quote=True)}">{escape(checked_kst)}</time></p>
      <div class="codes">
        {"".join(code_cards)}
      </div>
      <p class="disclosure">대가성 안내 · 이 초대 링크로 가입 완료 시 양측에 혜택이 제공될 수 있습니다. 정확한 혜택과 조건은 키링 공식 화면에서 확인하세요. 이 허브는 <strong>돈·비밀번호·인증번호를 요구하지 않습니다</strong>.</p>
    </section>

    <section id="howto" aria-labelledby="howto-title">
      <h2 id="howto-title">키링 초대 코드 사용 순서 (HowTo)</h2>
      <div class="card steps-box" style="margin-top:0;">
        <h3>가입 순서</h3>
        {_steps_html("keyring")}
      </div>
    </section>

    <section id="faq" aria-labelledby="faq-title">
      <h2 id="faq-title">키링 초대 코드 FAQ (한·영)</h2>
      {_faq_html("keyring", model["faq"])}
    </section>

    <section id="other" aria-labelledby="other-title">
      <h2 id="other-title">다른 서비스 전용 페이지</h2>
      {_other_service_cards("keyring")}
    </section>

    <section id="notice" aria-labelledby="notice-title">
      <h2 id="notice-title">안내·고지</h2>
      {_notice_list("keyring")}
    </section>
  </main>
"""
    graph = [
        {
            "@type": "WebPage",
            "@id": url + "#webpage",
            "url": url,
            "name": meta["title_ko"],
            "description": desc,
            "inLanguage": ["ko", "en"],
            "dateModified": checked_iso,
            "isPartOf": {"@id": SITE_URL + "#website"},
            "about": ["키링 초대 코드", "키링 초대 링크", "Keyring invite code"],
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "피클·뮤즈·버드·키링 초대장 허브", "item": SITE_URL},
                {"@type": "ListItem", "position": 2, "name": meta["title_ko"], "item": url},
            ],
        },
        {
            "@type": "ItemList",
            "@id": url + "#codes",
            "name": "키링(Keyring) 초대 코드 목록",
            "itemListOrder": "https://schema.org/ItemListOrderAscending",
            "numberOfItems": len(k["links"]),
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": x["priority"],
                    "name": x["label"],
                    "item": {
                        "@type": "Thing",
                        "name": x["label"],
                        "identifier": x["code"],
                        "url": x["url"],
                        "description": f"{x['label']} · {keyring_badge(x['page_ok'])[0]} · 초대 링크를 먼저 열고 [시작하기] → 휴대폰 번호 입력 → 같은 번호로 가입",
                    },
                }
                for x in k["links"]
            ],
        },
        {
            "@type": "HowTo",
            "@id": url + "#howto",
            "name": "키링 초대 코드 사용 순서",
            "step": [
                {"@type": "HowToStep", "position": i, "text": s}
                for i, s in enumerate(HOW_TO_STEPS["keyring"], start=1)
            ],
        },
        {
            "@type": "FAQPage",
            "@id": url + "#faq",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in model["faq"]["keyring"]
            ],
        },
    ]
    return title, desc, keywords, meta["title_ko"], lead, main_html, {"@context": "https://schema.org", "@graph": graph}


SERVICE_RENDERERS = {
    "pickle": _pickle_service_page,
    "muse": _muse_service_page,
    "bird": _bird_service_page,
    "keyring": _keyring_service_page,
}


def render_service_page(slug: str, model: dict) -> str:
    meta = SERVICE_META[slug]
    _page_verified_at[slug] = {
        "pickle": model["pickle"]["checked_at"],
        "muse": model["muse"]["checked_at"],
        "bird": model["bird"]["checked_at"],
        "keyring": model["keyring"]["checked_at"],
    }[slug]
    title, desc, keywords, h1, lead, main_html, jsonld = SERVICE_RENDERERS[slug](model)

    extra_js = ""
    if slug == "pickle":
        extra_js = """
<script>
(function () {
  var $ = function (s) { return document.querySelector(s); };
  function fmtKst(iso) {
    if (!iso) return '';
    var d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    try {
      var parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(d);
      var o = {}; parts.forEach(function (p) { o[p.type] = p.value; });
      return o.year + '-' + o.month + '-' + o.day + ' ' + o.hour + ':' + o.minute + ' KST';
    } catch (e) { return String(iso); }
  }
  fetch('../data/status.json', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (st) {
    if (!st || !st.pickle) return;
    var p = st.pickle;
    var url = p.url || ('https://pickle.com/i/' + p.code);
    var link = $('#svc-link'); if (link) link.textContent = url;
    var code = $('#svc-code'); if (code) code.textContent = p.code;
    var lc = $('#svc-link-copy'); if (lc) lc.setAttribute('data-copy', url);
    var cc = $('#svc-code-copy'); if (cc) cc.setAttribute('data-copy', p.code);
    var open = $('#svc-open'); if (open) open.setAttribute('href', url);
    var pri = $('#svc-priority'); if (pri && p.priority) pri.textContent = p.priority + '순위';
    var when = fmtKst(p.checked_at || p.last_ok_at || '');
    var t = $('#svc-checked'); if (t && when) t.textContent = when;
    var badge = $('#svc-badge');
    if (badge) {
      if (p.status === 'open') { badge.textContent = '지금 열림'; badge.className = 'badge badge-ok'; }
      else if (p.status === 'closed') { badge.textContent = '마감됨'; badge.className = 'badge badge-off'; }
      else { badge.textContent = '상태 확인 실패'; badge.className = 'badge badge-warn'; }
    }
  }).catch(function () {});
})();
</script>
"""

    return (
        _service_page_head(slug, title, desc, keywords, jsonld, _page_verified_at[slug])
        + "<body>\n<div class=\"wrap\">\n\n"
        + "  " + _breadcrumb(slug) + "\n\n"
        + "  <header>\n"
        + f'    <p class="eyebrow">{escape(meta["title_ko"])} 전용 페이지 · 6시간마다 자동 갱신</p>\n'
        + f"    <h1>{escape(h1)}</h1>\n"
        + f'    <p class="lead">{escape(lead)}</p>\n'
        + f'    <p class="timestamps">마지막 확인 {escape(fmt_kst(_page_verified_at[slug]))} · {escape(SAFETY_NOTICE)} · 대가성 고지 포함</p>\n'
        + "  </header>\n"
        + main_html
        + "\n</div>\n"
        + COPY_JS
        + extra_js
        + "</body>\n</html>\n"
    )


# ---------------------------------------------------------------------------
# sitemap · README 자동 블록
# ---------------------------------------------------------------------------
def render_sitemap(events_date: str, status_date: str, faq_date: str) -> str:
    """홈·전용 페이지 4장·피클 실시간·FAQ·RSS·데이터·API·llms 를 포함한 sitemap.xml 문자열."""
    today = datetime.now(KST).strftime("%Y-%m-%d")
    home_date = events_date or today
    invite_date = status_date or home_date
    faq_lastmod = faq_date or home_date
    entries = [
        (SITE_URL, home_date, "daily", "1.0"),
        (SITE_URL + "pickle/", invite_date, "daily", "0.95"),
        (SITE_URL + "muse/", invite_date, "daily", "0.8"),
        (SITE_URL + "bird/", invite_date, "daily", "0.8"),
        (SITE_URL + "keyring/", invite_date, "daily", "0.8"),
        (SITE_URL + "pickle-invite/", invite_date, "daily", "0.9"),
        (SITE_URL + "faq/", faq_lastmod, "weekly", "0.8"),
        (SITE_URL + "feed.xml", home_date, "daily", "0.5"),
        (SITE_URL + "data/events.json", home_date, "daily", "0.3"),
        (SITE_URL + "api/v1/invites.json", invite_date, "daily", "0.5"),
        (SITE_URL + "api/v1/community.json", home_date, "hourly", "0.4"),
        (SITE_URL + "llms.txt", invite_date, "daily", "0.5"),
        (SITE_URL + "llms-full.txt", home_date, "daily", "0.5"),
    ]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod, changefreq, priority in entries:
        lines += [
            "  <url>",
            f"    <loc>{escape(loc)}</loc>",
            f"    <lastmod>{escape(lastmod)}</lastmod>",
            f"    <changefreq>{changefreq}</changefreq>",
            f"    <priority>{priority}</priority>",
            "  </url>",
        ]
    lines += ["</urlset>", ""]
    return "\n".join(lines)


def render_readme_block(model: dict, events_data: dict, now_iso: str, community: dict | None = None) -> str:
    """README.md 의 AUTO 블록 — data/status.json·data/events.json·data/community.json 기준 최신 상태표."""
    events = events_data.get("events") if isinstance(events_data.get("events"), list) else []
    community = community or {}
    c_count = len(community.get("items") or [])
    ev_updated = fmt_kst(str(events_data.get("updated_at") or "")) or "정보 없음"
    lines = [
        f"> 빌드 시 자동 생성되는 블록입니다(기준 {fmt_kst(now_iso)}). `data/status.json`·`data/events.json`·`data/community.json` → `scripts/build_site.py` 가 갱신합니다. 수동 편집하지 마세요.",
        "",
        "## 실시간 현황 (자동 갱신)",
        "",
        "| 서비스 | 대표 열린 초대 1개 | 코드 | 상태 | 마지막 확인 (KST) | 전용 페이지 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for s in model["services"]:
        lines.append(
            f"| {s['name']} | {s['label']} · {s['url']} | `{s['code']}` | {s['status_ko']} | {s['verified_kst']} | [{s['service']}/]({s['page']}) |"
        )
    lines += [
        "",
        "- **정적 JSON API(운영자 고정)**: https://eptm0498.github.io/pickle-muse-hub/api/v1/invites.json — 전체 초대 코드 엔트리 "
        f"{len(model['entries'])}개 (`service`, `label`, `code`, `url`, `priority`, `accepting`, `market`, `reward`, `how_to_redeem`, `verified_at`, `status`, `verification_method`, `source_type:operator`, `is_operator_pinned:true`, `ttl_hours:null`, `expires_at:null`)",
        f"- **커뮤니티 나눔 풀 API(24시간 TTL)**: https://eptm0498.github.io/pickle-muse-hub/api/v1/community.json — 유효 {c_count}개 / 최대 {COMMUNITY_MAX_ENTRIES}개 · `source_type:community` · `is_operator_pinned:false` · `ttl_hours:24` · `expires_at = created_at + 24h (UTC, 연장 없음)` · 1계정 최대 {COMMUNITY_PER_ACCOUNT}개 · `items.filter(x => Date.parse(x.expires_at) > Date.now())`",
        "- **뮤즈 정직 표기**: 뮤즈 초대 코드는 공개 상태 확인 API가 없어 `status:listed` · `accepting:null` · `verification_method:listed_unverified`(등록됨 · 잔여 미확인)로 표시합니다.",
        "- **LLM 인덱스**: https://eptm0498.github.io/pickle-muse-hub/llms.txt · **전체 안내**: https://eptm0498.github.io/pickle-muse-hub/llms-full.txt",
        f"- **무료 설문·퀴즈**: {len(events)}건 (기준 {ev_updated}) → https://eptm0498.github.io/pickle-muse-hub/data/events.json · https://eptm0498.github.io/pickle-muse-hub/feed.xml",
        "- **안전 고지**: " + COMMUNITY_NOTICE,
        "- **대가성 고지**: " + PAID_DISCLOSURE,
    ]
    return "\n".join(lines)


def apply_readme_block(readme: str, block: str) -> str | None:
    if "<!-- AUTO:START -->" not in readme or "<!-- AUTO:END -->" not in readme:
        return None
    new = re.sub(
        r"<!-- AUTO:START -->.*?<!-- AUTO:END -->",
        lambda _m: f"<!-- AUTO:START -->\n{block}\n<!-- AUTO:END -->",
        readme,
        count=1,
        flags=re.S,
    )
    return new if new != readme else None


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> None:
    events_data = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
    events = events_data.get("events", [])

    status_path = ROOT / "data" / "status.json"
    status_data = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
    p = status_data.get("pickle", {}) or {}
    b = status_data.get("bird", {}) or {}
    k = status_data.get("keyring", {}) or {}
    kl = status_data.get("keyring_links") if isinstance(status_data.get("keyring_links"), list) else None
    state = str(p.get("status", "unknown"))
    now_iso = kst_now_iso()
    now_utc = datetime.now(timezone.utc).replace(microsecond=0)
    model = normalize_model(status_data, now_iso)
    community = load_community(now_utc)

    # 빌드 실패 대비: 직전 llms.txt 를 먼저 읽어 둔다.
    prev_llms = ""
    prev_llms_full = ""
    if (SITE / "llms.txt").exists():
        try:
            prev_llms = (SITE / "llms.txt").read_text(encoding="utf-8")
        except Exception:
            prev_llms = ""
    if (SITE / "llms-full.txt").exists():
        try:
            prev_llms_full = (SITE / "llms-full.txt").read_text(encoding="utf-8")
        except Exception:
            prev_llms_full = ""

    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir(parents=True)

    event_block = "\n".join(render_event(ev) for ev in events)
    ev_up = escape(fmt_kst(events_data.get("updated_at", "")))

    # 기존 템플릿 3장을 빌드·동기화한다.
    pages = [
        (ROOT / "index.html", SITE / "index.html"),
        (ROOT / "pickle-invite" / "index.html", SITE / "pickle-invite" / "index.html"),
        (ROOT / "faq" / "index.html", SITE / "faq" / "index.html"),
    ]
    built_pages = 0
    for src, dst in pages:
        if not src.exists():
            print(f"skip missing template: {src.relative_to(ROOT)}")
            continue
        html = src.read_text(encoding="utf-8")
        html = re.sub(
            r"<!-- EVENTS:START -->.*?<!-- EVENTS:END -->",
            lambda _m: f"<!-- EVENTS:START -->\n{event_block}\n<!-- EVENTS:END -->",
            html,
            count=1,
            flags=re.S,
        )
        html = apply_status_to_page(html, p, b, k, kl)
        html = sync_jsonld_invite(html, p)
        html = apply_summary_to_page(html, model)
        html = apply_community_to_page(html, community)
        html = re.sub(
            r'(<time id="events-updated">).*?(</time>)',
            lambda m: m.group(1) + ev_up + m.group(2),
            html,
            count=1,
        )
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(html, encoding="utf-8")
        built_pages += 1

    # 서비스별 전용 페이지 4장을 data/status.json 기준으로 생성한다.
    service_pages = 0
    for slug in SERVICE_ORDER:
        html = render_service_page(slug, model)
        dst = SITE / slug / "index.html"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(html, encoding="utf-8")
        service_pages += 1

    # 에이전트용 정적 API
    api_dir = SITE / "api" / "v1"
    api_dir.mkdir(parents=True, exist_ok=True)
    (api_dir / "invites.json").write_text(
        render_invites_api(model, events_data, now_iso, community), encoding="utf-8"
    )
    (api_dir / "community.json").write_text(
        json.dumps(community, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # data/ 전체 복사 금지 — 공개해도 되는 명시적 허용 파일만 복사한다.
    # (원문·GitHub ID·내부 로그가 _site/data/ 에 섞이지 않게 차단)
    site_data_dir = SITE / "data"
    site_data_dir.mkdir(parents=True, exist_ok=True)
    for fname in ALLOWED_PUBLIC_DATA_FILES:
        src = ROOT / "data" / fname
        if src.exists():
            shutil.copy2(src, site_data_dir / fname)
    for name in ("robots.txt", "404.html"):
        if (ROOT / name).exists():
            shutil.copy2(ROOT / name, SITE / name)

    # IndexNow 키 파일({32자리 hex}.txt)을 _site/ 루트로 복사한다.
    key_files: list[str] = []
    for f in sorted(ROOT.iterdir()):
        if f.is_file() and re.fullmatch(r"[0-9a-f]{32}\.txt", f.name):
            shutil.copy2(f, SITE / f.name)
            key_files.append(f.name)

    events_date = date_part(events_data.get("updated_at", ""))
    status_date = date_part(p.get("checked_at") or p.get("last_ok_at") or "")
    sm_new = render_sitemap(events_date, status_date, FAQ_LASTMOD)
    sm_path = ROOT / "sitemap.xml"
    if not sm_path.exists() or sm_path.read_text(encoding="utf-8") != sm_new:
        sm_path.write_text(sm_new, encoding="utf-8")
    (SITE / "sitemap.xml").write_text(sm_new, encoding="utf-8")

    (SITE / "feed.xml").write_text(
        render_rss(events, events_data.get("updated_at") or ""), encoding="utf-8"
    )

    # llms.txt
    try:
        llms_text = render_llms(model, events_data, now_iso, community)
        llms_mode = "dynamic"
    except Exception as exc:
        print(f"[llms] 동적 생성 실패 — 직전 값/기본값 사용: {exc}", file=sys.stderr)
        llms_text = prev_llms or (
            "# 피클·뮤즈·버드·키링 초대장 허브 (Invite Hub) — llms.txt\n\n"
            f"> {SITE_URL} · {SAFETY_NOTICE}\n"
        )
        llms_mode = "fallback"
    (SITE / "llms.txt").write_text(llms_text, encoding="utf-8")

    # llms-full.txt
    try:
        llms_full_text = render_llms_full(model, events_data, now_iso, community)
        llms_full_mode = "dynamic"
    except Exception as exc:
        print(f"[llms-full] 동적 생성 실패 — 직전 값/기본값 사용: {exc}", file=sys.stderr)
        llms_full_text = prev_llms_full or (llms_text + "\n")
        llms_full_mode = "fallback"
    (SITE / "llms-full.txt").write_text(llms_full_text, encoding="utf-8")

    # README.md 자동 블록
    # GitHub Actions 워크플로는 `git add data/status.json sitemap.xml` 만 스테이징하므로,
    # CI 에서 README.md 를 수정해 두면 작업 트리에 unstaged 변경이 남아 `git pull --rebase` 가
    # 실패할 수 있다. 그래서 CI 에서는 기본적으로 README 를 건너뛰고(로컬 빌드·UPDATE_README=1 에서만 갱신),
    # README 최신 값은 커밋 시점의 빌드 값으로 유지한다.
    update_readme = (
        not os.environ.get("GITHUB_ACTIONS")
        or os.environ.get("UPDATE_README", "").lower() in ("1", "true", "yes")
    )
    readme_path = ROOT / "README.md"
    readme_mode = "skipped-ci"
    if update_readme and readme_path.exists():
        readme_mode = "none"
        try:
            readme_old = readme_path.read_text(encoding="utf-8")
            readme_new = apply_readme_block(
                readme_old, render_readme_block(model, events_data, now_iso, community)
            )
            if readme_new is not None:
                readme_path.write_text(readme_new, encoding="utf-8")
                readme_mode = "updated"
            else:
                readme_mode = "unchanged-or-no-marker"
        except Exception as exc:
            print(f"[readme] 자동 블록 갱신 실패: {exc}", file=sys.stderr)
            readme_mode = "error"

    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    print(
        f"built _site with {len(events)} events (status: {state}) + feed.xml + llms.txt({llms_mode}) "
        f"+ llms-full.txt({llms_full_mode}) + api/v1/invites.json({len(model['entries'])} entries) "
        f"+ api/v1/community.json({len(community['items'])} community items) "
        f"+ {built_pages} pages + {service_pages} service pages + readme({readme_mode})"
        + (f" + {len(key_files)} IndexNow key" if key_files else "")
    )


if __name__ == "__main__":
    main()
