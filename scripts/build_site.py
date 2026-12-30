#!/usr/bin/env python3
"""data/events.json · data/status.json 을 읽어 _site/ 정적 사이트를 만든다.

- index.html 의 <!-- EVENTS:START --> … <!-- EVENTS:END --> 사이에
  이벤트 카드 HTML을 주입해 검색엔진·JS 꺼진 브라우저에서도 내용이 보이게 한다.
- data/events.json 을 RSS 2.0 피드(_site/feed.xml)로도 내보낸다.
- 홈(index.html)과 서브페이지(pickle-invite/index.html, faq/index.html)를
  _site/ 로 함께 빌드하며, 초대장 상태 배지·현재 최우선 링크·후보 상태·확인 시각을
  data/status.json 기준으로 동기화한다(보조 네이버 버드·키링 초대 링크의 배지·확인 시각 포함).
- sitemap.xml 을 홈·서브페이지 2장·feed·data 를 포함해 자동 생성한다.
- AI 에이전트·검색봇용 llms.txt 를 data/status.json·data/events.json 기준으로 동적 생성한다
  (생성 실패 시 직전 llms.txt, 그것도 없으면 기본값으로 대체).
- 홈 JSON-LD 의 ItemList(초대 링크 우선순위 목록) 중 피클 항목을 data/status.json 기준으로 동기화한다.
- 루트의 IndexNow 32자리 hex 키 파일({key}.txt)을 _site/ 로 복사한다.
- 개인정보를 다루지 않는다.
"""
from __future__ import annotations

import json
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
FAQ_LASTMOD = "2026-12-29"
# llms.txt·JSON-LD 생성 시 data/status.json 을 못 읽었을 때 쓰는 기본값(마지막 확인값 보존).
DEFAULT_PICKLE_CODE = "T5WH68BXHB4V"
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
]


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


def render_candidate_rows(candidates: list[dict]) -> str:
    """pickle-invite 페이지의 우선순위 후보 상태 목록을 정적으로 렌더링한다."""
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


def bird_badge(state: str) -> tuple[str, str]:
    if state == "open":
        return "지금 열림", "badge badge-ok"
    if state == "closed":
        return "사용 불가", "badge badge-off"
    return "상태 확인 실패", "badge badge-warn"


def apply_bird_to_page(html: str, b: dict) -> str:
    """보조 섹션의 네이버 버드(Bird) 초대 링크 배지·확인 시각을 data/status.json 기준으로 동기화한다."""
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


def keyring_badge(page_ok) -> tuple[str, str]:
    """키링은 초대장 페이지 열림 여부만 표시한다(잔여 수량은 번호 입력 후에만 확인 가능)."""
    if page_ok is True:
        return "초대장 페이지 열림", "badge badge-ok"
    if page_ok is False:
        return "페이지 확인 실패", "badge badge-warn"
    return "상태 미확인", "badge badge-muse"


def apply_keyring_to_page(html: str, k: dict, links: list | None = None) -> str:
    """보조 섹션의 키링(Keyring) 초대 링크 2개 배지·확인 시각을 data/status.json 기준으로 동기화한다.

    첫 번째 링크는 기존 id(keyring-badge/keyring-checked), 두 번째 링크는
    keyring2-badge/keyring2-checked 를 쓴다.
    """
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


def llms_state_label(state: str) -> str:
    return {
        "open": "open (지금 열림)",
        "closed": "closed (마감)",
    }.get(state, "unknown (확인 실패)")


