#!/usr/bin/env python3
"""피클(Pickle) 초대장 후보들의 상태를 우선순위대로 확인해 data/status.json 을 갱신한다.

- 우선순위 후보 목록(INVITE_CANDIDATES)을 1순위부터 차례대로 확인한다.
- 읽는 값: HTTP 상태 코드와 초대 데이터의 accepting (true/false) 뿐.
- 초대자 이름 등 다른 응답 필드와 개인정보는 저장하지 않는다.
- 가장 높은 순위의 열린(accepting:true) 링크 1개를 현재 링크로 기록하고,
  후보별 결과는 candidates 배열에 남긴다. 모두 마감이면 status 는 closed.
- 보조 섹션의 네이버 버드(Bird) 초대 링크는 별도로 가볍게 확인해 bird 필드에 남긴다.
  버드 확인이 실패해도 pickle·muse 기록과 스크립트 종료 코드에는 영향을 주지 않는다.
- 보조 섹션의 키링(Keyring) 초대 링크 3개는 각각 초대장 페이지가 열리는지(HTTP 200 + 초대장 문구)만
  가볍게 확인해 keyring_links 배열(1호·2호·3호)에 남기고, 기존 호환용 keyring 필드에는 1호 결과를 둔다.
  잔여 수량은 휴대폰 번호를 보내야만(가입 API 호출) 판별되므로 이 점검은 번호를 보내지 않고
  status 를 항상 "unknown" 으로 둔다(오탐 closed 방지).
  키링 확인이 실패해도 pickle·muse·bird 기록과 종료 코드에는 영향을 주지 않는다.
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

INVITE_BASE = "https://pickle.com/i/"
# 우선순위 순(1순위 → 3순위). 새 후보는 {"priority": N, "code": "..."} 한 줄만 추가하면 다음 점검부터 반영된다.
INVITE_CANDIDATES = [
    {"priority": 1, "code": "6YGG9CQRK5BB"},
    {"priority": 2, "code": "T5WH68BXHB4V"},
    {"priority": 3, "code": "VVN9DTWKS32F"},
]
MUSE_CODE = "OOCCS3"
MUSE_JOIN = "https://muse.ai/join"
# 보조 섹션: 뮤즈(Muse) 초대 코드 3개(1호 OOCCS3, 2호 OMCAIU, 3호 N8PG7E). 외부에는 중립 라벨만 쓴다.
MUSE_CODES = [
    {"slot": 1, "label": "뮤즈 초대 코드 1", "code": "OOCCS3"},
    {"slot": 2, "label": "뮤즈 초대 코드 2", "code": "OMCAIU"},
    {"slot": 3, "label": "뮤즈 초대 코드 3", "code": "N8PG7E"},
]

# 보조 섹션: 네이버 버드(Bird) 초대 링크. 공개 JSON API의 usable 불리언만 읽는다.
BIRD_CODE = "BIRD-JMCYVJDX"
BIRD_URL = f"https://bird.naver.com/invite/{BIRD_CODE}"
BIRD_API = f"https://bird.naver.com/api/invites/v1/{BIRD_CODE}"

# 보조 섹션: 키링(Keyring) 초대 링크 3개. 각 초대장 페이지 열림 여부만 확인한다.
# 잔여 수량은 번호를 넣고 POST /v1/invites/claim 을 호출한 뒤에야 알 수 있어(409 = 모두 사용됨)
# 이 점검은 번호를 보내지 않으므로 status 는 항상 unknown 으로 둔다.
# 순서(1호 → 2호 → 3호)는 화면·llms.txt 표시 순서와 같다. 새 링크는 아래 배열에 한 줄 추가하면 된다.
KEYRING_INVITES = [
    {
        "slot": 1,
        "label": "키링 초대 링크 1",
        "code": "A3B5ZTA9",
        "url": (
            "https://keyringapp.ai/invite?i=A3B5ZTA9"
            "&share_id=dbe50583-51d5-44b2-a376-5b0d6e60ad9d&share_channel=copy"
        ),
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
        # 공개용 정제 URL — share_id·share_channel 추적 파라미터 없음.
        "url": "https://keyringapp.ai/invite?i=QEPZMKMN",
    },
]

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


def check_candidate(cand: dict) -> dict:
    """후보 1개의 상태를 확인한다(개인정보 없이 priority·code·status·accepting·http_status 만)."""
    code = str(cand["code"])
    result: dict = {
        "priority": cand["priority"],
        "code": code,
        "status": "unknown",
        "accepting": None,
        "http_status": None,
    }
    try:
        http_status, html = fetch(INVITE_BASE + code)
        result["http_status"] = http_status
        accepting = parse_accepting(html)
        if accepting is None:
            print(
                f"[{cand['priority']}순위] accepting 값을 찾지 못했습니다 (HTML 형식 변경 가능성)",
                file=sys.stderr,
            )
        else:
            result["accepting"] = accepting
            result["status"] = "open" if accepting else "closed"
    except Exception as exc:  # 네트워크 오류 등: unknown 으로 두고 다음 후보를 계속 확인
        print(f"[{cand['priority']}순위] 초대장 상태 확인 실패: {exc}", file=sys.stderr)
    return result


def check_bird(prev_bird: dict) -> dict:
    """네이버 버드 초대 링크 상태를 확인한다.

    - 읽는 값: HTTP 상태 코드와 공개 API 응답의 usable (true/false) 뿐.
    - 초대자 닉네임 등 다른 응답 필드는 읽지도 저장하지도 않는다.
    - 어떤 실패가 나도 예외를 밖으로 던지지 않아 피클·뮤즈 점검을 깨뜨리지 않는다.
    """
    prev_bird = prev_bird if isinstance(prev_bird, dict) else {}
    now = kst_now_iso()
    result: dict = {
        "code": BIRD_CODE,
        "url": BIRD_URL,
        "usable": None,
        "http_status": None,
        "status": "unknown",
        "checked_at": now,
        "last_ok_at": prev_bird.get("last_ok_at"),
    }
    try:
        req = urllib.request.Request(
            BIRD_API,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; pickle-muse-hub-status/1.0)",
                "Accept": "application/json",
                "Cache-Control": "no-cache",
            },
        )
        with urllib.request.urlopen(req, timeout=25) as res:
            http_status = res.status
            body = res.read().decode("utf-8", "replace")
        result["http_status"] = http_status
        data = json.loads(body)
        usable = data.get("usable") if isinstance(data, dict) else None
        if isinstance(usable, bool):
            result["usable"] = usable
            result["status"] = "open" if usable else "closed"
            result["last_ok_at"] = now
        else:
            print(
                "[버드] usable 값을 찾지 못했습니다 (API 형식 변경 가능성)",
                file=sys.stderr,
            )
    except Exception as exc:  # 봇 차단·네트워크 오류 등: unknown 으로 두고 피클·뮤즈는 계속
        print(f"[버드] 초대 링크 상태 확인 실패: {exc}", file=sys.stderr)
    return result


def check_keyring_link(invite: dict, prev_link: dict) -> dict:
    """키링(Keyring) 초대 링크 1개의 초대장 페이지 열림 여부만 확인한다.

    - 읽는 값: HTTP 상태 코드와 초대장 페이지의 정적 문구(키링 초대장이 / 시작하기) 뿐.
    - 초대자 이름 등 어떤 개인정보도 읽지도 저장하지도 않는다.
    - 초대권 소진 여부는 휴대폰 번호를 입력한 뒤에만 확인되므로(status=unknown 고정)
      이 점검은 번호를 보내지 않는다. 판별 불가를 closed 로 오탐하지 않는다.
    - 어떤 실패가 나도 예외를 밖으로 던지지 않는다.
    """
    prev_link = prev_link if isinstance(prev_link, dict) else {}
    now = kst_now_iso()
    label = str(invite.get("label") or f"키링 초대 링크 {invite.get('slot', '')}").strip()
    result: dict = {
        "slot": invite.get("slot"),
        "label": label,
        "code": invite["code"],
        "url": invite["url"],
        "page_ok": None,
        "http_status": None,
        "status": "unknown",
        "checked_at": now,
        "last_ok_at": prev_link.get("last_ok_at"),
    }
    try:
        http_status, html = fetch(invite["url"])
        result["http_status"] = http_status
        page_ok = (http_status == 200) and ("키링 초대장이" in html) and ("시작하기" in html)
        result["page_ok"] = bool(page_ok)
        if page_ok:
            result["last_ok_at"] = now
        else:
            print(
                f"[{label}] 초대장 페이지는 응답했지만 기대한 초대장 문구를 찾지 못했습니다",
                file=sys.stderr,
            )
    except Exception as exc:  # 봇 차단·네트워크 오류 등: 확인 불가로 두고 피클·뮤즈·버드 점검은 계속
        print(f"[{label}] 초대장 페이지 확인 실패: {exc}", file=sys.stderr)
    return result


def check_keyring(prev_keyring: dict, prev_links: list | None = None) -> list[dict]:
    """키링(Keyring) 초대 링크 전체(1호·2호·3호)를 확인해 결과 배열을 돌려준다."""
    prev_keyring = prev_keyring if isinstance(prev_keyring, dict) else {}
    prev_by_code: dict = {}
    if isinstance(prev_links, list):
        for link in prev_links:
            if isinstance(link, dict) and link.get("code"):
                prev_by_code[str(link["code"])] = link
    if prev_keyring.get("code"):
        prev_by_code.setdefault(str(prev_keyring["code"]), prev_keyring)
    return [
        check_keyring_link(invite, prev_by_code.get(str(invite["code"]), {}))
        for invite in KEYRING_INVITES
    ]


def main() -> int:
    prev: dict = {}
    if STATUS_PATH.exists():
        try:
            prev = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    prev_pickle = prev.get("pickle") if isinstance(prev, dict) else None
    prev_pickle = prev_pickle if isinstance(prev_pickle, dict) else {}

    candidates = [
        check_candidate(c)
        for c in sorted(INVITE_CANDIDATES, key=lambda x: int(x["priority"]))
    ]
    if not candidates:
        print("INVITE_CANDIDATES 가 비어 있습니다.", file=sys.stderr)
        return 1

    # 가장 높은 순위의 열린 링크 1개를 고른다.
    selected = next((c for c in candidates if c["accepting"] is True), None)
    if selected is not None:
        state, accepting, chosen = "open", True, selected
    elif all(c["accepting"] is False for c in candidates):
        state, accepting, chosen = "closed", False, candidates[0]
    else:  # 열린 후보가 없지만 확인 실패(unknown)가 섞여 있어 마감이라고 단정할 수 없음
        state, accepting, chosen = "unknown", None, candidates[0]

    now = kst_now_iso()
    ok = state in ("open", "closed")
    pickle_status = {
        "url": INVITE_BASE + chosen["code"],
        "code": chosen["code"],
        "accepting": accepting,
        "http_status": chosen["http_status"],
        "checked_at": now,
        "last_ok_at": now if ok else prev_pickle.get("last_ok_at"),
        "status": state,
        "priority": chosen["priority"],
        "candidates": candidates,
    }

    keyring_links = check_keyring(
        prev.get("keyring") if isinstance(prev, dict) else {},
        prev.get("keyring_links") if isinstance(prev, dict) else None,
    )
    out = {
        "pickle": pickle_status,
        "muse": {
            "code": MUSE_CODE,
            "join_url": MUSE_JOIN,
            # 뮤즈 초대 코드는 상태 점검 API 가 없어 고정 목록을 "active" 로 표시하고,
            # 이 점검이 목록을 확인한 시각을 checked_at 에 남긴다.
            "status": "active",
            "checked_at": now,
            "links": [
                {
                    "slot": m["slot"],
                    "label": m["label"],
                    "code": m["code"],
                    "join_url": MUSE_JOIN,
                }
                for m in MUSE_CODES
            ],
        },
        "bird": check_bird(prev.get("bird") if isinstance(prev, dict) else {}),
        # 호환: 기존 keyring 필드에는 1호(첫 링크) 결과를 그대로 둔다.
        "keyring": keyring_links[0] if keyring_links else {},
        "keyring_links": keyring_links,
    }
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"

    old_text = STATUS_PATH.read_text(encoding="utf-8") if STATUS_PATH.exists() else ""
    if text != old_text:
        STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATUS_PATH.write_text(text, encoding="utf-8")
        print(
            "data/status.json updated:",
            state,
            f"(priority {chosen['priority']}, {chosen['code']})",
        )
    else:
        print(
            "data/status.json unchanged:",
            state,
            f"(priority {chosen['priority']}, {chosen['code']})",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
