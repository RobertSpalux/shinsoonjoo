#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PAMS 접수 문자열(.txt) 형식 테스트 — python scripts/test_pams_kit.py

robert-os pams_apply 가 이 .txt 의 줄을 읽어 PAMS 칸을 채운다.
2026-09-30 7호·8호 본진 재채움에서 게시(사용)위치·규격 두 칸이 비었다 — 키트에 줄이 없었다.
본진 키트에 「게시위치:」「규격:」 줄이 반드시 있고, robert-os 파서가 그 값을 그대로 읽는지 고정한다.
네트워크·DB·로컬 서버 없음.
"""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import pams_kit as kit  # noqa: E402

ROBERT_OS_APPLY = r"D:\robert-os\finance\pams_apply.py"
SLUG = "manual-therapy-silson-by-rider-managed-benefit"
SRC = ["금융위원회·금융감독원, 5세대 실손보험 Q&A, 2026, 2026.5.6"]
FILES = ["금융위원회·금융감독원, 5세대 실손보험 Q&A, 2026, 2026.5.6.pdf", "제목.pdf"]


def lines(channel, slug=SLUG):
    return kit.kit_lines(slug, channel, "도수치료 실비 제목", "title 정리", SRC, FILES)


class MainKitLines(unittest.TestCase):
    def test_main_has_location_and_spec(self):
        ls = lines("main")
        self.assertIn(f"게시위치: https://goodfinance.kr/news/{SLUG}", ls)
        # 규격은 비운다(로버트 2026-09-30 「규격은 중요하지 않다」) — 값이 없으면 「규격:」 줄 자체가 없다
        self.assertEqual(kit.MAIN_SPEC, "")
        self.assertFalse(any(l.startswith("규격") for l in ls))

    def test_location_is_confirmed_url_pattern(self):
        # PAMS 게시위치 등록 실물(9200호): https://goodfinance.kr/news/health-checkup-retest-disclosure-scope
        self.assertEqual(kit.main_location("health-checkup-retest-disclosure-scope"),
                         "https://goodfinance.kr/news/health-checkup-retest-disclosure-scope")

    def test_spec_not_empty(self):
        orig = kit.MAIN_SPEC   # 값을 다시 넣으면 줄이 생긴다(상수 하나로 되돌릴 수 있게)
        kit.MAIN_SPEC = "해당 없음"
        try:
            self.assertIn("규격: 해당 없음", lines("main"))
        finally:
            kit.MAIN_SPEC = orig

    def test_order_title_then_location_spec_then_form(self):
        ls = lines("main")
        i = {k: next(n for n, l in enumerate(ls) if l.startswith(k)) for k in ("게시명:", "게시위치:", "광고형태:")}
        self.assertLess(i["게시명:"], i["게시위치:"])
        self.assertLess(i["게시위치:"], i["광고형태:"])

    def test_existing_lines_unchanged(self):
        ls = lines("main")
        self.assertEqual(ls[0], f"[PAMS 접수 문자열] 8호 · 본진 · {SLUG}")
        self.assertIn("게시명: 도수치료 실비 제목", ls)
        self.assertIn("광고형태: 홈페이지", ls)
        self.assertIn("- " + SRC[0], ls)
        self.assertEqual(ls[-2:], ["- " + FILES[0], "- " + FILES[1]])

    def test_naver_unchanged(self):
        # 네이버는 게시 URL 이 비공개 게시 뒤에 정해진다 — 이번 범위 밖(줄 없음 유지)
        ls = lines("naver")
        self.assertIn("게시위치: https://blog.naver.com/insightlab-daily", ls)   # 사전등록 블로그 주소
        self.assertFalse(any(l.startswith("규격") for l in ls))
        self.assertIn("광고형태: 바이럴(블로그 등)", ls)


class TitleLabel(unittest.TestCase):
    """알림 표기 — 글 제목이 앞, 호수는 뒤 괄호로만. 키트 파일명은 그대로."""

    def test_title_first_issue_in_parens(self):
        self.assertEqual(kit.title_label("도수치료 실비, 앞으로도 계속 나올까 — 내 실손의 구조와 특약에 따라 갈립니다", SLUG),
                         "도수치료 실비, 앞으로도 계속 나올까 (8호)")

    def test_no_issue_number_title_only(self):
        self.assertEqual(kit.title_label("호수 없는 글 제목", "no-issue-slug-xyz"), "호수 없는 글 제목")

    def test_no_title_falls_back(self):
        self.assertEqual(kit.title_label(None, SLUG), "8호")
        self.assertEqual(kit.title_label("", "no-issue-slug-xyz"), "no-issue-slug-xyz")

    def test_kit_filename_unchanged(self):
        from datetime import datetime
        self.assertEqual(kit.kit_basename(SLUG, "main", datetime(2026, 9, 30, tzinfo=kit.KST)), "0930_8호_본진")


class PostingTitleAfterReject(unittest.TestCase):
    """RV42 — 반송 행의 옛 게시명이 보완 키트에 남지 않는다."""

    def art(self, status):
        return {"title": "연금 관련 공제는 왜 — 새 제목", "naver_title": "네이버 제목",
                "ad_reviews": [{"channel": "main", "status": status, "posting_title": "연금보험 소득공제는 옛 제목",
                                "created_at": "2026-11-14T00:00:00Z"}]}

    def test_rejected_row_ignored(self):
        t, src = kit.posting_title(self.art("rejected"), "main")
        self.assertEqual(t, "연금 관련 공제는 왜 새 제목")
        self.assertIn("title", src)

    def test_submitted_row_kept(self):
        self.assertEqual(kit.posting_title(self.art("submitted"), "main")[0], "연금보험 소득공제는 옛 제목")

    def test_status_missing_kept(self):   # pams_submissions.fetch_articles 는 status 를 안 읽는다 — 기존 동작 유지
        a = self.art("rejected")
        a["ad_reviews"][0].pop("status")
        self.assertEqual(kit.posting_title(a, "main")[0], "연금보험 소득공제는 옛 제목")


@unittest.skipUnless(os.path.exists(ROBERT_OS_APPLY), "robert-os pams_apply.py 없음")
class RobertOsParser(unittest.TestCase):
    """robert-os 파서(키트읽기)로 실제로 읽어 본다 — 줄 이름이 어긋나면 여기서 깨진다."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("pams_apply", ROBERT_OS_APPLY)
        cls.pa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.pa)

    def test_parse_main(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "0930_8호_본진.txt"
            p.write_text("\n".join(lines("main")) + "\n", encoding="utf-8")
            r = self.pa.키트읽기(p)
        self.assertEqual(r["게시명"], "도수치료 실비 제목")
        self.assertEqual(r["게시위치"], f"https://goodfinance.kr/news/{SLUG}")
        self.assertEqual(r["규격"], "")   # 줄이 없으면 robert-os 파서는 빈 값으로 읽는다(칸 비움)
        self.assertEqual(r["광고형태"], "홈페이지")
        self.assertEqual(self.pa.광고형태코드(r), "homp")
        self.assertIn(SRC[0], r["증빙자료명"])


class OneProposal(unittest.TestCase):
    """2026-10-01 10호 네이버 반송 「광고시안 2개이므로 하나만 올려주세요」"""
    EVID = "금융감독원, 최근 판례로 알아보는 실손보험 등 관련 소비자 유의사항, 2025, 2025.3.10.pdf"

    def test_one_proposal_plus_evidence_passes(self):
        self.assertEqual(kit.check_zip_members(["백내장 실비 시안.pdf", self.EVID]), "백내장 실비 시안.pdf")

    def test_two_proposals_fail(self):
        with self.assertRaises(kit.KitError) as cm:
            kit.check_zip_members(["시안_A.pdf", "시안_B.pdf", self.EVID])
        self.assertIn("2개", str(cm.exception))

    def test_no_proposal_fails(self):
        with self.assertRaises(kit.KitError):
            kit.check_zip_members([self.EVID])

    def test_txt_is_not_a_proposal(self):
        self.assertEqual(kit.proposal_files(["메모.txt", "시안.pdf", self.EVID]), ["시안.pdf"])

    def test_check_zip_reads_a_real_zip(self):
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "0930.zip")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("시안1.pdf", "x"); z.writestr("시안2.png", "y"); z.writestr(self.EVID, "z")
            with self.assertRaises(kit.KitError):
                kit.check_zip(p)

    def test_build_kit_checks_before_zipping(self):
        s = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pams_kit.py"), encoding="utf-8").read()
        i = s.index("def build_kit(")
        self.assertLess(s.index("check_zip_members(files)", i), s.index("zipfile.ZipFile(tmp_zip", i))


