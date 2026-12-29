#!/usr/bin/env python3
"""data/events.json · data/status.json 을 읽어 _site/ 정적 사이트를 만든다.

- index.html 의 <!-- EVENTS:START --> … <!-- EVENTS:END --> 사이에
  이벤트 카드 HTML을 주입해 검색엔진·JS 꺼진 브라우저에서도 내용이 보이게 한다.
- data/events.json 을 RSS 2.0 피드(_site/feed.xml)로도 내보낸다.
- 홈(index.html)과 서브페이지(pickle-invite/index.html, faq/index.html)를
  _site/ 로 함께 빌드하며, 초대장 상태 배지·현재 최우선 링크·후보 상태·확인 시각을
  data/status.json 기준으로 동기화한다(보조 네이버 버드 초대 링크의 배지·확인 시각 포함).
- sitemap.xml 을 홈·서브페이지 2장·feed·data 를 포함해 자동 생성한다.
- 루트의 IndexNow 32자리 hex 키 파일({key}.txt)을 _site/ 로 복사한다.
- 개인정보를 다루지 않는다.
"""
from __future__ import annotations

import json
import re
import shutil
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


def apply_status_to_page(html: str, p: dict, bird: dict | None = None) -> str:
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
    return html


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
    state = str(p.get("status", "unknown"))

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
        html = apply_status_to_page(html, p, b)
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

    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    print(
        f"built _site with {len(events)} events (status: {state}) + feed.xml + {built_pages} pages"
        + (f" + {len(key_files)} IndexNow key" if key_files else "")
    )


if __name__ == "__main__":
    main()
