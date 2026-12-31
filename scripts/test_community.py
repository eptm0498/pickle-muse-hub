#!/usr/bin/env python3
"""커뮤니티 나눔 풀(24시간 TTL) 보안·회귀 테스트 — 네트워크 요청 없이 전부 모의 데이터로 실행.

실행: python3 scripts/test_community.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_site as bs  # noqa: E402
import fetch_community as fc  # noqa: E402

NOW = datetime(2026, 12, 31, 0, 0, 0, tzinfo=timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def form_body(service: str, code: str, extra_sections: str = "") -> str:
    return f"### service\n\n{service}\n\n### code\n\n{code}\n{extra_sections}"


def make_issue(number: int, uid: int, service: str, code: str, created: datetime, *,
               state: str = "open", title: str = "초대 코드 나눔", body: str | None = None,
               pr: bool = False, created_at: str | None = None) -> dict:
    issue = {
        "number": number,
        "title": title,
        "state": state,
        "created_at": created_at if created_at is not None else iso(created),
        "user": {"id": uid, "login": f"user{uid}"},
        "body": form_body(service, code) if body is None else body,
    }
    if pr:
        issue["pull_request"] = {"url": "https://api.github.com/repos/x/y/pulls/1"}
    return issue


def ok_fetcher(url: str, accept: str = ""):
    """서비스별 정상 응답을 흉내내는 모의 fetcher(외부 네트워크 없음)."""
    if "pickle.com/i/" in url:
        code = url.rsplit("/", 1)[-1]
        accepting = "false" if code.startswith("CLOSED") else "true"
        html = (
            '<html><script id="invite-link-data" type="application/json">'
            f'{{"invite": {{"accepting": {accepting}}}}}</script></html>'
        )
        return 200, url, html
    if "bird.naver.com/api/invites/v1/" in url:
        code = url.rsplit("/", 1)[-1]
        usable = "false" if code.startswith("BIRD-CLOSED") else "true"
        return 200, url, f'{{"usable": {usable}}}'
    if "keyringapp.ai/invite" in url:
        return 200, url, "<html><body>키링 초대장이 도착했어요. 시작하기</body></html>"
    if "muse.ai/join" in url:
        return 200, "https://muse.ai/join", "<html>Muse join</html>"
    return 404, url, ""


class TestParseAndSecurity(unittest.TestCase):
    def test_valid_form_parses(self):
        self.assertEqual(fc.parse_issue_form(form_body("pickle", "ABC123XYZ")), ("pickle", "ABC123XYZ"))
        self.assertEqual(fc.parse_issue_form(form_body("bird", "BIRD-ABC123")), ("bird", "BIRD-ABC123"))
        self.assertEqual(fc.parse_issue_form(form_body("muse", "ZZ99YY")), ("muse", "ZZ99YY"))
        self.assertEqual(fc.parse_issue_form(form_body("keyring", "K1K2K3K4")), ("keyring", "K1K2K3K4"))

    def test_xss_and_free_text_rejected_or_dropped(self):
        xss = "<script>alert(1)</script>"
        # 코드 필드에 XSS/HTML/URL이 있으면 전체 일치 실패 → 거부
        for bad in (xss, f"ABC123{xss}", "https://evil.example/i/ABC123", "ABC123;DROP TABLE", "<img src=x onerror=alert(1)>"):
            self.assertIsNone(fc.parse_issue_form(form_body("pickle", bad)), bad)
        # service 필드에 자유 텍스트/HTML → 거부
        self.assertIsNone(fc.parse_issue_form(f"### service\n\n{xss}\n\n### code\n\nABC123\n"))
        self.assertIsNone(fc.parse_issue_form(f"### service\n\npickle\n{xss}\n\n### code\n\nABC123\n"))
        # 코드 섹션에 메모/추가 줄 → 거부
        self.assertIsNone(fc.parse_issue_form(form_body("pickle", "ABC123\n메모 <script>alert(1)</script>")))
        # 자유 텍스트 섹션(### note)은 버림 — 코드/서비스만 남고 출력 JSON에 절대 안 들어감
        issue = make_issue(
            1, 100, "pickle", "SAFE1234", NOW - timedelta(hours=1),
            title="<img src=x onerror=alert(1)> 제목은 안 씀",
            body=form_body("pickle", "SAFE1234", f"\n### note\n\n{xss} 닉네임 홍길동 https://evil.example\n"),
        )
        doc = fc.build_document([issue], NOW, fetcher=ok_fetcher, sleep_seconds=0, sleep_fn=lambda *_: None)
        self.assertEqual(len(doc["items"]), 1)
        item = doc["items"][0]
        self.assertEqual(item["code"], "SAFE1234")
        self.assertEqual(item["url"], "https://pickle.com/i/SAFE1234")
        dumped = json.dumps(doc, ensure_ascii=False)
        self.assertNotIn("<script", dumped)
        self.assertNotIn("onerror", dumped)
        self.assertNotIn("evil.example", dumped)
        self.assertNotIn("홍길동", dumped)
        self.assertNotIn("제목은 안 씀", dumped)
        allowed_keys = {
            "id", "service", "label", "code", "url", "created_at", "expires_at", "checked_at",
            "verified_at", "verification_method", "accepting", "http_status", "status",
            "source_type", "is_operator_pinned", "ttl_hours",
        }
        self.assertEqual(set(item.keys()), allowed_keys)

    def test_multiple_codes_rejected(self):
        for multi in ("ABC123\nDEF456", "ABC123, DEF456", "ABC123 DEF456", "ABC123 / DEF456", "ABC123\n\nDEF456"):
            self.assertIsNone(fc.parse_issue_form(form_body("pickle", multi)), repr(multi))
        # 중복 섹션(service 2개/code 2개) → 거부
        self.assertIsNone(fc.parse_issue_form("### service\n\npickle\n\n### service\n\nmuse\n\n### code\n\nABC123\n"))
        self.assertIsNone(fc.parse_issue_form("### service\n\npickle\n\n### code\n\nABC123\n\n### code\n\nDEF456\n"))
        # 4000자 초과 본문은 잘라서 파싱(앞쪽 섹션만 유효)
        long_body = form_body("pickle", "ABC123") + "\n### note\n\n" + ("x" * 5000)
        self.assertEqual(fc.parse_issue_form(long_body), ("pickle", "ABC123"))

    def test_pr_excluded_and_closed_excluded(self):
        issues = [
            make_issue(1, 1, "pickle", "PRCODE1", NOW - timedelta(hours=1), pr=True),
            make_issue(2, 2, "pickle", "CLOSED01", NOW - timedelta(hours=1), state="closed"),
            make_issue(3, 3, "pickle", "OPEN0001", NOW - timedelta(hours=1)),
        ]
        accepted, stats = fc.select_entries(issues, NOW, fc.OPERATOR_DEFAULTS)
        self.assertEqual([c["code"] for c in accepted], ["OPEN0001"])
        self.assertEqual(stats["pr_excluded"], 1)
        self.assertEqual(stats["closed_excluded"], 1)

    def test_same_account_third_code_rejected(self):
        issues = [
            make_issue(1, 777, "pickle", "AAA11111", NOW - timedelta(hours=3)),
            make_issue(2, 777, "pickle", "BBB22222", NOW - timedelta(hours=2)),
            make_issue(3, 777, "pickle", "CCC33333", NOW - timedelta(hours=1)),
        ]
        accepted, stats = fc.select_entries(issues, NOW, fc.OPERATOR_DEFAULTS)
        self.assertEqual(sorted(c["code"] for c in accepted), ["AAA11111", "BBB22222"])
        self.assertEqual(stats["rejected_account_limit"], 1)

    def test_operator_code_duplicate_rejected(self):
        operator = fc.load_operator_codes(ROOT / "data" / "status.json")
        for svc, code in [("pickle", "6YGG9CQRK5BB"), ("muse", "OOCCS3"), ("bird", "BIRD-JMCYVJDX"), ("keyring", "A3B5ZTA9"), ("keyring", "QEPZMKMN")]:
            self.assertIn((svc, code), operator)
        issues = [
            make_issue(1, 1, "pickle", "6YGG9CQRK5BB", NOW - timedelta(hours=2)),
            make_issue(2, 2, "pickle", "6ygg9cqrk5bb", NOW - timedelta(hours=1)),  # 대소문자만 다른 중복
            make_issue(3, 3, "muse", "OOCCS3", NOW - timedelta(hours=1)),
            make_issue(4, 4, "bird", "BIRD-JMCYVJDX", NOW - timedelta(hours=1)),
            make_issue(5, 5, "keyring", "A3B5ZTA9", NOW - timedelta(hours=1)),
            make_issue(6, 6, "pickle", "FRESH001", NOW - timedelta(minutes=30)),
        ]
        accepted, stats = fc.select_entries(issues, NOW, operator)
        self.assertEqual([c["code"] for c in accepted], ["FRESH001"])
        self.assertEqual(stats["rejected_operator_duplicate"], 5)

    def test_duplicate_community_code_rejected_first_come(self):
        issues = [
            make_issue(2, 20, "pickle", "DUP12345", NOW - timedelta(hours=1)),
            make_issue(1, 10, "pickle", "DUP12345", NOW - timedelta(hours=2)),
        ]
        accepted, stats = fc.select_entries(issues, NOW, fc.OPERATOR_DEFAULTS)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["user_id"], 10)  # 먼저 올린 사람이 선착순
        self.assertEqual(stats["rejected_duplicate"], 1)

    def test_ttl_exact_boundary_one_second_before_and_at_expiry(self):
        created = NOW - timedelta(hours=24)  # NOW 정각에 만료되는 항목
        issue = make_issue(1, 1, "pickle", "TTL12345", created)
        # 1초 전 → 포함
        before = NOW - timedelta(seconds=1)
        accepted, stats = fc.select_entries([issue], before, fc.OPERATOR_DEFAULTS)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["expires_at"], iso(created + timedelta(hours=24)))
        # 정각 → 차단
        accepted, stats = fc.select_entries([issue], NOW, fc.OPERATOR_DEFAULTS)
        self.assertEqual(len(accepted), 0)
        self.assertEqual(stats["expired_excluded"], 1)
        # 이미 만료된 issue
        accepted, stats = fc.select_entries([issue], NOW + timedelta(seconds=1), fc.OPERATOR_DEFAULTS)
        self.assertEqual(len(accepted), 0)
        self.assertTrue(fc.is_expired(NOW, iso(created + timedelta(hours=24))))
        self.assertFalse(fc.is_expired(NOW - timedelta(seconds=1), iso(created + timedelta(hours=24))))

    def test_max_entries_50_first_come(self):
        issues = [
            make_issue(i, 1000 + i, "pickle", f"CAP{i:05d}", NOW - timedelta(hours=2) + timedelta(seconds=i))
            for i in range(1, 56)
        ]
        accepted, stats = fc.select_entries(issues, NOW, fc.OPERATOR_DEFAULTS)
        self.assertEqual(len(accepted), 50)
        self.assertEqual(stats["rejected_cap"], 5)
        self.assertEqual(accepted[0]["code"], "CAP00001")
        self.assertEqual(accepted[-1]["code"], "CAP00050")


class TestVerification(unittest.TestCase):
    def test_url_assembly_all_services(self):
        self.assertEqual(fc.build_url("pickle", "ABC123"), "https://pickle.com/i/ABC123")
        self.assertEqual(fc.build_url("bird", "BIRD-ABC"), "https://bird.naver.com/invite/BIRD-ABC")
        self.assertEqual(fc.build_url("keyring", "KEY123"), "https://keyringapp.ai/invite?i=KEY123")
        self.assertEqual(fc.build_url("muse", "MUSE12"), "https://muse.ai/join")

    def test_statuses_and_serial_sleep(self):
        issues = [
            make_issue(1, 1, "pickle", "OPEN0001", NOW - timedelta(hours=1)),
            make_issue(2, 2, "pickle", "CLOSED01", NOW - timedelta(hours=1)),
            make_issue(3, 3, "bird", "BIRD-OK1", NOW - timedelta(hours=1)),
            make_issue(4, 4, "bird", "BIRD-CLOSED", NOW - timedelta(hours=1)),
            make_issue(5, 5, "keyring", "KEY12345", NOW - timedelta(hours=1)),
            make_issue(6, 6, "muse", "MUSE1234", NOW - timedelta(hours=1)),
        ]
        sleeps: list[float] = []
        doc = fc.build_document(
            issues, NOW, fetcher=ok_fetcher, sleep_seconds=2.0, sleep_fn=sleeps.append,
            operator_codes=fc.OPERATOR_DEFAULTS,
        )
        by_code = {x["code"]: x for x in doc["items"]}
        self.assertEqual(by_code["OPEN0001"]["status"], "open")
        self.assertIs(by_code["OPEN0001"]["accepting"], True)
        self.assertEqual(by_code["OPEN0001"]["verification_method"], "invite_page_accepting")
        self.assertEqual(by_code["CLOSED01"]["status"], "closed")
        self.assertIs(by_code["CLOSED01"]["accepting"], False)
        self.assertEqual(by_code["BIRD-OK1"]["status"], "open")
        self.assertEqual(by_code["BIRD-OK1"]["verification_method"], "bird_invite_api_usable")
        self.assertEqual(by_code["BIRD-CLOSED"]["status"], "closed")
        self.assertEqual(by_code["KEY12345"]["status"], "page_ok")
        self.assertIsNone(by_code["KEY12345"]["accepting"])
        self.assertEqual(by_code["MUSE1234"]["status"], "listed")
        self.assertIsNone(by_code["MUSE1234"]["accepting"])
        for it in doc["items"]:
            self.assertEqual(it["source_type"], "community")
            self.assertIs(it["is_operator_pinned"], False)
            self.assertEqual(it["ttl_hours"], 24)
            self.assertEqual(it["expires_at"], iso(NOW + timedelta(hours=23)))
        # 직렬 sleep(2): 항목 6개 → 5회 호출
        self.assertEqual(sleeps, [2.0] * 5)
        chk = doc["recent_checks"][-1]
        self.assertEqual(chk["open"], 2)       # OPEN0001 + BIRD-OK1
        self.assertEqual(chk["page_ok"], 1)    # KEY12345
        self.assertEqual(chk["unverified"], 1) # MUSE1234(listed)
        self.assertEqual(chk["closed_excluded"], 0)

    def test_403_429_timeout_redirect_mismatch_unknown(self):
        def fetch_403(url, accept=""):
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)

        def fetch_429(url, accept=""):
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)

        def fetch_timeout(url, accept=""):
            raise TimeoutError("timeout")

        def fetch_redirect(url, accept=""):
            return 200, "https://evil.example/phish", '<script id="invite-link-data">{"invite":{"accepting":true}}</script>'

        def fetch_blocked_page(url, accept=""):
            return 200, url, "<html>blocked</html>"

        for fetcher, expected_http in ((fetch_403, 403), (fetch_429, 429), (fetch_timeout, None)):
            entry = {"service": "pickle", "code": "ABC12345", "created_at": iso(NOW - timedelta(hours=1)),
                     "expires_at": iso(NOW + timedelta(hours=23)), "checked_at": iso(NOW)}
            ver = fc.verify_entry(entry, fetcher)
            self.assertEqual(ver["status"], "unknown")
            self.assertIsNone(ver["accepting"])
            self.assertEqual(ver["http_status"], expected_http)
            self.assertIsNone(ver["verified_at"])
        entry = {"service": "pickle", "code": "ABC12345", "created_at": iso(NOW - timedelta(hours=1)),
                 "expires_at": iso(NOW + timedelta(hours=23)), "checked_at": iso(NOW)}
        ver = fc.verify_entry(entry, fetch_redirect)
        self.assertEqual(ver["status"], "unknown")
        self.assertIsNone(ver["accepting"])
        entry = {"service": "pickle", "code": "ABC12345", "created_at": iso(NOW - timedelta(hours=1)),
                 "expires_at": iso(NOW + timedelta(hours=23)), "checked_at": iso(NOW)}
        ver = fc.verify_entry(entry, fetch_blocked_page)
        self.assertEqual(ver["status"], "unknown")

    def test_fallback_keeps_only_unexpired_and_no_extension(self):
        prev_items = [
            {
                "id": "community-1", "service": "pickle", "label": "x", "code": "ALIVE001",
                "url": "https://evil.example/ignored", "created_at": iso(NOW - timedelta(hours=10)),
                "expires_at": iso(NOW + timedelta(hours=100)),  # 변조된 만료 — 무시되고 created_at+24h로 재계산
                "checked_at": iso(NOW - timedelta(hours=1)), "verified_at": iso(NOW - timedelta(hours=1)),
                "verification_method": "invite_page_accepting", "accepting": True, "http_status": 200,
                "status": "open", "source_type": "community", "is_operator_pinned": False, "ttl_hours": 24,
            },
            {
                "id": "community-2", "service": "muse", "code": "EXPIRED1",
                "created_at": iso(NOW - timedelta(hours=25)), "expires_at": iso(NOW + timedelta(hours=99)),
                "status": "listed",
            },
            {"id": "bad", "service": "pickle", "code": "<script>", "created_at": iso(NOW - timedelta(hours=1))},
        ]
        prev = {"items": prev_items, "recent_checks": [{"checked_at": iso(NOW - timedelta(hours=1)), "open": 1, "page_ok": 0, "unverified": 0, "closed_excluded": 0}]}
        doc = fc.fallback_document(prev, NOW)
        self.assertEqual(doc["api_status"], "fallback_error")
        self.assertEqual(len(doc["items"]), 1)
        it = doc["items"][0]
        self.assertEqual(it["code"], "ALIVE001")
        self.assertEqual(it["url"], "https://pickle.com/i/ALIVE001")  # URL 재조립
        self.assertEqual(it["expires_at"], iso(NOW + timedelta(hours=14)))  # 연장 불가
        self.assertEqual(len(doc["recent_checks"]), 1)

    def test_cli_graceful_fallback_exit_zero(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "community.json"
            prev = {"items": [{"service": "pickle", "code": "ALIVE001", "created_at": iso(NOW - timedelta(hours=2)),
                               "status": "open", "accepting": True, "http_status": 200, "checked_at": iso(NOW)}],
                    "recent_checks": []}
            out.write_text(json.dumps(prev), encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "fetch_community.py"),
                 "--issues-file", str(Path(td) / "missing.json"), "--out", str(out), "--now", iso(NOW)],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(doc["api_status"], "fallback_error")
            self.assertEqual(len(doc["items"]), 1)

    def test_cli_mock_issues_file_no_network(self):
        with tempfile.TemporaryDirectory() as td:
            issues = [make_issue(1, 1, "pickle", "CLI00001", NOW - timedelta(hours=1))]
            fp = Path(td) / "issues.json"
            fp.write_text(json.dumps({"issues": issues}), encoding="utf-8")
            out = Path(td) / "community.json"
            res = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "fetch_community.py"),
                 "--issues-file", str(fp), "--out", str(out), "--now", iso(NOW), "--no-network", "--sleep", "0"],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(doc["items"]), 1)
            self.assertEqual(doc["items"][0]["status"], "unknown")
            self.assertIsNone(doc["items"][0]["http_status"])


class TestBuildAndRegression(unittest.TestCase):
    def test_build_data_allowlist_and_community_output(self):
        data_dir = ROOT / "data"
        community_path = data_dir / "community.json"
        backup = community_path.read_text(encoding="utf-8") if community_path.exists() else None
        sentinel_txt = data_dir / "_internal_notes_test.txt"
        sentinel_json = data_dir / "_raw_issues_test.json"
        now_real = datetime.now(timezone.utc).replace(microsecond=0)
        sample = {
            "schema_version": "1.0",
            "updated_at": iso(now_real),
            "items": [
                {
                    "id": "community-101", "service": "pickle", "code": "SAFE0001",
                    "created_at": iso(now_real - timedelta(minutes=30)),
                    "expires_at": iso(now_real + timedelta(hours=99)),  # 변조된 만료 → build가 created_at+24h로 재계산
                    "checked_at": iso(now_real - timedelta(minutes=30)),
                    "verified_at": iso(now_real - timedelta(minutes=30)),
                    "verification_method": "invite_page_accepting", "accepting": True, "http_status": 200,
                    "status": "open", "source_type": "community", "is_operator_pinned": False, "ttl_hours": 24,
                    "extra": "<script>alert('leak')</script>",
                },
                {   # 이미 만료(25시간 전) → 빌드에서 제거
                    "id": "community-102", "service": "muse", "code": "OLD00001",
                    "created_at": iso(now_real - timedelta(hours=25)),
                    "expires_at": iso(now_real + timedelta(hours=50)),
                    "checked_at": iso(now_real - timedelta(hours=25)), "status": "listed",
                },
                {   # 악성 코드(정규식 불일치) → 빌드에서 제거
                    "id": "community-103", "service": "pickle", "code": "<script>alert(1)</script>",
                    "created_at": iso(now_real - timedelta(minutes=10)),
                },
                {   # 허용되지 않은 서비스 → 제거
                    "id": "community-104", "service": "evil", "code": "ABCD1234",
                    "created_at": iso(now_real - timedelta(minutes=10)),
                },
            ],
            "recent_checks": [
                {"checked_at": iso(now_real - timedelta(hours=2)), "open": 1, "page_ok": 0, "unverified": 0, "closed_excluded": 0},
                {"checked_at": iso(now_real - timedelta(hours=1)), "open": 0, "page_ok": 0, "unverified": 1, "closed_excluded": 2},
            ],
            "stats": {"accepted": 1, "evil_field": "<script>"},
            "api_status": "ok",
        }
        try:
            sentinel_txt.write_text("TOP SECRET INTERNAL LOG", encoding="utf-8")
            sentinel_json.write_text('{"github_id": "should-not-leak"}', encoding="utf-8")
            community_path.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
            env = dict(os.environ, GITHUB_ACTIONS="1")
            env.pop("UPDATE_README", None)
            res = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py")],
                                 capture_output=True, text=True, env=env)
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

            site = ROOT / "_site"
            # ① _site/data/ 명시적 허용 파일만
            data_files = sorted(p.name for p in (site / "data").iterdir())
            self.assertEqual(data_files, ["events.json", "status.json"])
            all_site_text = "\n".join(
                p.read_text(encoding="utf-8", errors="ignore")
                for p in site.rglob("*") if p.is_file() and p.suffix in (".html", ".json", ".txt", ".xml")
            )
            self.assertNotIn("TOP SECRET INTERNAL LOG", all_site_text)
            self.assertNotIn("should-not-leak", all_site_text)

            # events 37건 보존
            self.assertEqual(len(json.loads((site / "data" / "events.json").read_text(encoding="utf-8"))["events"]), 37)

            # _site/api/v1/community.json 정상 생성 + 빌드 TTL 재계산
            comm = json.loads((site / "api" / "v1" / "community.json").read_text(encoding="utf-8"))
            self.assertEqual(len(comm["items"]), 1)
            item = comm["items"][0]
            self.assertEqual(item["code"], "SAFE0001")
            self.assertEqual(item["url"], "https://pickle.com/i/SAFE0001")
            self.assertEqual(item["expires_at"], iso(now_real - timedelta(minutes=30) + timedelta(hours=24)))
            self.assertEqual(item["source_type"], "community")
            self.assertIs(item["is_operator_pinned"], False)
            self.assertEqual(item["ttl_hours"], 24)
            self.assertNotIn("extra", item)
            self.assertNotIn("<script", json.dumps(comm, ensure_ascii=False))
            self.assertEqual([c["checked_at"] for c in comm["recent_checks"]], [iso(now_real - timedelta(hours=2)), iso(now_real - timedelta(hours=1))])
            self.assertNotIn("evil_field", comm["stats"])

            # 홈 커뮤니티 섹션 + ugc rel + 안전 고지 + 빈 상태 문구 + 클라이언트 TTL 코드
            home = (site / "index.html").read_text(encoding="utf-8")
            self.assertIn('id="community"', home)
            self.assertIn("커뮤니티 나눔 풀 (24시간 자동 만료)", home)
            self.assertIn("내 코드 올리기", home)
            self.assertIn(fc.COMMUNITY_NOTICE, home)
            self.assertIn('rel="ugc noopener noreferrer"', home)
            self.assertIn("SAFE0001", home)
            self.assertNotIn("<script>alert('leak')</script>", home)
            self.assertIn("최근 24시간 내 등록된 커뮤니티 코드가 없습니다 — 첫 코드를 올려 보세요!", home)
            self.assertIn("불러오지 못했습니다", home)
            self.assertIn("visibilitychange", home)
            self.assertIn("setInterval", home)
            self.assertIn("Date.now() >= ", home)
            self.assertIn("submit-invite.yml", home)
            # 커뮤니티 카드의 서버 렌더 링크에 ugc rel 적용
            self.assertRegex(home, r'<a class="btn small community-open" href="https://pickle\.com/i/SAFE0001"[^>]*rel="ugc noopener noreferrer"')

            # ② 운영자 API 확장 필드 + 뮤즈 정직 표기
            inv = json.loads((site / "api" / "v1" / "invites.json").read_text(encoding="utf-8"))
            self.assertEqual(len(inv["services"]), 10)
            muse_entries = [e for e in inv["services"] if e["service"] == "muse"]
            self.assertEqual(len(muse_entries), 3)
            keyring_entries = [e for e in inv["services"] if e["service"] == "keyring"]
            self.assertEqual(len(keyring_entries), 3)
            for e in inv["services"]:
                self.assertEqual(e["source_type"], "operator")
                self.assertIs(e["is_operator_pinned"], True)
                self.assertIsNone(e["ttl_hours"])
                self.assertIsNone(e["expires_at"])
                self.assertTrue(e.get("verification_method"))
            for e in muse_entries:
                self.assertEqual(e["status"], "listed")
                self.assertIsNone(e["accepting"])
                self.assertEqual(e["verification_method"], "listed_unverified")
            self.assertTrue(inv["safety_notice"].startswith("비공식 나눔 허브입니다."))
            self.assertEqual(inv["community_api"]["ttl_hours"], 24)
            self.assertIn("/api/v1/community.json", inv["community_api"]["url"])

            # 뮤즈 일반 UI는 "등록됨 · 잔여 미확인"
            self.assertIn("등록됨 · 잔여 미확인", home)
            self.assertIn("listed", (site / "llms.txt").read_text(encoding="utf-8"))
            llms = (site / "llms.txt").read_text(encoding="utf-8")
            llms_full = (site / "llms-full.txt").read_text(encoding="utf-8")
            self.assertIn("/api/v1/community.json", llms)
            self.assertIn("expires_at", llms)
            self.assertIn("unverified", llms)
            self.assertIn("items.filter(x => Date.parse(x.expires_at) > Date.now())", llms)
            self.assertIn("items.filter(x => Date.parse(x.expires_at) > Date.now())", llms_full)
            self.assertIn("listed_unverified", llms_full)
            self.assertIn("24시간 TTL", llms_full)

            # 기존 상단 구조 보존
            for p in ("pickle/index.html", "muse/index.html", "bird/index.html", "keyring/index.html",
                      "pickle-invite/index.html", "faq/index.html", "feed.xml", "sitemap.xml", "robots.txt", "404.html"):
                self.assertTrue((site / p).exists(), p)
            self.assertEqual(len(json.loads((site / "api" / "v1" / "invites.json").read_text(encoding="utf-8"))["services"]), 10)

            # 금지 문구·과장 표현 없음
            for banned in ("매일 재등록 유도", "로그인 0%", "개인정보 수집·저장 없음", "개인정보를 수집·저장하지 않습니다",
                           "개인정보를 수집하거나 저장하지 않습니다"):
                self.assertNotIn(banned, all_site_text, banned)
            # copytree 제거 확인
            self.assertNotIn("shutil.copytree", (ROOT / "scripts" / "build_site.py").read_text(encoding="utf-8"))
        finally:
            for p in (sentinel_txt, sentinel_json):
                if p.exists():
                    p.unlink()
            if backup is None:
                if community_path.exists():
                    community_path.unlink()
            else:
                community_path.write_text(backup, encoding="utf-8")
            env = dict(os.environ)
            subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py")],
                           capture_output=True, text=True, env=env)

    def test_build_ttl_boundary_and_empty_state(self):
        # 빌드 1차 차단: 만료 1초 전 포함 / 정각 제외
        doc = {
            "items": [
                {"service": "pickle", "code": "EDGE0001", "created_at": iso(NOW - timedelta(hours=24) + timedelta(seconds=1)),
                 "status": "open", "accepting": True, "http_status": 200, "checked_at": iso(NOW)},
                {"service": "pickle", "code": "EDGE0002", "created_at": iso(NOW - timedelta(hours=24)),
                 "status": "open", "accepting": True, "http_status": 200, "checked_at": iso(NOW)},
            ]
        }
        path = ROOT / "data" / "community.json"
        backup = path.read_text(encoding="utf-8") if path.exists() else None
        try:
            path.write_text(json.dumps(doc), encoding="utf-8")
            loaded = bs.load_community(NOW)
            self.assertEqual([x["code"] for x in loaded["items"]], ["EDGE0001"])
            loaded_now = bs.load_community(NOW + timedelta(seconds=1))
            self.assertEqual(loaded_now["items"], [])
            html = bs.render_community_list(loaded_now)
            self.assertIn("최근 24시간 내 등록된 커뮤니티 코드가 없습니다 — 첫 코드를 올려 보세요!", html)
            self.assertIn('data-empty="true"', html)
        finally:
            if backup is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(backup, encoding="utf-8")

    def test_issue_template_content(self):
        tpl = (ROOT / ".github" / "ISSUE_TEMPLATE" / "submit-invite.yml").read_text(encoding="utf-8")
        for svc in ("pickle", "muse", "bird", "keyring"):
            self.assertIn(svc, tpl)
        self.assertIn("id: service", tpl)
        self.assertIn("id: code", tpl)
        self.assertIn("전화번호·이메일·실명", tpl)
        self.assertNotIn("매일 재등록 유도", tpl)
        self.assertNotIn("매일 재등록", tpl)


if __name__ == "__main__":
    unittest.main(verbosity=2)
