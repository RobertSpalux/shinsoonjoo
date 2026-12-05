#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""네이버 비공개 게시 안내 — 순수 부분 시험. python scripts/test_naver_private_guide.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
import naver_private_guide as g  # noqa: E402
import pams_kit as kit  # noqa: E402


class Steps(unittest.TestCase):
    def setUp(self):
        self.s = g.steps("7호", "제목 그대로", 3, "0930_7호_네이버비공개")

    def test_private_and_capture_rules(self):
        j = "\n".join(self.s)
        self.assertIn("「비공개」 → 발행", j)
        self.assertIn("「비공개」 표시가 화면에 보이게", j)
        self.assertIn("공란(제_____호) 그대로", j)
        self.assertIn("「7호」", j)                       # pams_auto 짝맞추기 = 파일명에 N호
        self.assertIn("저장 위치를 Downloads\\PAMS접수\\ 로", j)       # 저장만 하면 zip 자동
        self.assertIn("압축은 하지 않는다", j)
        self.assertIn("7호.pdf", j)

    def test_keyword_example_from_title(self):
        self.assertEqual(g.keyword_of("백내장 실비 청구했는데 통원으로만 나왔다면 — 입원 필요성이 기록에 남아야 합니다"), "백내장")
        s = "\n".join(g.steps("10호", "백내장 실비 청구했는데 통원으로만 나왔다면", 3, "b"))
        self.assertIn("핵심어(예: 백내장)", s)
        self.assertIn("백내장.pdf", s)

    def test_title_only_once_in_a_box(self):
        """2026-10-01 7호: 제목처럼 보이는 줄이 둘이라 헷갈렸다 — 제목은 맨 위 상자 하나뿐, 할 일 목록에는 다시 쓰지 않는다."""
        self.assertFalse(any("제목 그대로" in l for l in self.s), "할 일 목록에 제목을 다시 쓰지 않는다")
        box = g.title_box("제목 그대로")
        self.assertEqual(box[0], g.TITLE_BOX)
        self.assertEqual(sum(1 for l in box if l.strip() == "제목 그대로"), 1)
        self.assertIn("📄", box[-1])                     # 본문 끝 본진 링크 줄은 제목이 아님
        j = "\n".join(self.s)
        self.assertIn("맨 위 상자의 제목", j)
        self.assertIn("따옴표 문장은 본문 첫 줄이니 지우지 않는다", j)
        self.assertIn("자리표시 줄([이미지…])만 지운다", j)
        self.assertNotIn("**", j, "png·txt 에 마크다운 별표가 그대로 찍힌다")
        # 한 장 png 는 들여쓴 보조 줄을 싣지 않는다 — 첫 줄 경고는 번호 줄 안에 있어야 png 에도 나온다
        h = g.one_page_html("7호", "slug", "제목", self.s, 3)
        self.assertIn("본문 첫 줄이니 지우지 않는다", h)

    def test_title_trailing_punct_refused(self):
        self.assertEqual(g.check_title(" 제목 "), "제목")
        for t in ("제목.", "제목?", "제목…", ""):
            with self.assertRaises(kit.KitError):
                g.check_title(t)

    def test_one_page_title_box(self):
        h = g.one_page_html("7호", "slug", "부모님 제목", self.s, 3)
        self.assertEqual(h.count("부모님 제목"), 1)
        self.assertIn("제목 칸에 붙여 넣을 제목", h)

    def test_images(self):
        self.assertTrue(any("사진 3장" in l for l in self.s))
        self.assertTrue(any("사진 없음" in l for l in g.steps("7호", "t", 0, "b")))

    def test_out_dir_not_capture_folder(self):
        # PAMS접수 바로 아래 png/pdf 는 pams_auto 가 네이버 캡처로 짝짓는다 — 하위 폴더여야 한다
        self.assertNotEqual(os.path.normcase(g.OUT_DIR), os.path.normcase(kit.KIT_DIR))
        self.assertEqual(os.path.normcase(os.path.dirname(g.OUT_DIR)), os.path.normcase(kit.KIT_DIR))

    def test_one_page_no_double_numbering(self):
        h = g.one_page_html("7호", "slug", "제목", self.s, 3)
        self.assertNotIn("<li>1. ", h)
        self.assertEqual(h.count("<li>"), sum(1 for l in self.s if not l.startswith(" ")))

    def test_naver_only_box_has_no_main_link_line(self):
        self.assertIn("줄은 본진 글 링크", g.title_box("t")[-1])
        self.assertIn("본진 글 링크 줄(📄)은 없다", g.title_box("t", naver_only=True)[-1])

    def test_existing_outputs_stop_before_overwrite(self):
        """SH16 — 관제탑이 손으로 만든 1012_18호_네이버비공개.* 가 있으면 build 가 compose 전에 멈춘다(--force 만 덮어씀)."""
        import tempfile
        d = tempfile.mkdtemp()
        base = "1012_18호_네이버비공개"
        for n in (base + ".txt", base + "_이미지1.png", base + "_안내.png", "1012_18호_네이버.zip", base + "X.txt"):
            open(os.path.join(d, n), "w").write("x")
        self.assertEqual(g.existing_outputs(d, base), [base + ".txt", base + "_안내.png", base + "_이미지1.png"])
        self.assertEqual(g.existing_outputs(d, "1012_19호_네이버비공개"), [])

        class Boom:
            def __getattr__(self, k):
                raise AssertionError("compose 서버를 부르면 안 된다")
        old = g.kit.kit_basename
        g.kit.kit_basename = lambda slug, ch, now=None: "1012_18호_네이버"
        try:
            with self.assertRaises(kit.KitError) as cm:
                g.build({}, {"slug": "silson-claim-deadline-3year-start-point", "id": "x"}, Boom(), out_dir=d)
            self.assertIn("덮어쓰지 않았습니다", str(cm.exception))
        finally:
            g.kit.kit_basename = old
        self.assertEqual(open(os.path.join(d, base + ".txt")).read(), "x")

    def test_heading_gate(self):
        """NF1 — 24호 html 이 24px 소제목 0개로 조용히 나갔다. 원고 소제목보다 적으면 멈춘다."""
        fix = os.path.join(kit.ROOT, "src", "lib", "__fixtures__", "naver-rich")
        for no in ("22", "23"):
            text = open(os.path.join(fix, no + ".txt"), encoding="utf-8").read()
            gold = open(os.path.join(fix, no + ".html"), encoding="utf-8").read()
            heads = g.source_headings(text)
            self.assertEqual(len(heads), gold.count("font-size:24px"), heads)   # 손작업 정답본과 같은 수
            self.assertIn("알아두실 용어 4가지", heads)                          # 밑에 본문이 붙어도 소제목
            self.assertEqual(g.check_rich_headings(text, gold), len(heads))
        text = open(os.path.join(fix, "24.txt"), encoding="utf-8").read()
        self.assertEqual(len(g.source_headings(text)), 10)
        self.assertNotIn("같은 문장 뒤에 \"다만\"이 붙습니다.", g.source_headings(text))
        old = '<p style="font-size:19px;">알아두실 용어 4가지</p>'               # 고치기 전 24호 html 모양
        with self.assertRaises(kit.KitError) as cm:
            g.check_rich_headings(text, old)
        self.assertIn("산출물을 만들지 않았습니다", str(cm.exception))

    def test_no_banner_step_in_guide(self):
        """KB0 — 카톡 채널 연결은 중복이라 안내에서 뺐다. 할 일 번호는 1부터 빠짐없이."""
        j = "\n".join(self.s)
        self.assertNotIn("카톡", j)
        nums = [int(l.split(".")[0]) for l in self.s if l[:1].isdigit()]
        self.assertEqual(nums, list(range(1, len(nums) + 1)))
        self.assertFalse(hasattr(g, "copy_banner"))
        self.assertFalse(hasattr(g, "append_banner"))
        h = g.one_page_html("7호", "slug", "제목", self.s, 3, "보험 리모델링")
        self.assertNotIn("카톡", h)
        self.assertIn("카테고리: 보험 리모델링", h)
        self.assertNotIn("분류", h)
        self.assertNotIn("카테고리:", g.one_page_html("7호", "slug", "제목", self.s, 3))

    def test_robert_todo_and_proof_png_step(self):
        """SUP3m — 10/25 반송 「비공개 상태임이 확인되도록 캡처」 → 글 상단 캡처 png 가 할 일 ④."""
        self.assertEqual(g.ROBERT_TODO, "로버트 할 일: ① 비공개 게시 ② PDF 저장 "
                                        "③ 글 상단 캡처 png 저장(비공개 표시 보이게)")
        h = g.one_page_html("7호", "slug", "제목", self.s, 3)
        self.assertIn(g.ROBERT_TODO, h)
        self.assertLess(h.index(g.ROBERT_TODO), h.index("<ol"), "할 일 3가지는 목록 위에")
        j = "\n".join(self.s)
        self.assertIn("「· 비공개」 표시가 보이게", j)
        self.assertIn("7호_상단.png", j)
        self.assertIn("png 없으면 만들지 않고 알림", j)
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "naver_private_guide.py"), encoding="utf-8").read()
        self.assertIn('f"{ROBERT_TODO}\\n"', src, "텔레그램 캡션에도 싣는다")

    GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "nc2_golden_57ho_memo.txt")
    G57 = dict(issue="57호", slug="targeted-anticancer-silson-generation-claim",
               title="표적항암 실비 1세대도 받나요 세대별 약관과 받는 방법 정리", base="1203_57호_네이버비공개")

    def _card(self, issue, slug, title, category, base, body, n=5):
        imgs = [f"{base}_이미지{i}.png" for i in range(1, n + 1)]
        st = g.steps(issue, title, n, base, category)
        return g.card_text(issue, slug, title, category, st, imgs, body, True)

    def _golden(self):
        gold = open(self.GOLDEN, encoding="utf-8").read()
        head, body = gold.split(g.BODY_RULE + "\n", 1)
        return gold, head, body

    def test_card_golden_57_memo_format(self):
        """NC2 — 로버트 12/5 「이렇게 메모장 안에 넣어주면 좋잖아」: 57호 입력 → 기준 파일과 본문 앞까지 줄 단위로 같다."""
        gold, head, body = self._golden()
        p = self.G57
        t = self._card(p["issue"], p["slug"], p["title"], "실손·보장성 가이드", p["base"], body)
        want = (head + g.BODY_RULE).split("\n")
        got = t.split("\n")[:len(want)]
        for i, (w, x) in enumerate(zip(want, got)):
            self.assertEqual(x, w, f"{i + 1}번째 줄이 다르다")
        self.assertEqual(len(got), len(want))
        self.assertEqual(t, gold if gold.endswith("\n") else gold + "\n", "본문·필수안내까지 통째로 같다")

    def test_card_memo_layout(self):
        """머리줄(tidy) · 카테고리 · 로버트 할 일 → 제목 상자 → 카테고리 상자 → 할 일 1~9 → 서식·사진 → 본문 → 필수안내."""
        t = self._card("33호", "some-slug", "연금보험 수익자", "연금·노후·세테크", "1205_33호_네이버비공개",
                       "본문 첫 줄.\n\n─────────────\n\n[필수안내사항]\n심의필 제_____호\n")
        lines = t.split("\n")
        self.assertEqual(lines[0], "[네이버 심의용 비공개 게시] 33호 · some-slug")   # tidy 머리줄
        self.assertEqual(lines[1], "카테고리: 연금·노후·세테크")
        self.assertEqual(lines[2], g.ROBERT_TODO)
        self.assertEqual(t.count("연금보험 수익자"), 1, "제목은 상자 하나뿐")
        self.assertNotIn("분류", t)
        order = [g.TITLE_BOX, "■ 네이버 블로그 카테고리", "\n할 일:\n", "\n  1. ", "\n  9. ", "\n서식 규격:",
                 "\n사진 5장: ", g.BODY_RULE, "본문 첫 줄.", "[필수안내사항]"]
        idx = [t.index(x) for x in order]
        self.assertEqual(idx, sorted(idx))
        nums = [int(l.strip().split(".")[0]) for l in t.split("\n할 일:\n")[1].split("\n서식 규격")[0].split("\n")
                if l.strip()[:1].isdigit()]
        self.assertEqual(nums, list(range(1, 10)))
        self.assertIn("  6. 카테고리 = 「연금·노후·세테크」 · 공개 설정 = 「비공개」 → 발행.", lines)
        self.assertIn("33호.pdf", t)
        self.assertIn("33호_상단.png", t)
        self.assertTrue(t.endswith("심의필 제_____호\n"))

    def test_card_no_images(self):
        t = self._card("33호", "s", "제목", "보험 리모델링", "b", "본문", n=0)
        self.assertIn("\n사진 0장: 없음\n", t)

    def _assert_category_card(self, category):
        t = self._card("55호", "some-slug", "제목", category, "b", "본문")
        lines = t.split("\n")
        self.assertEqual(lines[1], f"카테고리: {category}")
        i = lines.index("■ 네이버 블로그 카테고리 — 글쓰기 화면 「카테고리」 칸에서 이것 하나를 고른다")
        self.assertEqual(lines[i + 2], f"  {category}")
        self.assertIn(f"  6. 카테고리 = 「{category}」 · 공개 설정 = 「비공개」 → 발행.", lines)
        self.assertNotIn(g.CATEGORY_WARN, t)
        self.assertNotIn("분류", t)

    def test_card_category_remodeling(self):
        self._assert_category_card("보험 리모델링")

    def test_card_category_saving(self):
        self._assert_category_card("보험료 절약·꿀팁")

    def test_card_category_claim(self):
        self._assert_category_card("보험금 청구·보상")

    def test_card_category_silson(self):
        self._assert_category_card("실손·보장성 가이드")

    def test_card_category_pension(self):
        self._assert_category_card("연금·노후·세테크")

    def test_card_category_unsure_warns_on_top(self):
        t = self._card("55호", "some-slug", "제목", g.CATEGORY_UNSURE, "b", "본문")
        lines = t.split("\n")
        self.assertEqual(lines[0], "[네이버 심의용 비공개 게시] 55호 · some-slug")   # tidy 머리줄은 첫 줄 그대로
        self.assertEqual(lines[2], "🔴 카테고리 확인 필요 — 관제탑에 물어보세요")
        self.assertLess(t.index(g.CATEGORY_WARN), t.index(g.TITLE_BOX))

    def test_caption_category_label(self):
        res = {"title": "연금보험 수익자", "slug": "some-slug", "category": "보험 리모델링", "txt": "a.txt",
               "images": [], "issue": "33호"}
        cap, _ = g.build_caption(res)
        self.assertIn("\n카테고리: 보험 리모델링\n", cap)
        self.assertNotIn("분류", cap)

    def test_inner_dir_and_existing_outputs(self):
        import tempfile
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, g.INNER_DIR))
        open(os.path.join(d, g.INNER_DIR, "0101_1호_네이버비공개_본문.txt"), "w").write("x")
        self.assertEqual(g.existing_outputs(d, "0101_1호_네이버비공개"), ["0101_1호_네이버비공개_본문.txt"])

    def test_blog_category(self):
        c = g.blog_category
        self.assertEqual(c("건강검진 재검 권유받았다면 계약 전 알릴 의무는 어디까지인가", "건강검진 재검 고지"), "실손·보장성 가이드")
        self.assertEqual(c("부담보 조건부 가입 전에 확인할 것", ""), "실손·보장성 가이드")
        self.assertEqual(c("기존 계약 리모델링, 담보를 합산해 보면", ""), "보험 리모델링")
        self.assertEqual(c("백내장 보험금 청구했는데 지급 심사에서", ""), "보험금 청구·보상")
        self.assertEqual(c("연금 개시 전 세액공제와 노후 설계", ""), "연금·노후·세테크")
        self.assertEqual(c("보험료 절감 방법 — 할인 특약", ""), "보험료 절약·꿀팁")
        self.assertEqual(c("오늘의 일상", "", "본문"), g.CATEGORY_UNSURE)          # 근거 없음
        self.assertEqual(c("고지 청구", ""), g.CATEGORY_UNSURE)                    # 동점
        # 본문만으로는 제목 근거 없이 정하지 않는다(본문 가중 최대 3 → 한 칸 3점 이상이어야 하나 동점 방지용)
        self.assertEqual(c("제목", "", "연금 연금 연금 연금"), "연금·노후·세테크")

    def test_blog_category_db_value_first(self):
        """CP1 — 법인편: 제목에 분류 낱말이 없고 본문 동점이라 「확인 필요」가 나왔다. DB category 가 5개 중 하나면 그 값."""
        c = g.blog_category
        t = "법인 보험 계약자 피보험자 수익자 세 칸을 나란히 점검하는 법"
        body = "보험금 보험금 보험금 해지 해지 해지"
        self.assertEqual(c(t, "", body), g.CATEGORY_UNSURE)
        self.assertEqual(c(t, "", body, "보험 리모델링"), "보험 리모델링")
        self.assertEqual(c(t, "", body, "배상책임"), g.CATEGORY_UNSURE)          # 5개 밖 값은 쓰지 않는다

    def test_basis_gate(self):
        """CP1 — 본진(5956)의 근거 문장이 네이버판에 없었다 → pams_auto 「자료명을 찾지 못했습니다」."""
        srcs = [{"title": "상법 제731조(타인의 생명의 보험)"}, {"title": "상법 제733조(보험수익자의 지정 또는 변경의 권리)"}]
        basis = ("이 글은 국가법령정보센터의 「상법 제731조(타인의 생명의 보험)」·「상법 제733조(보험수익자의 지정 또는 변경의 권리)」"
                 "(2025.9.9)를 근거로 세 칸의 의미를 정리합니다.")
        main = "## 증권의 세 칸\n\n도입.\n\n" + basis + "\n\n본문."
        naver_old = "도입.\n\n[이미지①]\n\n본문. 증권과 약관을 근거로 하나씩 짚어 봅니다."
        fails = kit.check_naver_basis(naver_old, main, "", srcs)
        self.assertEqual(len(fails), 3, fails)
        self.assertIn("하나도 없습니다", fails[0])
        self.assertIn("근거 문장", fails[1])
        naver_new = "도입.\n\n" + basis + "\n\n[이미지①]\n\n본문."
        self.assertEqual(kit.check_naver_basis(naver_new, main, "", srcs), [])
        # 본진 자료명 하나가 빠지면 막는다
        part = naver_new.replace("·「상법 제733조(보험수익자의 지정 또는 변경의 권리)」", "")
        self.assertIn("상법 제733조", " ".join(kit.check_naver_basis(part, main, "", srcs)))
        # 근거 문장 형식 이전 글(9/30): 본진에도 근거 문장이 없고 자료명이 출처 줄에만 있어도 통과
        self.assertEqual(kit.check_naver_basis("본문.", "본문.", "상법 제731조(타인의 생명의 보험)", srcs), [])
        # 네이버 단독
        self.assertEqual(kit.check_naver_basis(naver_new, None, "", srcs), [])
        self.assertEqual(kit.basis_lines(naver_old), [])

    def test_build_refuses_without_basis_before_compose(self):
        import tempfile

        class Boom:
            def __getattr__(self, k):
                raise AssertionError("compose 서버를 부르면 안 된다")
        d = tempfile.mkdtemp()
        art = {"slug": "corporate-policy-owner-beneficiary-check", "id": "x",
               "naver_blog_content": "본문만 있고 근거 문장이 없다.", "main_website_markdown": "본진."}
        with self.assertRaises(kit.KitError) as cm:
            g.build({}, art, Boom(), out_dir=d)
        self.assertIn("근거 문장 게이트", str(cm.exception))
        self.assertEqual(os.listdir(d), [], "아무 파일도 남기지 않는다")

    def test_image_gap(self):
        """NI37 — 37호가 [이미지①~⑤] 자리를 둔 채 「사진 0장」 패키지로 조용히 나갔다."""
        text = "도입.\n\n[이미지①]\n본문.\n\n[이미지②]\n끝."
        self.assertIn("사진 0장", g.image_gap(text, 0))
        self.assertIn("2곳", g.image_gap(text, 0))
        self.assertIsNone(g.image_gap(text, 5))
        self.assertIsNone(g.image_gap("자리 없는 본문.", 0))   # 사진 자리가 없는 원고는 그대로
        self.assertIsNone(g.image_gap(None, 0))

    def test_build_refuses_zero_images_before_compose(self):
        import tempfile

        class Boom:
            def __getattr__(self, k):
                raise AssertionError("compose 서버를 부르면 안 된다")
        d = tempfile.mkdtemp()
        art = {"slug": "insurance-remodeling-coverage-sum-by-rider", "id": "x",
               "naver_blog_content": "도입.\n\n[이미지①]\n본문.", "main_website_markdown": "본진."}
        old_basis, old_copy = g.kit.check_naver_basis, g.pa.copy_images
        g.kit.check_naver_basis = lambda *a, **k: []
        g.pa.copy_images = lambda slug, out_dir, base: []
        try:
            with self.assertRaises(kit.KitError) as cm:
                g.build({}, art, Boom(), out_dir=d)
            self.assertIn("사진 0장", str(cm.exception))
            self.assertEqual(os.listdir(d), [], "아무 파일도 남기지 않는다")

            # --no-images 면 사진 게이트를 지나 compose 로 간다(여기선 Boom). 복사한 사진은 거둔다
            def one(slug, out_dir, base):
                open(os.path.join(out_dir, base + "_이미지1.png"), "w").write("x")
                return [base + "_이미지1.png"]
            with self.assertRaises(AssertionError):
                g.build({}, art, Boom(), out_dir=d, allow_no_images=True)
            g.pa.copy_images = one
            with self.assertRaises(AssertionError):
                g.build({}, art, Boom(), out_dir=d)
            self.assertEqual(os.listdir(d), [], "compose 실패 시 복사한 사진을 거둔다")
        finally:
            g.kit.check_naver_basis, g.pa.copy_images = old_basis, old_copy

    def test_dangling_images(self):
        """NI38 — 26호 html 이 폴더에 없는 카톡배너.png 를 가리켰다."""
        import tempfile
        d = tempfile.mkdtemp()
        open(os.path.join(d, "a_이미지1.png"), "w").write("x")
        h = '<img src="a_이미지1.png" width="800"><img src="a_카톡배너.png"><img src="https://x.kr/b.png">'
        self.assertEqual(g.dangling_images(h, d), ["a_카톡배너.png"])
        self.assertEqual(g.dangling_images('<img src="a_이미지1.png">', d), [])
        self.assertEqual(g.dangling_images(None, d), [])

    def test_caption_revision_header(self):
        """NV2 — 재발송 때 옛 안내와 헷갈리지 않게 --revision 머리말. 옵션 없으면 기존 캡션과 바이트 동일."""
        res = {"title": "연금보험 수익자", "slug": "some-slug", "category": "보험 리모델링", "txt": "a.txt",
               "images": ["x"], "issue": "33호"}
        base, warn = g.build_caption(res)
        self.assertIsNone(warn)
        self.assertTrue(base.startswith("[네이버 비공개 게시 요청]"))
        self.assertEqual(g.build_caption(res, None), (base, None))
        self.assertEqual(g.build_caption(res, ""), (base, None))
        cap, warn = g.build_caption(res, "16:09 안내")
        self.assertIsNone(warn)
        self.assertEqual(cap.split("\n")[0], "🔁 수정본 — 16:09 안내 대신 이것으로")
        self.assertEqual(cap.split("\n", 1)[1], base)

    def test_caption_revision_over_limit(self):
        res = {"title": "연금보험 수익자", "slug": "some-slug", "category": "보험 리모델링", "txt": "가" * 1200,
               "images": [], "issue": "33호"}
        cap, warn = g.build_caption(res, "16:09 안내")
        self.assertEqual(len(cap), g.CAPTION_LIMIT)
        self.assertTrue(cap.startswith("🔁 수정본 — 16:09 안내 대신 이것으로\n"))
        self.assertIn("넘어", warn)
        plain, w2 = g.build_caption(res)
        self.assertEqual(len(plain), g.CAPTION_LIMIT)
        self.assertIsNone(w2)                                  # 옵션 없음은 기존대로 조용히 자름

    def test_format_line(self):
        self.assertIn("configs/naver-format.json", g.format_line())
        self.assertNotIn("읽기 실패", g.format_line())


if __name__ == "__main__":
    unittest.main(verbosity=1)
