#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PAMS2 — 인용 문단 아래 출처 줄 검사(preflight.missing_inline_sources) + 겹침 면제(draft_weekly.SOURCE_LINE).

    python scripts/test_inline_source.py

근거: 59호 본진 반송(2026-12-21) 「증빙자료 인용시 출처정보는 인용문단 하단에 기재해주세요.
(참고로 약관 등 기초서류 인용은 증빙 및 출처기재 대상이 아닙니다)」.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import draft_weekly as dw  # noqa: E402
import preflight as p  # noqa: E402

KKUL = ("금융감독원, [금융꿀팁200선] 139번_급전이 필요하거나 보험료 납입이 부담되어 보험계약 해지를 생각하는 경우, "
        "보험계약대출 등 다른 방안을 먼저 알아보세요., 2023, 2023.1.3")
TAIL = ("\n\n출처\n\n1. " + KKUL
        + "\n2. 금융감독원, 보험업감독업무시행세칙 [별표 15] 표준약관(제5-13조제1항관련), 2026, 2026.5.6"
        + "\n3. 국가법령정보센터, 소득세법, 2025, 2025.12.23\n")
INLINE = ("[출처 : 금융감독원, [금융꿀팁200선] 139번_급전이 필요하거나 보험료 납입이 부담되어 보험계약 해지를 "
          "생각하는 경우, 보험계약대출 등 다른 방안을 먼저 알아보세요., 2023.01.03.]")


class MissingInlineSources(unittest.TestCase):
    def test_bottom_list_only_fails(self):
        md = "금융꿀팁 139번은 감액완납을 소개했습니다." + TAIL
        miss = p.missing_inline_sources(md)
        self.assertEqual(len(miss), 1)
        self.assertIn("139번", miss[0])

    def test_inline_line_passes_zero_padded_date(self):
        md = "금융꿀팁 139번은 감액완납을 소개했습니다.\n\n" + INLINE + TAIL
        self.assertEqual(p.missing_inline_sources(md), [])

    def test_basic_docs_and_law_exempt(self):
        # 표준약관(시행세칙)·국가법령정보센터 항목은 출처 줄이 없어도 통과
        md = "본문\n\n" + INLINE + TAIL
        self.assertEqual(p.missing_inline_sources(md), [])

    def test_reviewer_title_matched_by_date(self):
        # 심의자가 지정한 자료명이 대장과 달라도(59호 유동화) 발표일이 같으면 짝
        md = ("유동화 대상은 이렇습니다.\n\n[출처 : 금융위원회, 사망보험금 내 노후의 든든한 자산으로, 2025.12.23.]\n\n출처\n\n"
              "1. 금융위원회·금융감독원, ‘26년 1월 2일부터, 사망보험금 유동화 상품을 全 생보사로 확대(대상계약 60만건, "
              "가입금액 25.6조원) 출시, 2025, 2025.12.23\n")
        self.assertEqual(p.missing_inline_sources(md), [])

    def test_no_source_section(self):
        self.assertEqual(p.missing_inline_sources("본문만"), [])

    def test_check_skips_frozen_main(self):
        a = {"main_website_markdown": "본문" + TAIL, "ad_reviews": [{"channel": "main", "status": "submitted"}]}
        ok, d = p.check_inline_sources(a)
        self.assertTrue(ok)
        a["ad_reviews"] = [{"channel": "main", "status": "rejected"}]
        ok, d = p.check_inline_sources(a)
        self.assertFalse(ok)


class OverlapExempt(unittest.TestCase):
    def test_bracket_source_line_is_canonical(self):
        self.assertIn(INLINE, dw.canonical_lines("본문\n\n" + INLINE + "\n"))

    def test_plain_source_line_still_canonical(self):
        ln = "출처: 금융감독원, 「자료」, 2025, 2025.6.24"
        self.assertIn(ln, dw.canonical_lines(ln))


if __name__ == "__main__":
    unittest.main()
