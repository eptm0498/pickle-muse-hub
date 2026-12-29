#!/usr/bin/env python3
"""data/events.json · data/status.json 을 읽어 _site/ 정적 사이트를 만든다.

- index.html 의 <!-- EVENTS:START --> … <!-- EVENTS:END --> 사이에
  이벤트 카드 HTML을 주입해 검색엔진·JS 꺼진 브라우저에서도 내용이 보이게 한다.
- data/events.json 을 RSS 2.0 피드(_site/feed.xml)로도 내보낸다.
- 초대장 상태 배지/확인 시각, 이벤트 기준 시각, sitemap lastmod 를 갱신한다.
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


def sync_pickle_invite(html: str, p: dict) -> str:
    """data/status.json 의 현재 최우선 열린 링크를 index.html 정적 기본값에도 반영한다."""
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


def main() -> None:
    events_data = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
    events = events_data.get("events", [])

    status_path = ROOT / "data" / "status.json"
    status_data = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
    p = status_data.get("pickle", {}) or {}
    state = p.get("status", "unknown")
    if state == "open":
        badge_text, badge_cls = "지금 열림", "badge badge-ok"
    elif state == "closed":
        badge_text, badge_cls = "마감됨", "badge badge-off"
    else:
        badge_text, badge_cls = "상태 확인 실패", "badge badge-warn"

    html = (ROOT / "index.html").read_text(encoding="utf-8")

    block = "\n".join(render_event(ev) for ev in events)
    html = re.sub(
        r"<!-- EVENTS:START -->.*?<!-- EVENTS:END -->",
        lambda _m: f"<!-- EVENTS:START -->\n{block}\n<!-- EVENTS:END -->",
        html,
        count=1,
        flags=re.S,
    )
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
    ev_up = escape(fmt_kst(events_data.get("updated_at", "")))
    html = re.sub(
        r'(<time id="events-updated">).*?(</time>)',
        lambda m: m.group(1) + ev_up + m.group(2),
        html,
        count=1,
    )

    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir(parents=True)
    (SITE / "index.html").write_text(html, encoding="utf-8")
    shutil.copytree(ROOT / "data", SITE / "data")
    for name in ("robots.txt", "404.html"):
        if (ROOT / name).exists():
            shutil.copy2(ROOT / name, SITE / name)

    lastmod = (events_data.get("updated_at") or "")[:10] or datetime.now(KST).strftime("%Y-%m-%d")
    sm_path = ROOT / "sitemap.xml"
    if sm_path.exists():
        sm_old = sm_path.read_text(encoding="utf-8")
        sm_new = re.sub(r"<lastmod>[^<]*</lastmod>", f"<lastmod>{lastmod}</lastmod>", sm_old)
        if sm_new != sm_old:
            sm_path.write_text(sm_new, encoding="utf-8")
        (SITE / "sitemap.xml").write_text(sm_new, encoding="utf-8")

    (SITE / "feed.xml").write_text(
        render_rss(events, events_data.get("updated_at") or ""), encoding="utf-8"
    )

    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    print(f"built _site with {len(events)} events (status: {state}) + feed.xml")


if __name__ == "__main__":
    main()
