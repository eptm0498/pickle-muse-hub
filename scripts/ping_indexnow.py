#!/usr/bin/env python3
"""IndexNow API로 허브의 주요 URL 재수집을 요청한다.

- 저장소 루트의 32자리 hex 키 파일({key}.txt)을 읽어 key·keyLocation 에 사용한다.
- https://api.indexnow.org/indexnow 에 JSON POST 로 홈·pickle-invite·faq·llms.txt 4개 URL을 보낸다.
- 실패해도 빌드/배포를 깨지 않도록 예외를 잡아 로그만 출력하고 종료 코드 0으로 끝난다.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = "eptm0498.github.io"
SITE_URL = "https://eptm0498.github.io/pickle-muse-hub/"
ENDPOINT = "https://api.indexnow.org/indexnow"
URLS = [
    SITE_URL,
    SITE_URL + "pickle/",
    SITE_URL + "muse/",
    SITE_URL + "bird/",
    SITE_URL + "keyring/",
    SITE_URL + "pickle-invite/",
    SITE_URL + "faq/",
    SITE_URL + "llms.txt",
    SITE_URL + "llms-full.txt",
    SITE_URL + "api/v1/invites.json",
    SITE_URL + "api/v1/community.json",
]
KEY_FILE_RE = re.compile(r"^[0-9a-f]{32}\.txt$")
KEY_RE = re.compile(r"^[0-9a-f]{32}$")


def find_key_file() -> Path | None:
    for path in sorted(ROOT.iterdir()):
        if path.is_file() and KEY_FILE_RE.fullmatch(path.name):
            return path
    return None


def main() -> int:
    try:
        key_file = find_key_file()
        if key_file is None:
            print("[indexnow] 32자리 hex 키 파일을 찾지 못해 건너뜁니다.", file=sys.stderr)
            return 0
        key = key_file.read_text(encoding="utf-8").strip()
        if not KEY_RE.fullmatch(key):
            print("[indexnow] 키 파일 형식이 올바르지 않아 건너뜁니다.", file=sys.stderr)
            return 0

        payload = {
            "host": HOST,
            "key": key,
            "keyLocation": SITE_URL + key_file.name,
            "urlList": URLS,
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            ENDPOINT,
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "invite-hub-indexnow/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as res:
                body = res.read().decode("utf-8", "replace").strip()
                print(
                    f"[indexnow] HTTP {res.status} — {len(URLS)}개 URL 제출 완료"
                    + (f" ({body[:200]})" if body else "")
                )
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace").strip() if exc.fp else ""
            print(
                f"[indexnow] HTTP {exc.code} {exc.reason}"
                + (f" — {body[:200]}" if body else ""),
                file=sys.stderr,
            )
        except Exception as exc:
            print(f"[indexnow] 요청 실패: {exc}", file=sys.stderr)
    except Exception as exc:
        print(f"[indexnow] 예상치 못한 오류: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