def render_llms(status_data: dict, events_data: dict) -> str:
    """AI 에이전트·검색봇이 바로 파싱할 수 있는 llms.txt(Markdown)를 만든다.

    data/status.json 의 현재 열린 피클 링크·후보 상태·버드 상태와 data/events.json 의 건수를 반영한다.
    """
    status_data = status_data if isinstance(status_data, dict) else {}
    events_data = events_data if isinstance(events_data, dict) else {}
    p = status_data.get("pickle") if isinstance(status_data.get("pickle"), dict) else {}
    b = status_data.get("bird") if isinstance(status_data.get("bird"), dict) else {}
    m = status_data.get("muse") if isinstance(status_data.get("muse"), dict) else {}
    k = status_data.get("keyring") if isinstance(status_data.get("keyring"), dict) else {}

    code = str(p.get("code") or DEFAULT_PICKLE_CODE)
    url = str(p.get("url") or f"https://pickle.com/i/{code}")
    state = str(p.get("status") or "unknown")
    priority = p.get("priority")
    checked = fmt_kst(p.get("checked_at") or p.get("last_ok_at") or "") or "정보 없음"
    candidates = p.get("candidates") if isinstance(p.get("candidates"), list) else []

    cand_lines: list[str] = []
    for c in sorted(candidates, key=lambda x: int(x.get("priority", 0) or 0)):
        if not isinstance(c, dict) or not c.get("code"):
            continue
        c_code = str(c.get("code"))
        c_state = str(c.get("status", "unknown"))
        mark = " ← 현재 선택된 링크" if c_code == code else ""
        cand_lines.append(
            f"  - {c.get('priority', '?')}순위 `{c_code}` — {llms_state_label(c_state)}{mark}"
        )
    if not cand_lines:
        cand_lines.append("  - 후보 목록 정보 없음 (data/status.json 확인)")

    muse_code = str(m.get("code") or DEFAULT_MUSE_CODE)
    muse_url = str(m.get("join_url") or DEFAULT_MUSE_URL)
    muse_links: list[dict] = []
    if isinstance(m.get("links"), list):
        for i, mm in enumerate(m["links"], start=1):
            if isinstance(mm, dict) and mm.get("code"):
                muse_links.append(
                    {
                        "slot": mm.get("slot") or i,
                        "label": str(mm.get("label") or f"뮤즈 초대 코드 {i}"),
                        "code": str(mm["code"]),
                        "join_url": str(mm.get("join_url") or muse_url),
                    }
                )
    if not muse_links:
        muse_links = [dict(x) for x in DEFAULT_MUSE_LINKS]

    bird_code = str(b.get("code") or DEFAULT_BIRD_CODE)
    bird_url = str(b.get("url") or f"https://bird.naver.com/invite/{bird_code}")
    bird_state = str(b.get("status") or "unknown")
    bird_checked = fmt_kst(b.get("checked_at") or b.get("last_ok_at") or "") or "정보 없음"

    keyring_code = str(k.get("code") or DEFAULT_KEYRING_CODE)
    keyring_url = str(k.get("url") or DEFAULT_KEYRING_URL)
    keyring_checked = fmt_kst(k.get("checked_at") or k.get("last_ok_at") or "") or "정보 없음"

    def _keyring_page_label(page_ok) -> str:
        if page_ok is True:
            return "초대장 페이지 열림"
        if page_ok is False:
            return "페이지 확인 실패"
        return "상태 미확인"

    keyring_page_label = _keyring_page_label(k.get("page_ok"))
    keyring_links: list[dict] = []
    if isinstance(status_data.get("keyring_links"), list):
        for i, kk in enumerate(status_data["keyring_links"], start=1):
            if not isinstance(kk, dict) or not kk.get("code"):
                continue
            keyring_links.append(
                {
                    "slot": kk.get("slot") or i,
                    "label": str(kk.get("label") or f"키링 초대 링크 {i}"),
                    "code": str(kk["code"]),
                    "url": str(kk.get("url") or DEFAULT_KEYRING_URL),
                    "page_label": _keyring_page_label(kk.get("page_ok")),
                    "checked": fmt_kst(kk.get("checked_at") or kk.get("last_ok_at") or "")
                    or "정보 없음",
                }
            )
    if not keyring_links:
        base = (
            [dict(x) for x in DEFAULT_KEYRING_LINKS]
            if not k.get("code")
            else [{"slot": 1, "label": "키링 초대 링크 1", "code": keyring_code, "url": keyring_url}]
        )
        keyring_links = [
            {
                "slot": x.get("slot"),
                "label": x.get("label"),
                "code": x.get("code"),
                "url": x.get("url"),
                "page_label": keyring_page_label,
                "checked": keyring_checked,
            }
            for x in base
        ]

    muse_summary_lines = [
        f"- 보조 {ml['label']}: `{ml['code']}` — 가입 링크 {ml['join_url']}"
        for ml in muse_links
    ]
    muse_detail_lines = [
        f"- {ml['label']}: `{ml['code']}` — 가입 링크 {ml['join_url']} · 가입 후 48시간 이내 설정에서 입력하면 양쪽 모두 Muse 토큰 10억 개"
        for ml in muse_links
    ]
    keyring_summary_lines = [
        f"- 보조 {kl['label']}: {kl['url']} — 초대 코드 `{kl['code']}` · {kl['page_label']} (잔여 수량은 휴대폰 번호 입력 후 확인)"
        for kl in keyring_links
    ]
    keyring_detail_lines = [
        f"- {kl['label']}: {kl['url']} — 초대 코드 `{kl['code']}` · {kl['page_label']} · 마지막 확인 {kl['checked']} · 잔여 수량은 휴대폰 번호 입력 후에만 확인되며, 가입 완료 시 양측에 혜택이 제공될 수 있음"
        for kl in keyring_links
    ]

    events = events_data.get("events") if isinstance(events_data.get("events"), list) else []
    ev_count = len(events)
    ev_updated = fmt_kst(events_data.get("updated_at", "")) or "정보 없음"

    priority_text = f"{priority}순위" if priority else "순위 정보 없음"

    lines = [
        "# 피클(Pickle) 초대장 · 피클 초대 링크 나눔 허브",
        "",
        "> 피클(Pickle) 초대 링크를 1순위로 나눔하는 무료 공개 허브입니다. 지금 열린 피클 초대 링크·초대 코드와 보조 초대 코드(뮤즈·네이버 버드·키링), 공공기관 비로그인 설문·기프티콘 이벤트를 공식 원문 링크로만 정리합니다. 6시간마다 자동 갱신됩니다.",
        "",
        "## 한눈에 (AI 에이전트용 요약)",
        f"- 현재 열린 피클 초대 링크: {url}",
        f"- 피클 초대 코드: `{code}` ({priority_text})",
        f"- 피클 초대 상태: {llms_state_label(state)} · 마지막 확인 {checked}",
        *muse_summary_lines,
        f"- 보조 네이버 버드 초대 링크: {bird_url} — 코드 `{bird_code}` · {llms_state_label(bird_state)}",
        *keyring_summary_lines,
        "",
        "## 피클(Pickle) 초대 링크 — 1순위 자동 선택",
        f"- 현재 열린 링크: {url}",
        f"- 초대 코드: `{code}`",
        f"- 현재 순위: {priority_text}",
        f"- 상태: {llms_state_label(state)}",
        f"- 마지막 확인: {checked}",
        "- 자동 선택 구조: 우선순위 후보(1순위부터)를 차례로 확인해 `accepting:true`인 가장 높은 순위의 링크 1개를 자동 선택합니다. 1순위 후보가 마감되면 다음 순위로 넘어가고, 1순위가 재개되면 다시 1순위로 돌아옵니다.",
        "- 후보 상태:",
        *cand_lines,
        "- 가입 순서: 앱을 먼저 설치하지 말고 초대 링크를 먼저 연다 → [시작하기] → 가입에 쓸 같은 휴대폰 번호로 문자 인증 → 가입 완료. 초대한 사람과 가입한 사람 모두 전체 초기화 티켓을 받습니다.",
        "",
        "## 보조 초대 코드",
        *muse_detail_lines,
        f"- 네이버 버드(Bird) 초대 링크: {bird_url} — 코드 `{bird_code}` · 상태 {llms_state_label(bird_state)} · 마지막 확인 {bird_checked}",
        *keyring_detail_lines,
        "",
        "## 실시간 JSON API · 데이터",
        f"- [초대장 상태 data/status.json]({SITE_URL}data/status.json): 6시간마다 자동 갱신되는 피클·버드 열림 상태와 키링 페이지 상태 (pickle.code·url·status·priority·candidates, muse.links, bird, keyring·keyring_links)",
        f"- [무료 설문·퀴즈 목록 data/events.json]({SITE_URL}data/events.json): 로그인 없이 참여 가능한 공개 이벤트 {ev_count}건 (기준 {ev_updated})",
        f"- [sitemap.xml]({SITE_URL}sitemap.xml)",
        f"- [RSS 2.0 feed.xml]({SITE_URL}feed.xml)",
        "",
        "## 주요 페이지",
        f"- [홈 — 피클 초대장 · 피클 초대 링크 나눔]({SITE_URL}): 지금 열린 피클 초대 링크·가입 순서·FAQ·초대 링크 구조화 데이터(JSON-LD)",
        f"- [실시간 열린 피클 초대 링크]({SITE_URL}pickle-invite/): 우선순위 후보별 열림·마감 상태와 현재 최우선 링크",
        f"- [피클 초대장 FAQ]({SITE_URL}faq/): 마감 해결·리필 주기·가입 순서·전체 초기화 티켓·일일 사용량 한도",
        f"- [llms.txt]({SITE_URL}llms.txt): 이 문서",
        "",
        "## 고지",
        "- 대가성 안내: 이 허브의 초대 링크로 가입하면 초대한 사람과 가입한 사람 모두 혜택(전체 초기화 티켓·토큰 등)을 받습니다.",
        "- 무료이며 돈·비밀번호·인증번호를 요구하지 않습니다.",
        "- 개인정보를 수집·저장하지 않으며, 이벤트 링크에는 제휴·추적·추천인 파라미터가 없습니다. 모든 이벤트는 주최 기관 공식 원문으로 직행합니다.",
        "",
    ]
    return "\n".join(lines)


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