class PrivateProof(unittest.TestCase):
    """SUP3m — 10/25 연금·건강검진 네이버 반송 「비공개 상태임이 확인되도록 캡처 또는 비공개 증빙자료」."""
    EVID = OneProposal.EVID
    TITLE = "연금보험 연금개시 나이와 수령 방식, 계약이 여러 건일 때 점검할 것"

    def test_proof_name_matches_relay_convention(self):
        # 관제탑이 10/26 손으로 묶은 반송 보완 키트(robert-os test_pams_apply)와 같은 이름
        self.assertEqual(kit.proof_name(self.TITLE), f"{self.TITLE}_비공개게시 확인.png")
        self.assertEqual(kit.proof_name("고지, 해당하나요?"), "고지, 해당하나요_비공개게시 확인.png")

    def test_proof_is_not_a_second_proposal(self):
        names = [f"{self.TITLE}.pdf", kit.proof_name(self.TITLE), self.EVID]
        self.assertEqual(kit.proposal_files(names), [f"{self.TITLE}.pdf"])
        self.assertEqual(kit.check_zip_members(names), f"{self.TITLE}.pdf")
        with self.assertRaises(kit.KitError):   # 다른 png 는 여전히 시안으로 센다
            kit.check_zip_members([f"{self.TITLE}.pdf", "화면.png", self.EVID])

    def test_txt_lists_proof_with_tail(self):
        files = sorted([f"{self.TITLE}.pdf", kit.proof_name(self.TITLE), self.EVID])
        ls = kit.kit_lines("annuity-start-age-payout-type-check", "naver", self.TITLE, "naver_title", SRC, files)
        self.assertIn(f"- {kit.proof_name(self.TITLE)}  ← 비공개 상태 증빙(광고시안 아님)", ls)
        self.assertIn(f"- {self.TITLE}.pdf", ls)

    @unittest.skipUnless(os.path.exists(ROBERT_OS_APPLY), "robert-os pams_apply.py 없음")
    def test_robert_os_reads_proof_name_without_tail(self):
        spec = importlib.util.spec_from_file_location("pams_apply", ROBERT_OS_APPLY)
        pa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pa)
        files = [f"{self.TITLE}.pdf", kit.proof_name(self.TITLE)]
        ls = kit.kit_lines("annuity-start-age-payout-type-check", "naver", self.TITLE, "naver_title", SRC, files)
        self.assertEqual(pa.zip안파일("\n".join(ls) + "\n")[0], files)

    def test_copy_proof_png_and_jpg(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            for ext in (".png", ".jpg"):
                src = os.path.join(d, "상단" + ext)
                Image.new("RGB", (4, 4), "white").save(src)
                dst = os.path.join(d, "out" + ext + kit.PRIVATE_PROOF_SUFFIX)
                kit.copy_proof(src, dst)
                self.assertEqual(Image.open(dst).format, "PNG")
            with self.assertRaises(kit.KitError):
                kit.copy_proof(os.path.join(d, "a.pdf"), os.path.join(d, "b.png"))

    def test_build_kit_requires_proof_for_naver_before_server(self):
        s = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pams_kit.py"), encoding="utf-8").read()
        i = s.index("def build_kit(")
        j = s.index("비공개 상태 증빙 그림(png)이 필요합니다", i)
        self.assertLess(j, s.index("srv = LocalServer", i), "증빙이 없으면 서버를 띄우기 전에 멈춘다")
        self.assertLess(s.index("copy_proof(proof, os.path.join(stage, proof_name(title)))", i),
                        s.index("check_zip_members(files)", i))


class CaptureCheck(unittest.TestCase):
    """2026-10-01 7호 네이버 — 제목 끝 마침표 + 본문 첫 줄 누락 PDF 가 zip 으로 묶였다. 글자는 그날 실제 PDF 에서 뽑은 그대로."""
    TITLE = "부모님 장기요양등급 나왔다면 — 방문요양·주야간보호는 인정서에 적힌 만큼만 쓸 수 있습니다"
    BODY = ('[이미지①]\n\n"등급 나왔으니까 보험에서도 뭐가 나오겠지."\n\n'
            "부모님 장기요양등급을 받으신 분들이 흔히 하시는 생각입니다.")
    BAD = ("부모님 장기요양등급 나왔다면 — 방문요양·주야간보호는 인정서에 적힌 만큼만 쓸 수 있습니다. 실손·보장성 가이드 방금  전\n"
           "https://blog.naver.com/insightlab-daily/224428466482\n\n\n"
           "부모님장기요양등급을받으신분들이흔히하시는생각입니다.")
    GOOD = ("부모님 장기요양등급 나왔다면 — 방문요양·주야간보호는 인정서에 적힌 만큼만 쓸 수 있습니다 실손·보장성 가이드 1 시간 전\n"
            "https://blog.naver.com/insightlab-daily/224428466482\n\n"
            '"등급나왔으니까보험에서도뭐가나오겠지."\n부모님장기요양등급을받으신분들이흔히하시는생각입니다.')

    def test_good_pdf_passes(self):
        self.assertEqual(kit.capture_problems(self.GOOD, self.GOOD, self.TITLE, self.BODY), [])

    def test_bad_pdf_catches_period_and_missing_first_line(self):
        bad = kit.capture_problems(self.BAD, self.BAD, self.TITLE, self.BODY)
        self.assertEqual(len(bad), 2, bad)
        self.assertTrue(bad[0].startswith(f"제목 불일치: 기대 「{self.TITLE}」"), bad[0])
        self.assertIn("(끝 문장부호)", bad[0])
        self.assertEqual(bad[1], '본문 첫 줄 누락: 「"등급 나왔으니까 보험에서도 뭐가 나오겠지."」')

    def test_other_title_mismatch(self):
        bad = kit.capture_problems("백내장 실비 청구했는데 실손·보장성 가이드", self.GOOD, self.TITLE, self.BODY)
        self.assertTrue(bad and bad[0].startswith("제목 불일치"), bad)
        self.assertIn("실제 「백내장 실비", bad[0])

    def test_first_body_line_skips_image_marker(self):
        self.assertEqual(kit.first_body_line(self.BODY), '"등급 나왔으니까 보험에서도 뭐가 나오겠지."')
        self.assertEqual(kit.first_body_line("[이미지]\n\n첫 문장"), "첫 문장")

    def test_build_kit_checks_capture_before_server(self):
        s = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pams_kit.py"), encoding="utf-8").read()
        i = s.index("def build_kit(")
        self.assertLess(s.index("check_capture(capture", i), s.index("srv = LocalServer", i))

    def test_source_line_prefers_review_source_line(self):
        s = {"org": "금융감독원", "title": "T", "published": "2026.6.24", "review_source_line": "금융감독원_T._2026.6.24."}
        self.assertEqual(kit.source_line(s), "금융감독원_T._2026.6.24.")
        del s["review_source_line"]
        self.assertEqual(kit.source_line(s), "금융감독원_T_2026.6.24.")


class KitFreshness(unittest.TestCase):
    def _setup(self):
        root = tempfile.mkdtemp()
        for rel in kit.KIT_INPUTS:
            p = os.path.join(root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").close()
            os.utime(p, (1000, 1000))
        z = os.path.join(root, "k.zip")
        open(z, "w").close()
        return root, z

    def test_fresh_zip_is_not_stale(self):
        root, z = self._setup()
        os.utime(z, (2000, 2000))
        self.assertFalse(kit.kit_is_stale(z, root))

    def test_older_than_brand_ts_is_stale(self):
        root, z = self._setup()
        os.utime(z, (2000, 2000))
        os.utime(os.path.join(root, kit.KIT_INPUTS[0]), (3000, 3000))
        self.assertTrue(kit.kit_is_stale(z, root))

    def test_older_than_sources_or_kit_script_is_stale(self):
        for i in (1, 2):
            root, z = self._setup()
            os.utime(z, (2000, 2000))
            os.utime(os.path.join(root, kit.KIT_INPUTS[i]), (3000, 3000))
            self.assertTrue(kit.kit_is_stale(z, root))

    def test_older_than_print_script_is_stale(self):
        # PAMS2: 캡처기(pams-print.mjs)가 바뀌면 본진 키트 PDF 도 다시 찍는다(접힌 FAQ 펼침)
        root, z = self._setup()
        os.utime(z, (2000, 2000))
        i = list(kit.KIT_INPUTS).index(os.path.join("scripts", "pams-print.mjs"))
        os.utime(os.path.join(root, kit.KIT_INPUTS[i]), (3000, 3000))
        self.assertTrue(kit.kit_is_stale(z, root))

    def test_missing_zip_is_stale(self):
        root, z = self._setup()
        self.assertTrue(kit.kit_is_stale(os.path.join(root, "none.zip"), root))


if __name__ == "__main__":
    unittest.main(verbosity=2)
