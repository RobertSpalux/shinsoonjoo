#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""본진판 채우기 게이트 — python scripts/test_main_fill.py (네트워크·DB 호출 없음)

실손 밖 글(연금)도 세금·비과세 유의문구 원문이 본진에 있으면 금소법 게이트를 통과해야 하고,
문구가 빠지면 여전히 막혀야 한다(MN3 21호, 2026-10-19).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
import draft_weekly as dw  # noqa: E402
import main_fill as mf  # noqa: E402

CFG = dw.load_topics()
TAX = CFG["notices"]["taxAdvice"][0] + "."
TAX_FREE = CFG["notices"]["taxFree"][0]
BODY = "연금저축보험을 중도해지하면 연금 외 수령으로 분류되어 세금이 달라집니다. 비과세 연금보험은 요건을 유지해야 합니다."
# LK1 — 새 본진판은 한 줄 조언 바로 뒤에 상담 안내 1줄이 있어야 한다
ADVICE = ("> <!-- advice -->\n> **신순주 지사장의 한 줄 조언**\n>\n> 해지 전에 세금이 어떻게 달라지는지부터 보셔야 합니다.\n\n"
          + mf.dw.consult.main_line("해지하기 전에 내 연금 계약의 세금 처리를 증권 기준으로 함께 보고 싶으시면"))


def fin(main, category="연금·노후·세테크"):
    art = {"title": "연금보험 해지하면 왜 세금이 다를까", "category": category, "naver_blog_content": ""}
    patch = {"title": art["title"], "main_website_markdown": main}
    return dict((n, (ok, d)) for n, ok, d in mf.gates(art, patch))["금소법 게이트(rules_finance_gate)"]


class FinanceGate(unittest.TestCase):
    def test_annuity_with_notices_passes(self):
        ok, d = fin("\n\n".join([BODY, ADVICE, TAX, TAX_FREE]))
        self.assertTrue(ok, d)

    def test_missing_consult_line_fails(self):
        ok, d = fin("\n\n".join([BODY, TAX, TAX_FREE]))
        self.assertFalse(ok)
        self.assertIn("상담 안내 줄 0개", d)

    def test_annuity_tax_without_notice_fails(self):
        # 세무사 문구 검사는 비과세 문구(「세무사 등 전문가」 포함)로도 충족된다 — draft_weekly.finance_gate 와 같은 규칙
        ok, d = fin("연금저축보험을 중도해지하면 연금 외 수령으로 분류되어 세금이 달라집니다.")
        self.assertFalse(ok)
        self.assertIn("세무사", d)

    def test_annuity_without_tax_free_notice_fails(self):
        ok, d = fin("\n\n".join([BODY, TAX]))
        self.assertFalse(ok)
        self.assertIn("비과세", d)

    def test_annuity_words_scanned(self):
        ok, d = fin("\n\n".join([BODY, "연금으로 목돈을 만들 수 있습니다.", TAX, TAX_FREE]))
        self.assertFalse(ok)
        self.assertIn("연금 목적 왜곡", d)


class NaverOverlap(unittest.TestCase):
    """GFS63d(2026-12-24) — 운전자보험 유의문구(brand.ts CONDITIONAL_NOTICES.driver)는 네이버·본진에 글자 그대로
    같아야 하는 줄이라 겹침에서 빠져야 한다. 장부(draft_topics notices)에 없어서 1.0 겹침으로 막혔다."""
    DRIVER = "12대 중과실 중 무면허, 음주운전 및 뺑소니 사고는 보장에서 제외됩니다."

    def test_driver_notice_in_ledger(self):
        self.assertIn(self.DRIVER, CFG["notices"]["driver"])

    def test_driver_notice_not_overlap(self):
        naver = "운전자보험 담보는 지급 사유를 약관에서 먼저 봅니다.\n\n" + self.DRIVER
        main = "본진판은 다른 문장으로 형사 절차의 단계를 따라갑니다.\n\n" + self.DRIVER
        hits, _, _ = mf.overlap_with_naver(main, naver)
        self.assertEqual(hits, [])

    def test_copied_sentence_still_caught(self):
        same = "변호사선임비용은 검사가 공소를 제기한 경우에 실제로 부담한 비용을 지급한다고 적혀 있습니다."
        hits, _, _ = mf.overlap_with_naver(same + "\n\n" + self.DRIVER, same + "\n\n" + self.DRIVER)
        self.assertEqual([h["sentence"] for h in hits], [same])


if __name__ == "__main__":
    unittest.main()
