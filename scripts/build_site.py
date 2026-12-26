#!/usr/bin/env python3
"""data/events.json · data/status.json 을 읽어 _site/ 정적 사이트를 만든다.

- index.html 의 <!-- EVENTS:START --> … <!-- EVENTS:END --> 사이에
  이벤트 카드 HTML을 주입해 검색엔진·JS 꺼진 브라우저에서도 내용이 보이게 한다.
- 초대장 상태 배지/확인 시각, 이벤트 기준 시각, sitemap lastmod 를 갱신한다.
- 개인정보를 다루지 않는다.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"
KST = timezone(timedelta(hours=9))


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

    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    print(f"built _site with {len(events)} events (status: {state})")


if __name__ == "__main__":
    main()
