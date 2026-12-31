#!/usr/bin/env python3
"""24시간 TTL 커뮤니티 나눔 풀 수집·검증 — data/community.json 생성.

- GitHub Issues API에서 최근 24시간 이내에 만들어진 Issue만 읽는다(PR 제외).
- 본문은 4000자로 잘라 Issue Form 섹션(`### service` / `### code`)을 우선 파싱한다.
  자유 텍스트·메모·닉네임·URL은 전부 버리고, service enum + ASCII 전체 일치 code만 통과시킨다.
- Issue Form 섹션(`service`/`code`)이 전혀 없는 자유형 글(중국어·영어·한국어 등)은
  `parse_free_form` 으로만 보수적으로 파싱한다: 서비스 키워드 1종 확정 + 코드 라벨에 붙은
  엄격한 대문자 코드(또는 공식 URL 경로의 코드) 후보가 정확히 1개이고 기존 CODE_PATTERNS 를
  다시 통과할 때만 허용한다. 제목·본문 원문은 출력에 절대 쓰지 않는다.
  폼 섹션이 있는데 값이 잘못된 Issue는 자유형으로 우회하지 않고 거절한다.
- 숫자 user.id 기준 1계정당 최대 2개, 운영자 고정 10개와 (service, code) 중복 금지,
  커뮤니티 전체 최대 50개(created_at 빠른 순 선착순).
- 공식 URL은 서버가 직접 조립한다:
    pickle  https://pickle.com/i/{code}
    bird    https://bird.naver.com/invite/{code}
    keyring https://keyringapp.ai/invite?i={code}
    muse    https://muse.ai/join
- 직렬로(sleep 2초) 리디렉션 호스트 검증과 상태 확인을 하고, 403/429/타임아웃/리디렉션 이탈은 unknown.
- expires_at = created_at + 24h (UTC) 고정 — 수정·재개·재검증으로 만료를 연장하지 않는다.
- 출력 data/community.json 에는 정제된 공개 필드만 넣는다(원문·작성자 정보·메모 없음).
- GitHub API 장애 시 이전 data/community.json 에서 만료 전 항목만 유지하는 graceful fallback(종료 코드 0).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "community.json"
STATUS_PATH = ROOT / "data" / "status.json"

REPO_DEFAULT = "eptm0498/pickle-muse-hub"
UA = "Mozilla/5.0 (compatible; invite-hub-community-check/1.0)"
TTL_HOURS = 24
MAX_ENTRIES = 50
PER_ACCOUNT_MAX = 2
BODY_LIMIT = 4000
TITLE_LIMIT = 300
SLEEP_SECONDS = 2.0
TIMEOUT = 15
MAX_READ_BYTES = 512 * 1024

SERVICES = ("pickle", "muse", "bird", "keyring")
SERVICE_LABELS = {
    "pickle": "커뮤니티 피클 코드",
    "muse": "커뮤니티 뮤즈 코드",
    "bird": "커뮤니티 버드 코드",
    "keyring": "커뮤니티 키링 코드",
}
OFFICIAL_HOSTS = {
    "pickle": "pickle.com",
    "muse": "muse.ai",
    "bird": "bird.naver.com",
    "keyring": "keyringapp.ai",
}
VERIFICATION_METHODS = {
    "pickle": "invite_page_accepting",
    "muse": "join_page_reachable",
    "bird": "bird_invite_api_usable",
    "keyring": "invite_page_reachable",
}
VALID_STATUSES = ("open", "closed", "page_ok", "page_error", "listed", "unknown")
# service 별 코드는 ASCII 전체 일치만 허용(부분 추출 없음).
CODE_PATTERNS = {
    "pickle": re.compile(r"^[A-Za-z0-9]{4,24}$"),
    "muse": re.compile(r"^[A-Za-z0-9]{4,24}$"),
    "keyring": re.compile(r"^[A-Za-z0-9]{4,24}$"),
    "bird": re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{3,31}$"),
}
# ---------------------------------------------------------------------------
# 자유형(비템플릿) 보수 파싱 규칙
# ---------------------------------------------------------------------------
# 서비스 키워드: 라틴 단어 경계 + 한국어 표기. 2종 이상/0종이면 모호하므로 거절한다.
SERVICE_KEYWORD_PATTERNS = {
    "pickle": re.compile(r"(?<![A-Za-z0-9])pickle(?![A-Za-z0-9])|피클", re.I),
    "muse": re.compile(r"(?<![A-Za-z0-9])muse(?![A-Za-z0-9])|뮤즈", re.I),
    "bird": re.compile(r"(?<![A-Za-z0-9])bird(?![A-Za-z0-9])|버드", re.I),
    "keyring": re.compile(r"(?<![A-Za-z0-9])keyring(?:app)?(?![A-Za-z0-9])|키링", re.I),
}
# 코드 라벨(한국어·영어·중국어·일본어). 라벨 바로 뒤 같은 줄·비영숫자 12자 이내에 있는 코드만 읽는다.
CODE_LABEL_ALT = "|".join(
    sorted(
        (
            "초대 코드", "초대코드", "추천 코드", "추천코드", "초대 링크", "초대링크",
            "invite code", "invitation code", "referral code", "invite link", "invite",
            "邀请码", "邀請碼", "邀请碼", "推薦碼", "推荐码", "邀请代码", "邀請代碼", "兌換碼", "兑换码",
            "招待コード", "紹介コード", "コード",
            "code", "코드", "码", "碼",
        ),
        key=len,
        reverse=True,
    )
)
# 자유형에서만 쓰는 서비스별 엄격 코드 패턴(대문자 영숫자·서비스 접두 규칙). 폼 입력보다 넓히지 않는다.
FREEFORM_LABELED_CODE = {
    "pickle": r"[A-Z0-9]{8,16}",
    "muse": r"[A-Z0-9]{6}",
    "bird": r"BIRD-[A-Z0-9]{4,16}",
    "keyring": r"[A-Z0-9]{6,12}",
}
# 공식 URL 경로에 코드가 실려 오는 서비스(뮤즈는 코드별 URL 이 없어 라벨만 쓴다).
# 여기서 뽑은 코드도 원문 URL 은 버리고 build_url() 로 공식 URL 을 다시 조립한다.
FREEFORM_URL_CODE = {
    "pickle": re.compile(
        r"(?<![A-Za-z0-9./@-])(?:https?://)?(?:www\.)?pickle\.com/i/(?P<code>[A-Za-z0-9]{4,24})(?![A-Za-z0-9])"
    ),
    "bird": re.compile(
        r"(?<![A-Za-z0-9./@-])(?:https?://)?bird\.naver\.com/invite/(?P<code>[A-Za-z0-9][A-Za-z0-9-]{3,31})(?![A-Za-z0-9-])"
    ),
    "keyring": re.compile(
        r"(?<![A-Za-z0-9./@-])(?:https?://)?(?:www\.)?keyringapp\.ai/invite\?i=(?P<code>[A-Za-z0-9]{4,24})(?![A-Za-z0-9])"
    ),
}
FREEFORM_LABELED_PATTERNS = {
    service: re.compile(
        r"(?i:" + CODE_LABEL_ALT + r")"
        r"[^\nA-Za-z0-9]{0,12}?"
        r"(?<![A-Za-z0-9])(?P<code>" + code_re + r")(?![A-Za-z0-9-])"
    )
    for service, code_re in FREEFORM_LABELED_CODE.items()
}
# 본문·제목 어디서든 같은 서비스의 엄격 코드 패턴과 똑같이 생긴 토큰(라벨 글자 내부 제외).
# 라벨에 붙은 코드 하나라도 다른 토큰이 또 있으면 다중 코드로 보고 거절한다.
FREEFORM_TOKEN_PATTERNS = {
    service: re.compile(r"(?<![A-Za-z0-9])(?P<code>" + code_re + r")(?![A-Za-z0-9-])")
    for service, code_re in FREEFORM_LABELED_CODE.items()
}
CODE_LABEL_RE = re.compile(r"(?i:" + CODE_LABEL_ALT + r")")

COMMUNITY_NOTICE = (
    "비공식 나눔 허브입니다. 열람·복사는 무료이며 로그인·비밀번호·인증번호·결제를 요구하지 않습니다. "
    "커뮤니티 등록에는 GitHub 로그인이 필요하며 작성자 계정과 Issue 내용은 공개됩니다. "
    "24시간은 허브 노출 기한입니다."
)
SUBMIT_URL = "https://github.com/eptm0498/pickle-muse-hub/issues/new?template=submit-invite.yml"
API_URL = "https://eptm0498.github.io/pickle-muse-hub/api/v1/community.json"
EXPIRES_RULE = "expires_at = created_at + 24h (UTC). 수정·재개·재검증으로 만료를 연장하지 않습니다."
FILTER_HINT = "items.filter(x => Date.parse(x.expires_at) > Date.now())"

# 운영자 고정 10개 — data/status.json 을 못 읽어도 이 기본값은 항상 중복 제외한다.
OPERATOR_DEFAULTS = {
    ("pickle", "6YGG9CQRK5BB"),
    ("pickle", "T5WH68BXHB4V"),
    ("pickle", "VVN9DTWKS32F"),
    ("muse", "OOCCS3"),
    ("muse", "OMCAIU"),
    ("muse", "N8PG7E"),
    ("bird", "BIRD-JMCYVJDX"),
    ("keyring", "A3B5ZTA9"),
    ("keyring", "P2FW9DYP"),
    ("keyring", "QEPZMKMN"),
}


# ---------------------------------------------------------------------------
# 시간 도우미 (UTC 기준 비교/저장, 만료는 정각부터 차단)
# ---------------------------------------------------------------------------
def parse_iso(value) -> datetime | None:
    if not value or not isinstance(value, str):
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


def to_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def expires_for(created_at: datetime) -> datetime:
    """만료 시각은 항상 created_at + 24h 로만 계산한다(연장 불가)."""
    return created_at + timedelta(hours=TTL_HOURS)


def is_expired(now: datetime, expires_at) -> bool:
    """now >= expires_at 이면 만료(정각 차단). 잘못된 값은 안전하게 만료로 본다."""
    exp = parse_iso(expires_at)
    if exp is None:
        return True
    return now >= exp


# ---------------------------------------------------------------------------
# Issue Form 파싱 · URL 조립 · 운영자 코드
# ---------------------------------------------------------------------------
def parse_issue_form(body) -> tuple[str, str] | None:
    """`### service` / `### code` 섹션만 읽고 enum + ASCII 코드 전체 일치만 돌려준다."""
    if not isinstance(body, str) or not body.strip():
        return None
    text = body[:BODY_LIMIT].replace("\r\n", "\n").replace("\r", "\n")
    sections: dict[str, list[str]] = {}
    current: str | None = None
    buf: list[str] = []
    for line in text.split("\n"):
        m = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", line)
        if m:
            if current is not None:
                sections.setdefault(current, []).append("\n".join(buf))
            current = m.group(1).strip().lower()
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections.setdefault(current, []).append("\n".join(buf))

    svc_blocks = sections.get("service") or []
    code_blocks = sections.get("code") or []
    if len(svc_blocks) != 1 or len(code_blocks) != 1:
        return None
    svc_raw = svc_blocks[0].strip()
    if not re.fullmatch(r"(pickle|muse|bird|keyring)", svc_raw, re.I):
        return None
    service = svc_raw.lower()
    code_raw = code_blocks[0].strip()
    if "\n" in code_raw or "\r" in code_raw:
        return None
    pattern = CODE_PATTERNS.get(service)
    if pattern is None or not pattern.fullmatch(code_raw):
        return None
    return service, code_raw


def _has_form_sections(body) -> bool:
    """Issue Form 의 `service`/`code` 섹션 헤더가 하나라도 있으면 폼 제출로 본다."""
    if not isinstance(body, str) or not body.strip():
        return False
    text = unicodedata.normalize("NFKC", body[:BODY_LIMIT]).replace("\r\n", "\n").replace("\r", "\n")
    for line in text.split("\n"):
        m = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", line)
        if m and m.group(1).strip().lower() in ("service", "code"):
            return True
    return False


def parse_free_form(title, body) -> tuple[str, str] | None:
    """Issue Form 양식이 없는 자유형 글에서 서비스 1종·코드 1개가 모호함 없이 확정될 때만 허용.

    - 제목(300자)·본문(4000자)을 NFKC 정규화한 뒤 서비스 키워드가 정확히 1종일 때만 진행.
    - 코드 후보는 (a) 공식 URL 경로 또는 (b) 코드 라벨 바로 뒤 같은 줄의 엄격한 대문자 토큰에서만 뽑는다.
    - 서로 다른 코드 후보가 2개 이상이거나 본문·제목 다른 곳에 같은 패턴의 토큰이 더 있으면 거절.
      출력에는 service enum 과 CODE_PATTERNS 전체 일치를 통과한 ASCII 코드만 넘긴다
      (원문·URL·제목·메모는 절대 넘기지 않는다).
    """
    if body is not None and not isinstance(body, str):
        return None
    if title is not None and not isinstance(title, str):
        return None
    title_text = (title or "")[:TITLE_LIMIT]
    body_text = (body or "")[:BODY_LIMIT]
    text = unicodedata.normalize("NFKC", title_text + "\n" + body_text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return None

    detected = [svc for svc in SERVICES if SERVICE_KEYWORD_PATTERNS[svc].search(text)]
    if len(detected) != 1:
        return None  # 서비스 키워드가 없거나 2종 이상이면 모호 → 거절
    service = detected[0]

    candidates: set[str] = set()
    url_pattern = FREEFORM_URL_CODE.get(service)
    if url_pattern is not None:
        for m in url_pattern.finditer(text):
            candidates.add(m.group("code"))
    for m in FREEFORM_LABELED_PATTERNS[service].finditer(text):
        candidates.add(m.group("code"))
    if len(candidates) != 1:
        return None  # 라벨·공식 URL에 붙은 코드 후보 0개 또는 2개 이상 → 거절
    code = next(iter(candidates))

    # 같은 서비스 코드 모양의 토큰이 본문·제목 다른 곳에 하나라도 더 있으면 다중 코드로 거절.
    label_spans = [(m.start(), m.end()) for m in CODE_LABEL_RE.finditer(text)]
    extra = set()
    for m in FREEFORM_TOKEN_PATTERNS[service].finditer(text):
        if any(m.start() < e and m.end() > s for s, e in label_spans):
            continue  # "INVITE" 같은 라벨 글자 자체는 코드 후보가 아니다
        extra.add(m.group("code"))
    if extra - candidates:
        return None

    pattern = CODE_PATTERNS.get(service)
    if pattern is None or not pattern.fullmatch(code):
        return None
    return service, code


def parse_issue_submission(title, body) -> tuple[str, str] | None:
    """폼 양식(`### service`/`### code`)을 우선 파싱하고, 폼 섹션이 전혀 없는 자유형만 보수적으로 파싱한다.

    폼 섹션이 있는데 값이 잘못된 Issue 는 자유형 파서로 우회하지 않고 거절한다.
    """
    form = parse_issue_form(body)
    if form is not None:
        return form
    if _has_form_sections(body):
        return None
    return parse_free_form(title, body)


def build_url(service: str, code: str) -> str:
    """공식 URL을 서버측에서 직접 조립한다(사용자가 준 URL은 쓰지 않는다)."""
    if service == "pickle":
        return f"https://pickle.com/i/{code}"
    if service == "bird":
        return f"https://bird.naver.com/invite/{code}"
    if service == "keyring":
        return f"https://keyringapp.ai/invite?i={code}"
    if service == "muse":
        return "https://muse.ai/join"
    return ""


def load_operator_codes(status_path: Path | str = STATUS_PATH) -> set[tuple[str, str]]:
    codes = set(OPERATOR_DEFAULTS)
    try:
        data = json.loads(Path(status_path).read_text(encoding="utf-8"))
    except Exception:
        return codes
    if not isinstance(data, dict):
        return codes
    p = data.get("pickle") if isinstance(data.get("pickle"), dict) else {}
    for c in (p.get("candidates") if isinstance(p.get("candidates"), list) else []) + ([p] if p.get("code") else []):
        if isinstance(c, dict) and c.get("code"):
            codes.add(("pickle", str(c["code"]).upper()))
    m = data.get("muse") if isinstance(data.get("muse"), dict) else {}
    for x in (m.get("links") if isinstance(m.get("links"), list) else []) + ([m] if m.get("code") else []):
        if isinstance(x, dict) and x.get("code"):
            codes.add(("muse", str(x["code"]).upper()))
    b = data.get("bird") if isinstance(data.get("bird"), dict) else {}
    if b.get("code"):
        codes.add(("bird", str(b["code"]).upper()))
    klist = data.get("keyring_links") if isinstance(data.get("keyring_links"), list) else []
    if isinstance(data.get("keyring"), dict):
        klist = klist + [data["keyring"]]
    for x in klist:
        if isinstance(x, dict) and x.get("code"):
            codes.add(("keyring", str(x["code"]).upper()))
    return codes


# ---------------------------------------------------------------------------
# 선별: 최근 24시간 · 열린 Issue · PR 제외 · 계정당 2개 · 운영자 중복 금지 · 최대 50개
# ---------------------------------------------------------------------------
def select_entries(issues, now: datetime, operator_codes=None):
    operator_codes = operator_codes if operator_codes is not None else load_operator_codes()
    stats = {
        "issues_seen": 0,
        "pr_excluded": 0,
        "closed_excluded": 0,
        "expired_excluded": 0,
        "rejected_invalid": 0,
        "rejected_operator_duplicate": 0,
        "rejected_duplicate": 0,
        "rejected_account_limit": 0,
        "rejected_cap": 0,
        "accepted": 0,
    }
    if not isinstance(issues, list):
        issues = []
    stats["issues_seen"] = len(issues)

    candidates: list[dict] = []
    for idx, issue in enumerate(issues):
        if not isinstance(issue, dict):
            stats["rejected_invalid"] += 1
            continue
        # PR 제외 (제목은 자유형 파서의 키워드·코드 추출에만 쓰고 원문은 출력하지 않는다)
        if "pull_request" in issue:
            stats["pr_excluded"] += 1
            continue
        created = parse_iso(issue.get("created_at"))
        if created is None or created > now:
            stats["rejected_invalid"] += 1
            continue
        expires = expires_for(created)
        if now >= expires:  # 정각 포함 만료 차단
            stats["expired_excluded"] += 1
            continue
        if str(issue.get("state", "")).lower() != "open":
            stats["closed_excluded"] += 1
            continue
        user = issue.get("user") if isinstance(issue.get("user"), dict) else {}
        uid = user.get("id")
        if not isinstance(uid, int) or isinstance(uid, bool):
            stats["rejected_invalid"] += 1
            continue
        parsed = parse_issue_submission(issue.get("title"), issue.get("body"))
        if parsed is None:
            stats["rejected_invalid"] += 1
            continue
        service, code = parsed
        number = issue.get("number") if isinstance(issue.get("number"), int) else idx
        candidates.append(
            {
                "created_dt": created,
                "created_at": to_z(created),
                "expires_dt": expires,
                "expires_at": to_z(expires),
                "service": service,
                "code": code,
                "user_id": uid,
                "number": number,
                "idx": idx,
            }
        )

    # 선착순: created_at 이른 순 → issue number 순
    candidates.sort(key=lambda x: (x["created_dt"], x["number"], x["idx"]))

    accepted: list[dict] = []
    seen: set[tuple[str, str]] = set()
    per_user: dict[int, int] = {}
    for c in candidates:
        key = (c["service"], c["code"].upper())
        if key in operator_codes:
            stats["rejected_operator_duplicate"] += 1
            continue
        if key in seen:
            stats["rejected_duplicate"] += 1
            continue
        if per_user.get(c["user_id"], 0) >= PER_ACCOUNT_MAX:
            stats["rejected_account_limit"] += 1
            continue
        if len(accepted) >= MAX_ENTRIES:
            stats["rejected_cap"] += 1
            continue
        seen.add(key)
        per_user[c["user_id"]] = per_user.get(c["user_id"], 0) + 1
        accepted.append(c)

    stats["accepted"] = len(accepted)
    return accepted, stats


# ---------------------------------------------------------------------------
# 검증 (직렬, 리디렉션 검증, 403/429/타임아웃 unknown)
# ---------------------------------------------------------------------------
def http_fetch(url: str, accept: str = "text/html,application/xhtml+xml") -> tuple[int, str, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": accept,
            "Accept-Language": "ko,en;q=0.8",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
        status = int(res.status)
        final_url = res.geturl()
        raw = res.read(MAX_READ_BYTES)
        text = raw.decode("utf-8", "replace")
    return status, final_url, text


def _no_network_fetch(url: str, accept: str = ""):
    raise TimeoutError("network disabled")


def _host_ok(service: str, final_url: str) -> bool:
    host = (urlparse(final_url or "").hostname or "").lower()
    allowed = OFFICIAL_HOSTS.get(service, "")
    return bool(allowed) and (host == allowed or host.endswith("." + allowed))


def parse_pickle_accepting(html: str) -> bool | None:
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


def verify_entry(entry: dict, fetcher=http_fetch, sleep_seconds: float = SLEEP_SECONDS, sleep_fn=time.sleep) -> dict:
    service = entry["service"]
    code = entry["code"]
    method = VERIFICATION_METHODS[service]
    target = build_url(service, code)
    accept = "text/html,application/xhtml+xml"
    if service == "bird":
        target = f"https://bird.naver.com/api/invites/v1/{code}"
        accept = "application/json"
    result = {
        "accepting": None,
        "http_status": None,
        "status": "unknown",
        "verification_method": method,
        "verified_at": None,
    }
    try:
        status, final_url, text = fetcher(target, accept)
    except urllib.error.HTTPError as exc:
        result["http_status"] = int(exc.code) if isinstance(exc.code, int) else None
        return result
    except Exception:
        return result

    if isinstance(status, int):
        result["http_status"] = status
    # 403/429/타임아웃/비정상 상태는 unknown
    if not isinstance(status, int) or status in (403, 429) or status < 200 or status >= 400:
        return result
    # 리디렉션 검증: 최종 호스트가 공식 도메인이 아니면 unknown
    if not _host_ok(service, final_url):
        return result

    if service == "pickle":
        accepting = parse_pickle_accepting(text)
        if isinstance(accepting, bool):
            result["accepting"] = accepting
            result["status"] = "open" if accepting else "closed"
            result["verified_at"] = entry.get("checked_at")
    elif service == "bird":
        try:
            data = json.loads(text)
        except Exception:
            data = None
        usable = data.get("usable") if isinstance(data, dict) else None
        if isinstance(usable, bool):
            result["accepting"] = usable
            result["status"] = "open" if usable else "closed"
            result["verified_at"] = entry.get("checked_at")
    elif service == "keyring":
        page_ok = (status == 200) and ("키링 초대장이" in text) and ("시작하기" in text)
        result["status"] = "page_ok" if page_ok else "page_error"
        if page_ok:
            result["verified_at"] = entry.get("checked_at")
    elif service == "muse":
        reachable = status == 200
        result["status"] = "listed" if reachable else "unknown"
        if reachable:
            result["verified_at"] = entry.get("checked_at")
    return result


# ---------------------------------------------------------------------------
# GitHub Issues 수집
# ---------------------------------------------------------------------------
def fetch_issues(repo: str = REPO_DEFAULT, token: str | None = None, max_pages: int = 3) -> list[dict]:
    issues: list[dict] = []
    headers_base = {
        "User-Agent": UA,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers_base["Authorization"] = f"Bearer {token}"
    for page in range(1, max_pages + 1):
        url = (
            f"https://api.github.com/repos/{repo}/issues"
            f"?state=all&sort=created&direction=desc&per_page=100&page={page}"
        )
        req = urllib.request.Request(url, headers=headers_base)
        with urllib.request.urlopen(req, timeout=20) as res:
            data = json.loads(res.read().decode("utf-8", "replace"))
        if not isinstance(data, list):
            raise ValueError("unexpected GitHub issues response")
        issues.extend(data)
        if len(data) < 100:
            break
    return issues


# ---------------------------------------------------------------------------
# 출력 정리
# ---------------------------------------------------------------------------
def _canonical_status(service: str, status) -> str:
    if status in VALID_STATUSES:
        return status
    return "unknown"


def _sanitize_item(raw: dict, now: datetime) -> dict | None:
    """이전 데이터/외부 입력에서 공개 필드만 다시 뽑아 만료를 재계산한다(연장 불가)."""
    if not isinstance(raw, dict):
        return None
    service = raw.get("service")
    code = raw.get("code")
    if service not in SERVICES or not isinstance(code, str):
        return None
    pattern = CODE_PATTERNS[service]
    if not pattern.fullmatch(code):
        return None
    created = parse_iso(raw.get("created_at"))
    if created is None:
        return None
    expires = expires_for(created)
    if is_expired(now, to_z(expires)):
        return None
    accepting = raw.get("accepting")
    if not isinstance(accepting, bool):
        accepting = None
    http_status = raw.get("http_status")
    if not isinstance(http_status, int) or isinstance(http_status, bool):
        http_status = None
    checked_at = parse_iso(raw.get("checked_at"))
    verified_at = parse_iso(raw.get("verified_at"))
    method = raw.get("verification_method")
    if method not in VERIFICATION_METHODS.values():
        method = VERIFICATION_METHODS[service]
    raw_id = raw.get("id")
    item_id = raw_id if isinstance(raw_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", raw_id) else f"community-{code[:12]}"
    return {
        "id": item_id,
        "service": service,
        "label": SERVICE_LABELS[service],
        "code": code,
        "url": build_url(service, code),
        "created_at": to_z(created),
        "expires_at": to_z(expires),
        "checked_at": to_z(checked_at) if checked_at else None,
        "verified_at": to_z(verified_at) if verified_at else None,
        "verification_method": method,
        "accepting": accepting,
        "http_status": http_status,
        "status": _canonical_status(service, raw.get("status")),
        "source_type": "community",
        "is_operator_pinned": False,
        "ttl_hours": TTL_HOURS,
    }


def _sanitize_checks(checks) -> list[dict]:
    out: list[dict] = []
    if not isinstance(checks, list):
        return out
    keys = ("open", "page_ok", "unverified", "closed_excluded")
    for c in checks:
        if not isinstance(c, dict):
            continue
        ts = parse_iso(c.get("checked_at"))
        if ts is None:
            continue
        entry = {"checked_at": to_z(ts)}
        for k in keys:
            v = c.get(k)
            entry[k] = v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
        out.append(entry)
    return out[-3:]


def base_document(now: datetime) -> dict:
    return {
        "schema_version": "1.0",
        "updated_at": to_z(now),
        "checked_at": to_z(now),
        "ttl_hours": TTL_HOURS,
        "expires_rule": EXPIRES_RULE,
        "source_type": "community",
        "is_operator_pinned": False,
        "max_entries": MAX_ENTRIES,
        "per_account_max": PER_ACCOUNT_MAX,
        "safety_notice": COMMUNITY_NOTICE,
        "submit_url": SUBMIT_URL,
        "api_url": API_URL,
        "filter_hint": FILTER_HINT,
    }


def build_document(
    issues,
    now: datetime,
    fetcher=http_fetch,
    sleep_seconds: float = SLEEP_SECONDS,
    operator_codes=None,
    sleep_fn=time.sleep,
    prev: dict | None = None,
    verify: bool = True,
) -> dict:
    accepted, stats = select_entries(issues, now, operator_codes)
    items: list[dict] = []
    for i, c in enumerate(accepted):
        c["checked_at"] = to_z(now)
        if i > 0 and sleep_seconds and sleep_seconds > 0:
            sleep_fn(sleep_seconds)
        if verify:
            ver = verify_entry(c, fetcher, sleep_seconds, sleep_fn)
        else:
            ver = {
                "accepting": None,
                "http_status": None,
                "status": "unknown",
                "verification_method": VERIFICATION_METHODS[c["service"]],
                "verified_at": None,
            }
        items.append(
            {
                "id": f"community-{c['number']}",
                "service": c["service"],
                "label": SERVICE_LABELS[c["service"]],
                "code": c["code"],
                "url": build_url(c["service"], c["code"]),
                "created_at": c["created_at"],
                "expires_at": c["expires_at"],
                "checked_at": c["checked_at"],
                "verified_at": ver.get("verified_at"),
                "verification_method": ver.get("verification_method"),
                "accepting": ver.get("accepting"),
                "http_status": ver.get("http_status"),
                "status": ver.get("status", "unknown"),
                "source_type": "community",
                "is_operator_pinned": False,
                "ttl_hours": TTL_HOURS,
            }
        )

    open_n = sum(1 for x in items if x["status"] == "open")
    page_ok_n = sum(1 for x in items if x["status"] == "page_ok")
    closed_n = sum(1 for x in items if x["status"] == "closed")
    unverified_n = max(0, len(items) - open_n - page_ok_n - closed_n)
    check = {
        "checked_at": to_z(now),
        "open": open_n,
        "page_ok": page_ok_n,
        "unverified": unverified_n,
        "closed_excluded": stats["closed_excluded"],
    }
    prev_checks = _sanitize_checks(prev.get("recent_checks")) if isinstance(prev, dict) else []
    recent = (prev_checks + [check])[-3:]

    doc = base_document(now)
    doc.update(
        {
            "items": items,
            "recent_checks": recent,
            "stats": stats,
            "api_status": "ok",
        }
    )
    return doc


def fallback_document(prev: dict | None, now: datetime) -> dict:
    """API 장애 시: 이전 data/community.json 에서 만료 전 항목만 유지(만료 연장 없음)."""
    doc = base_document(now)
    prev = prev if isinstance(prev, dict) else {}
    items: list[dict] = []
    raw_items = prev.get("items") if isinstance(prev.get("items"), list) else []
    for raw in raw_items:
        clean = _sanitize_item(raw, now)
        if clean is not None:
            items.append(clean)
    items = items[:MAX_ENTRIES]
    doc.update(
        {
            "items": items,
            "recent_checks": _sanitize_checks(prev.get("recent_checks")),
            "stats": prev.get("stats") if isinstance(prev.get("stats"), dict) else {},
            "api_status": "fallback_error",
        }
    )
    return doc


def load_prev(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".community-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="24시간 TTL 커뮤니티 나눔 풀 수집·검증")
    ap.add_argument("--issues-file", help="모의 GitHub Issue 배열 JSON 파일(테스트·오프라인)")
    ap.add_argument("--now", help="기준 시각 ISO 8601 (테스트용 고정 시계)")
    ap.add_argument("--out", help="출력 경로(기본 data/community.json)")
    ap.add_argument("--repo", default=None, help="GitHub 저장소 owner/repo")
    ap.add_argument("--sleep", type=float, default=None, help="검증 요청 간 직렬 대기 초(기본 2)")
    ap.add_argument("--no-network", action="store_true", help="검증 HTTP 요청 없이 선별만 수행")
    ap.add_argument("--strict", action="store_true", help="GitHub API 장애 시 종료 코드 1")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    now = parse_iso(args.now or os.environ.get("COMMUNITY_NOW")) or datetime.now(timezone.utc).replace(microsecond=0)
    out_path = Path(args.out) if args.out else DATA_PATH
    prev = load_prev(out_path)
    issues_file = args.issues_file or os.environ.get("COMMUNITY_ISSUES_FILE")
    token = os.environ.get("GITHUB_TOKEN") or None
    repo = args.repo or os.environ.get("COMMUNITY_REPO") or REPO_DEFAULT
    strict = args.strict or os.environ.get("COMMUNITY_STRICT", "").lower() in ("1", "true", "yes")
    sleep_seconds = args.sleep if args.sleep is not None else SLEEP_SECONDS
    if sleep_seconds < 0:
        sleep_seconds = 0.0

    try:
        if issues_file:
            raw = json.loads(Path(issues_file).read_text(encoding="utf-8"))
            issues = raw.get("issues") if isinstance(raw, dict) else raw
            if not isinstance(issues, list):
                raise ValueError("issues file must contain a JSON array")
        else:
            issues = fetch_issues(repo, token)
        doc = build_document(
            issues,
            now,
            fetcher=_no_network_fetch if args.no_network else http_fetch,
            sleep_seconds=sleep_seconds,
            prev=prev,
            verify=not args.no_network,
        )
        write_json(out_path, doc)
        print(
            f"[community] items={len(doc['items'])} (open={doc['recent_checks'][-1]['open']}, "
            f"page_ok={doc['recent_checks'][-1]['page_ok']}, unverified={doc['recent_checks'][-1]['unverified']}, "
            f"closed_excluded={doc['recent_checks'][-1]['closed_excluded']}) → {out_path}"
        )
        return 0
    except Exception as exc:
        print(f"[community] 수집 실패 — 이전 데이터로 graceful fallback: {exc}", file=sys.stderr)
        doc = fallback_document(prev, now)
        write_json(out_path, doc)
        print(f"[community] fallback items={len(doc['items'])} → {out_path}")
        return 1 if strict else 0


if __name__ == "__main__":
    raise SystemExit(main())
