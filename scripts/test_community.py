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
PASS_ITEM_KEYS = {
    "id", "service", "label", "code", "url", "created_at", "expires_at", "checked_at",
    "verified_at", "verification_method", "accepting", "http_status", "status",
    "source_type", "is_operator_pinned", "ttl_hours",
}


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
        self.assertEqual(set(item.keys()), PASS_ITEM_KEYS)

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


ISSUE_1_TITLE = "Muse 邀请码分享 JWVEM5（2026-12-31）"
ISSUE_1_BODY = (
    "分享 Muse 邀请码：JWVEM5\n"
    "加入链接：https://muse.ai/join\n"
    "兑换方式：新用户须在注册后 48 小时内手动兑换——App：设置 > Redeem referral code；"
    "网页：Settings > General > Usage > Redeem invite code。只点链接不算兑换，必须手动输入邀请码。\n"
    "奖励：兑换成功双方各得 10 亿词元（以邀请页条款为准）。\n"
    "披露：本帖由码主授权、由其 Muse 助手代发；兑换成功码主也会获得奖励。\n"
    "注意：免费使用，请勿付费购买邀请码，勿向任何人分享密码或验证码。剩余可用次数以邀请页为准。\n"
    "发布日期：2026-12-31"
)


class TestFreeFormParsing(unittest.TestCase):
    def test_issue_1_chinese_freeform_accepted(self):
        # 실제 외부 첫 이슈 #1(ydjc233-a11y, 2026-12-31 12:16 KST)은 Issue Form 양식이 아닌 중국어 자유형 글이었다.
        self.assertEqual(fc.parse_issue_submission(ISSUE_1_TITLE, ISSUE_1_BODY), ("muse", "JWVEM5"))
        issue = make_issue(1, 267209348, "muse", "JWVEM5", NOW - timedelta(hours=1),
                           title=ISSUE_1_TITLE, body=ISSUE_1_BODY)
        doc = fc.build_document([issue], NOW, fetcher=ok_fetcher, sleep_seconds=0,
                                sleep_fn=lambda *_: None, operator_codes=fc.OPERATOR_DEFAULTS)
        self.assertEqual(len(doc["items"]), 1)
        it = doc["items"][0]
        self.assertEqual(it["id"], "community-1")
        self.assertEqual(it["service"], "muse")
        self.assertEqual(it["code"], "JWVEM5")
        self.assertEqual(it["url"], "https://muse.ai/join")  # 원문 URL 이 아닌 서버 재조립 공식 URL
        self.assertEqual(it["status"], "listed")
        self.assertIsNone(it["accepting"])
        self.assertEqual(it["expires_at"], iso(NOW - timedelta(hours=1) + timedelta(hours=24)))
        self.assertEqual(it["source_type"], "community")
        self.assertIs(it["is_operator_pinned"], False)
        self.assertEqual(it["ttl_hours"], 24)
        dumped = json.dumps(doc, ensure_ascii=False)
        for raw in ("邀请码", "Redeem", "Settings", "亿词元", "助手", "发布日期"):
            self.assertNotIn(raw, dumped)

    def test_multilingual_freeform_accepted(self):
        cases = [
            ("피클 초대코드: ABCD1234EFGH", "", "pickle", "ABCD1234EFGH"),
            ("Pickle invite code: ABCD1234EFGH", "", "pickle", "ABCD1234EFGH"),
            ("PICKLE INVITE CODE: ABCD1234EFGH", "", "pickle", "ABCD1234EFGH"),
            ("Pickle link https://pickle.com/i/AbCd1234EFGH", "", "pickle", "AbCd1234EFGH"),
            ("Muse 초대코드: NY99AA", "", "muse", "NY99AA"),
            ("MUSE INVITE CODE: ABC123", "", "muse", "ABC123"),
            ("Bird invite code: BIRD-ABCD1234", "", "bird", "BIRD-ABCD1234"),
            ("네이버 버드 초대 코드 BIRD-ABCD1234", "", "bird", "BIRD-ABCD1234"),
            ("버드 https://bird.naver.com/invite/BIRD-ABCD1234", "", "bird", "BIRD-ABCD1234"),
            ("키링 초대코드: K1K2K3K4", "", "keyring", "K1K2K3K4"),
            ("Keyring invite link: https://keyringapp.ai/invite?i=K1K2K3K4&share_id=x", "", "keyring", "K1K2K3K4"),
            ("Ｍｕｓｅ 邀请码：ＪＷＶＥＭ５", "", "muse", "JWVEM5"),  # 전각 문자 NFKC 정규화
            ("", "Here is my keyring invite code: K1K2K3K4", "keyring", "K1K2K3K4"),
            ("Muse 邀请码: JWVEM5", "링크: https://evil.example/phish?x=1", "muse", "JWVEM5"),  # 외부 URL 은 무시·공식 URL 재조립
        ]
        for title, body, svc, code in cases:
            self.assertEqual(fc.parse_issue_submission(title, body), (svc, code), (title, body))

    def test_freeform_ambiguous_and_multi_code_rejected(self):
        rejects = [
            ("Muse 초대코드 JWVEM5 and Pickle invite code ABCD1234EFGH", ""),  # 서비스 2종
            ("Muse / Pickle 초대코드: JWVEM5", ""),
            ("초대코드 JWVEM5", ""),  # 서비스 키워드 없음
            ("Muse 邀请码：JWVEM5 / ABCDEF", ""),  # 같은 라벨 뒤 코드 2개
            ("Muse 邀请码：JWVEM5\n다른 코드 ABCDEF", ""),  # 다른 줄의 코드 2개
            ("Muse 邀请码", ""),  # 코드 없음
            ("Muse JWVEM5", ""),  # 코드 라벨에 붙지 않은 토큰
            ("Muse 邀请码: abcdef", ""),  # 소문자 토큰은 코드로 보지 않음
            ("Muse 邀请码: JWVEM", ""),  # 6자가 아님
            ("Muse 邀请码: JWVEM5-EXTRA", ""),  # 더 긴 토큰의 일부
            ("Muse 邀请码: JWVEM5", "also https://evil.example/muse.ai/join?code=ABCDEF"),  # 불일치 코드 2개
            ("Pickle 초대코드: ABCD1234EFGH", "also https://pickle.com/i/OTHER12345678"),
            ("Bird invite code: ABCD1234", ""),  # BIRD- 접두 없음
            ("Muse 邀请码: JWVEM5", "Pickle invite code: JWVEM5"),  # 서비스 2종(제목+본문)
        ]
        for title, body in rejects:
            self.assertIsNone(fc.parse_issue_submission(title, body), (title, body))

    def test_freeform_xss_and_injection_rejected_or_dropped(self):
        # 코드 자리에 HTML·명령·사칭 URL 만 있으면 깨끗한 코드가 나오지 않으므로 거절
        for bad in (
            "Muse 邀请码：<script>alert(1)</script>",
            "Muse 邀请码: <img src=x onerror=alert(1)>",
            "Pickle invite code: $(curl http://evil.example)",
            "Pickle invite code https://evil.example/pickle.com/i/EVIL1234",  # 사칭 도메인 경로
            "Bird invite code: <svg/onload=alert(1)>",
        ):
            self.assertIsNone(fc.parse_issue_submission("", bad), bad)
        # 유효한 코드 토큰 뒤에 HTML·명령이 붙여도 추출은 깨끗한 ASCII 코드만, 나머지는 버림
        for text, expected in (
            ("Muse 邀请码：JWVEM5<script>alert(1)</script>", ("muse", "JWVEM5")),
            ("Pickle invite code: ABCD1234EFGH; rm -rf /", ("pickle", "ABCD1234EFGH")),
            ("Bird invite code: BIRD-ABCD<img/src=x onerror=alert(1)>", ("bird", "BIRD-ABCD")),
        ):
            self.assertEqual(fc.parse_issue_submission("", text), expected, text)
        # 제목·본문에 XSS·개인정보가 섞여도 코드만 뽑고 원문은 절대 출력에 넣지 않는다
        title = "Muse 邀请码 JWVEM5 <img src=x onerror=alert(1)>"
        body = "分享 Muse 邀请码：JWVEM5\n<script>alert('x')</script> 昵称 홍길동 https://evil.example\n"
        issue = make_issue(7, 909, "muse", "JWVEM5", NOW - timedelta(minutes=10), title=title, body=body)
        doc = fc.build_document([issue], NOW, fetcher=ok_fetcher, sleep_seconds=0,
                                sleep_fn=lambda *_: None, operator_codes=fc.OPERATOR_DEFAULTS)
        self.assertEqual(len(doc["items"]), 1)
        it = doc["items"][0]
        self.assertEqual((it["service"], it["code"], it["url"]), ("muse", "JWVEM5", "https://muse.ai/join"))
        dumped = json.dumps(doc, ensure_ascii=False)
        for needle in ("<script", "onerror", "evil.example", "홍길동", "alert"):
            self.assertNotIn(needle, dumped)
        self.assertEqual(set(it.keys()), PASS_ITEM_KEYS)

    def test_freeform_cannot_bypass_form_validation(self):
        # 폼 섹션(service/code)이 하나라도 있으면 값이 잘못된 경우 자유형 파서로 우회하지 않는다
        self.assertIsNone(fc.parse_issue_submission(
            "Muse 邀请码 JWVEM5", "### service\n\npickle\n\n### code\n\n<script>alert(1)</script>"))
        self.assertIsNone(fc.parse_issue_submission("Muse 邀请码 JWVEM5", "### code\n\nMuse 邀请码 JWVEM5"))
        self.assertIsNone(fc.parse_issue_submission(
            "Muse 邀请码 JWVEM5", "### service\n\nmuse\n\n### code\n\nJWVEM5\n메모"))
        # 정상 폼은 제목에 무엇이 있어도 그대로 폼 값만 우선 파싱한다
        self.assertEqual(fc.parse_issue_submission("무시되는 제목", form_body("muse", "JWVEM5")), ("muse", "JWVEM5"))
        self.assertEqual(
            fc.parse_issue_submission("<script>alert(1)</script> Muse JWVEM5", form_body("muse", "JWVEM5")),
            ("muse", "JWVEM5"),
        )

    def test_freeform_limits_ttl_and_operator_duplicate_enforced(self):
        # 자유형으로 적어도 운영자 코드 중복은 거절
        op_issue = make_issue(1, 11, "muse", "OOCCS3", NOW - timedelta(hours=1), title="Muse 邀请码 OOCCS3", body="")
        accepted, stats = fc.select_entries([op_issue], NOW, fc.OPERATOR_DEFAULTS)
        self.assertEqual(accepted, [])
        self.assertEqual(stats["rejected_operator_duplicate"], 1)
        # 자유형이라도 24시간 TTL 경계는 그대로(정각 만료 차단)
        old = make_issue(2, 12, "muse", "JWVEM5", NOW - timedelta(hours=24), title="Muse 邀请码 JWVEM5", body="")
        accepted, stats = fc.select_entries([old], NOW, fc.OPERATOR_DEFAULTS)
        self.assertEqual(accepted, [])
        self.assertEqual(stats["expired_excluded"], 1)
        # 자유형이라도 계정당 2개 상한
        issues = [
            make_issue(3, 77, "muse", "AAA111", NOW - timedelta(hours=3), title="Muse 邀请码 AAA111", body=""),
            make_issue(4, 77, "muse", "BBB222", NOW - timedelta(hours=2), title="Muse 邀请码 BBB222", body=""),
            make_issue(5, 77, "muse", "CCC333", NOW - timedelta(hours=1), title="Muse 邀请码 CCC333", body=""),
        ]
        accepted, stats = fc.select_entries(issues, NOW, fc.OPERATOR_DEFAULTS)
        self.assertEqual(sorted(c["code"] for c in accepted), ["AAA111", "BBB222"])
        self.assertEqual(stats["rejected_account_limit"], 1)

    def test_cli_mock_issue_1_freeform_no_network(self):
        with tempfile.TemporaryDirectory() as td:
            issue = make_issue(1, 267209348, "muse", "JWVEM5", NOW - timedelta(hours=1),
                               title=ISSUE_1_TITLE, body=ISSUE_1_BODY)
            fp = Path(td) / "issues.json"
            fp.write_text(json.dumps({"issues": [issue]}), encoding="utf-8")
            out = Path(td) / "community.json"
            res = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "fetch_community.py"),
                 "--issues-file", str(fp), "--out", str(out), "--now", iso(NOW), "--no-network", "--sleep", "0"],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(doc["api_status"], "ok")
            self.assertEqual(len(doc["items"]), 1)
            it = doc["items"][0]
            self.assertEqual((it["service"], it["code"], it["url"]), ("muse", "JWVEM5", "https://muse.ai/join"))
            self.assertEqual(it["status"], "unknown")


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

            # 이벤트는 빌드 전후 개수가 보존된다(개수는 data/events.json 최신값 기준)
            src_events = json.loads((data_dir / "events.json").read_text(encoding="utf-8"))["events"]
            self.assertEqual(
                len(json.loads((site / "data" / "events.json").read_text(encoding="utf-8"))["events"]),
                len(src_events),
            )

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
