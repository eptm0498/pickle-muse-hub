#!/usr/bin/env python3
"""피클(Pickle) 초대장 상태만 확인해 data/status.json 을 갱신한다.

- 확인 대상: https://pickle.com/i/T5WH68BXHB4V
- 읽는 값: HTTP 상태 코드와 초대 데이터의 accepting (true/false) 뿐.
- 초대자 이름 등 다른 응답 필드와 개인정보는 저장하지 않는다.
- 외부 시크릿/토큰 없이 표준 라이브러리만으로 동작한다.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUS_PATH = ROOT / "data" / "status.json"

INVITE_URL = "https://pickle.com/i/T5WH68BXHB4V"
INVITE_CODE = "T5WH68BXHB4V"
MUSE_CODE = "OOCCS3"
MUSE_JOIN = "https://muse.ai/join"

KST = timezone(timedelta(hours=9))


def kst_now_iso() -> str:
    return datetime.now(KST).replace(microsecond=0).isoformat()


def fetch(url: str) -> tuple[int, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; pickle-muse-hub-status/1.0)",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "ko,en;q=0.8",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=25) as res:
        return res.status, res.read().decode("utf-8", "replace")


def parse_accepting(html: str) -> bool | None:
    """invite-link-data JSON 에서 accepting 값만 꺼낸다."""
    m = re.search(
        r'<script[^>]*id=["\']invite-link-data["\'][^>]*>(.*?)</script>', html, re.S
    )
    if m:
        try:
            data = json.loads(m.group(1))
            invite = data.get("invite") if isinstance(data, dict) else None
            if isinstance(invite, dict) and isinstance(invite.get("accepting"), bool):
                return invite["accepting"]
        except Exception:
            pass
    m2 = re.search(r'"accepting"\s*:\s*(true|false)', html)
    if m2:
        return m2.group(1) == "true"
    return None


def main() -> int:
    prev: dict = {}
    if STATUS_PATH.exists():
        try:
            prev = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    prev_pickle = prev.get("pickle") if isinstance(prev, dict) else None
    prev_pickle = prev_pickle if isinstance(prev_pickle, dict) else {}

    now = kst_now_iso()
    pickle_status = {
        "url": INVITE_URL,
        "code": INVITE_CODE,
        "accepting": prev_pickle.get("accepting"),
        "http_status": prev_pickle.get("http_status"),
        "checked_at": now,
        "last_ok_at": prev_pickle.get("last_ok_at"),
        "status": "unknown",
    }

    try:
        http_status, html = fetch(INVITE_URL)
        pickle_status["http_status"] = http_status
        accepting = parse_accepting(html)
        if accepting is None:
            print("accepting 값을 찾지 못했습니다 (HTML 형식 변경 가능성)", file=sys.stderr)
        else:
            pickle_status["accepting"] = accepting
            pickle_status["status"] = "open" if accepting else "closed"
            pickle_status["last_ok_at"] = now
    except Exception as exc:  # 네트워크 오류 등: 이전 확인값을 유지하고 unknown 표시
        print(f"초대장 상태 확인 실패: {exc}", file=sys.stderr)

    out = {
        "pickle": pickle_status,
        "muse": {"code": MUSE_CODE, "join_url": MUSE_JOIN},
    }
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"

    old_text = STATUS_PATH.read_text(encoding="utf-8") if STATUS_PATH.exists() else ""
    if text != old_text:
        STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATUS_PATH.write_text(text, encoding="utf-8")
        print("data/status.json updated:", pickle_status["status"])
    else:
        print("data/status.json unchanged:", pickle_status["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