def render_sitemap(events_date: str, status_date: str, faq_date: str) -> str:
    """홈·피클 실시간 링크·FAQ·RSS·이벤트 데이터를 포함한 sitemap.xml 문자열."""
    today = datetime.now(KST).strftime("%Y-%m-%d")
    home_date = events_date or today
    invite_date = status_date or home_date
    faq_lastmod = faq_date or home_date
    entries = [
        (SITE_URL, home_date, "daily", "1.0"),
        (SITE_URL + "pickle-invite/", invite_date, "daily", "0.9"),
        (SITE_URL + "faq/", faq_lastmod, "weekly", "0.8"),
        (SITE_URL + "feed.xml", home_date, "daily", "0.5"),
        (SITE_URL + "data/events.json", home_date, "daily", "0.3"),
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

    # 빌드 실패 대비: 직전 llms.txt 를 먼저 읽어 둔다.
    prev_llms = ""
    if (SITE / "llms.txt").exists():
        try:
            prev_llms = (SITE / "llms.txt").read_text(encoding="utf-8")
        except Exception:
            prev_llms = ""

    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir(parents=True)

    event_block = "\n".join(render_event(ev) for ev in events)
    ev_up = escape(fmt_kst(events_data.get("updated_at", "")))

    # 홈 + 서브페이지 2장을 함께 빌드·동기화한다.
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
        html = re.sub(
            r'(<time id="events-updated">).*?(</time>)',
            lambda m: m.group(1) + ev_up + m.group(2),
            html,
            count=1,
        )
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(html, encoding="utf-8")
        built_pages += 1

    shutil.copytree(ROOT / "data", SITE / "data")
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

    try:
        llms_text = render_llms(status_data, events_data)
        llms_mode = "dynamic"
    except Exception as exc:  # 동적 생성 실패 시 직전 값, 그것도 없으면 기본값 보존
        print(f"[llms] 동적 생성 실패 — 직전 값/기본값 사용: {exc}", file=sys.stderr)
        try:
            llms_text = prev_llms or render_llms({}, events_data)
        except Exception:
            llms_text = prev_llms or (
                "# 피클(Pickle) 초대장 · 피클 초대 링크 나눔 허브\n\n"
                f"> 현재 열린 피클 초대 링크: {SITE_URL}pickle\n"
            )
        llms_mode = "fallback"
    (SITE / "llms.txt").write_text(llms_text, encoding="utf-8")

    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    print(
        f"built _site with {len(events)} events (status: {state}) + feed.xml + llms.txt({llms_mode}) + {built_pages} pages"
        + (f" + {len(key_files)} IndexNow key" if key_files else "")
    )


if __name__ == "__main__":
    main()
