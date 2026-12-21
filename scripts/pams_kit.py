#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PAMS 접수 키트 생성 — 로버트는 zip 을 올리고 자가점검만 체크한다. 나머지는 기계.

    python scripts/pams_kit.py <slug> main
    python scripts/pams_kit.py <slug> naver --capture <네이버 비공개 글 PDF> --proof <글 상단 「비공개」 보이는 캡처.png>
    python scripts/pams_kit.py <slug> threads [--body <본문.txt>] [--reply-phrase "<댓글 문구>"]
    python scripts/pams_kit.py <slug> threads --submitted <키트.zip>   ← PAMS 접수 뒤 Storage 업로드
    (스레드 규칙은 scripts/pams_threads.py 머리말)
    옵션: --base-url http://localhost:3000   (이미 떠 있는 서버를 쓸 때. 없으면 로컬 next dev 를 잠깐 띄운다)

산출물 — %USERPROFILE%\\Downloads\\PAMS접수\\  (2026-09-29 로버트 지정. out\\pams\\ 는 쓰지 않는다)
    MMDD_<N호>_<본진|네이버>.zip  — 캡처 PDF(파일명 = 게시명.pdf) + 증빙 원문(4요소 파일명 그대로)
    MMDD_<N호>_<본진|네이버>.txt  — PAMS 게시명 칸·자료명 칸에 붙여 넣을 문자열
    호수는 configs/issue_numbers.json. 없으면 호수 자리에 slug 가 들어간다.
    자동 생성·네이버 캡처 짝맞추기는 scripts/pams_auto.py (10분 주기).

🔴 게이트 — 컴플라이언스 확인(B등급)이 다 끝나지 않았으면 키트를 만들지 않는다.
   판정은 이 파일이 다시 구현하지 않는다. 로컬 서버의 /preview 라우트가 어드민과 **같은 함수**
   (checkArticleBySlug → checkBannedTerms, level==='clean')로 막는 화면을 그대로 본다.
   우회 옵션은 없다 — 어드민에서 확인을 끝내고 다시 돌린다.

본진 캡처: 웹 심의용 미리보기(/preview/news/<slug>?token=…)를 Puppeteer 로 인쇄(scripts/pams-print.mjs).
   심의필 줄은 공란(제_____호) 그대로다 — 공란이 아니면 멈춘다.
   ⚠️ 운영(Vercel) PREVIEW_SECRET 은 로컬 .env.local 과 다르다(2026-09-29 실측 404). 그래서 로컬 서버를 쓴다.
네이버 캡처: 로버트가 비공개 게시 화면을 캡처한 파일을 받아 PDF 로(이미지면 변환).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zipfile
from datetime import datetime, timedelta, timezone

import requests

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES_JSON = os.path.join(ROOT, "configs", "sources.json")
ISSUES_JSON = os.path.join(ROOT, "configs", "issue_numbers.json")
EVIDENCE_DIR = os.path.join(ROOT, "compliance", "evidence")
KIT_DIR = os.path.join(os.path.expanduser("~"), "Downloads", "PAMS접수")
PRINT_JS = os.path.join(ROOT, "scripts", "pams-print.mjs")
BLANK_REVIEW = "제_____호"
GATE_TEXT = "컴플라이언스 검사 미통과"
AD_FORM = {"main": "홈페이지", "naver": "바이럴(블로그 등)", "threads": "스레드", "kakao": "기타"}
CH_LABEL = {"main": "본진", "naver": "네이버", "threads": "스레드", "kakao": "카카오"}
# 본진 키트의 「게시위치:」「규격:」 줄 — robert-os pams_apply 가 이 두 줄을 읽어 locations·moyangs 칸에 넣는다.
# (2026-09-30 robert-os 1112 보고: 7호 본진 재채움에서 이 두 칸만 비었다 — 키트에 줄이 없었다.)
# 게시위치 = 발행 전이라도 확정 URL. PAMS 게시위치 등록 실물 형식과 같다(9200호 → https://goodfinance.kr/news/<slug>).
SITE_ORIGIN = "https://goodfinance.kr"
# 규격 = **빈 값(칸을 비운다)** — 로버트 판단 2026-09-30 17:22 「규격은 중요하지 않다」.
#   회사 매뉴얼(CLAUDE.md §6.4 입력값 표)도 「규격 및 모양 | 온라인은 해당 없음」이다. 값이 비면 「규격:」 줄을 쓰지 않는다.
#   다시 채우게 되면 이 상수 하나에만 값을 넣는다.
MAIN_SPEC = ""
# 네이버 게시위치 = 팜스에 사전등록된 블로그 주소(CLAUDE.md §6.4 사전등록표). 글 단위 URL 은 승인 뒤 게시위치 등록 단계에서 넣는다.
NAVER_BLOG = "https://blog.naver.com/insightlab-daily"
KST = timezone(timedelta(hours=9))
# ad_reviews 를 글(premium_articles) 기준으로 읽는 곳은 전부 이 필터를 붙인다 — sql/006 뒤 channel='kin'(지식iN 답변) 행은
# article_id 가 NULL 이고 하루 3~5건씩 쌓인다. 안 거르면 ① None 이 섞여 sorted()·join 이 깨지고(publish_approved)
# ② PostgREST 기본 1000행 한도에 글 행이 밀려 잘린다. 지식iN 심의필은 kin_pipeline.py 가 따로 본다.
NOT_KIN = "neq.kin"
# 창 없는 실행(작업 스케줄러에서 10분마다 창이 뜨지 않게)
NO_WINDOW = (subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0

ARTICLE_COLS = ("id,slug,title,naver_title,category,summary,key_points,remodeling_bridge,raw_source_name,"
                "main_website_markdown,naver_blog_content,verify_claims,compliance_acks,naver_image_paths,"
                "is_main_published,is_naver_published,created_at,"
                "ad_reviews(id,channel,status,posting_title,posted_url,review_no,notes,created_at)")


class KitError(Exception):
    """키트를 만들지 않고 멈춘다. gate=True 면 컴플라이언스 확인 미완료(게이트)."""

    def __init__(self, msg, gate=False):
        super().__init__(msg)
        self.gate = gate


# ── 환경·DB ──────────────────────────────────────────────────
def load_env():
    env = dict(os.environ)
    path = os.path.join(ROOT, ".env.local")
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as fp:
            for line in fp:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return env


def _rest(env):
    url = env.get("NEXT_PUBLIC_SUPABASE_URL", "").rstrip("/")
    key = env.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not key:
        raise KitError("NEXT_PUBLIC_SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY 가 없습니다")
    return f"{url}/rest/v1/premium_articles", {"apikey": key, "Authorization": f"Bearer {key}"}


def fetch_article(env, slug):
    url, h = _rest(env)
    r = requests.get(url, params={"slug": f"eq.{slug}", "select": ARTICLE_COLS, "limit": "1"}, headers=h, timeout=30)
    if r.status_code != 200 or not r.json():
        raise KitError(f"기사를 찾지 못했습니다 — slug='{slug}' ({r.status_code})")
    return r.json()[0]


def fetch_drafts(env, channel):
    """해당 채널 발행 플래그가 false 인 글 전체(최근 생성순)."""
    url, h = _rest(env)
    flag = "is_main_published" if channel == "main" else "is_naver_published"
    r = requests.get(url, params={flag: "eq.false", "select": ARTICLE_COLS, "order": "created_at.desc"},
                     headers=h, timeout=30)
    r.raise_for_status()
    return r.json()


def channel_locked(article, channel):
    """이 채널이 이미 접수·승인됐는가 — 그러면 키트는 쓸모가 없다(원안 변경 불가)."""
    return any(r.get("channel") == channel and r.get("status") in ("submitted", "approved")
               for r in (article.get("ad_reviews") or []))


def naver_only(article):
    """네이버 단독 글인가 — 본진판(main_website_markdown)이 비어 있다(draft_insert meta.naver_only, SH16).
    본진 키트를 만들지 않고, 네이버 조립본에 본진 링크(📄)를 붙이지 않는다(없는 페이지)."""
    return not (article.get("main_website_markdown") or "").strip()


# ── 이름·해시 ────────────────────────────────────────────────
def issue_label(slug):
    try:
        n = json.load(open(ISSUES_JSON, encoding="utf-8")).get(slug)
    except FileNotFoundError:
        n = None
    return f"{n}호" if isinstance(n, int) else slug


def title_label(title, slug):
    """알림 표기 — **글 제목을 앞에, 호수는 뒤 괄호로만**(로버트 2026-09-30 16:33). 제목은 「 — 」 앞 머리말만.
    제목이 없으면 호수(또는 slug)만. 키트 파일명(MMDD_N호_채널)은 이 규칙과 무관하게 그대로다."""
    head = re.split(r"\s+[—–-]\s+", (title or "").strip())[0].strip()
    issue = issue_label(slug)
    if not head:
        return issue
    return f"{head} ({issue})" if issue != slug else head


def kit_basename(slug, channel, now=None):
    now = now or datetime.now(KST)
    return f"{now:%m%d}_{issue_label(slug)}_{CH_LABEL[channel]}"


KIT_INPUTS = (
    os.path.join("src", "lib", "brand.ts"),
    os.path.join("configs", "sources.json"),
    os.path.join("scripts", "pams_kit.py"),
    # 본진 캡처기 — 바뀌면 캡처 PDF 가 달라진다(PAMS2: 접힌 FAQ 펼침). 본진 키트만 이 검사를 쓴다(pams_auto.needs_main_kit).
    os.path.join("scripts", "pams-print.mjs"),
)


def kit_is_stale(zip_path, root=ROOT, inputs=KIT_INPUTS):
    """키트 zip 이 brand.ts · sources.json · pams_kit.py 최종 변경보다 오래됐는가.
    원고가 같아도 이 셋이 바뀌면 키트 내용(연락처·인증 기간·출처)이 낡는다 — 낡은 키트로 신청서를 채우지 않는다."""
    try:
        z = os.path.getmtime(zip_path)
    except OSError:
        return True
    return any(os.path.exists(p) and os.path.getmtime(p) > z for p in (os.path.join(root, i) for i in inputs))


def content_hash(article, channel):
    """원고 해시 — 키트 내용을 바꾸는 필드만. 바뀌면 키트를 다시 만든다."""
    if channel == "main":
        keys = ["title", "category", "summary", "key_points", "remodeling_bridge", "raw_source_name",
                "main_website_markdown"]
    else:
        keys = ["naver_title", "raw_source_name", "naver_blog_content"]
    canon = json.dumps({k: article.get(k) for k in keys}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def sanitize_posting_title(t):
    """AdReviewPanel.sanitizePostingTitle 과 같은 규칙 — PAMS 게시명 금지 특수문자 제거."""
    t = re.sub(r"[\"'?&—–]", "", t or "")
    return re.sub(r"\s{2,}", " ", t).strip()


def posting_title(article, channel):
    # 반송(rejected) 행의 게시명은 쓰지 않는다 — 보완에서 제목을 고치면 옛 게시명이 키트·캡처 파일명에
    # 남는다(RV42 2026-11-16 실측: seq 699198 반송 ① 제목 교체 후에도 「연금보험 소득공제는…」이 나옴).
    rows = [r for r in (article.get("ad_reviews") or [])
            if r.get("channel") == channel and r.get("posting_title") and r.get("status") != "rejected"]
    rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    if rows:
        return rows[0]["posting_title"].strip(), "ad_reviews.posting_title"
    base = article.get("title") if channel == "main" else (article.get("naver_title") or article.get("title"))
    return sanitize_posting_title(base), ("title" if channel == "main" else "naver_title") + " 정리"


def safe_filename(name):
    return re.sub(r'[\\/:*?"<>|]', "", name).strip().rstrip(".")


def evidence_for(article, channel):
    """본문(해당 채널)·출처 줄에 자료명이 나오는 대장 항목 → 증빙 파일."""
    body = article.get("main_website_markdown" if channel == "main" else "naver_blog_content") or ""
    flat = re.sub(r"\s+", "", body + (article.get("raw_source_name") or ""))
    srcs = json.load(open(SOURCES_JSON, encoding="utf-8"))["sources"]
    hit = [s for s in srcs if s.get("title") and re.sub(r"\s+", "", s["title"]) in flat]
    if not hit:
        raise KitError("본문에서 configs/sources.json 의 자료명을 찾지 못했습니다 — 증빙 없이 접수할 수 없습니다")
    out = []
    for s in hit:
        f = s.get("evidence_file")
        p = os.path.join(EVIDENCE_DIR, f or "")
        if not f or not os.path.exists(p):
            raise KitError(f"증빙 원문 파일이 없습니다 — {f} (compliance/evidence/)")
        out.append((s, p))
    return out


BASIS_LINE = re.compile(r"[을를]\s*근거로")


def source_titles_in(text, srcs):
    """text 에 나오는 sources.json 자료명(공백 무시) — 순수 함수(테스트 대상)."""
    flat = re.sub(r"\s+", "", text or "")
    return [s["title"] for s in srcs if s.get("title") and re.sub(r"\s+", "", s["title"]) in flat]


def basis_lines(text):
    """「이 글은 ○○의 「자료명」(연도)를 근거로 …」 줄 — 자료명(「」)이 든 줄만 센다(「증권과 약관을 근거로」 같은 말은 빼고)."""
    return [ln.strip() for ln in (text or "").split("\n") if BASIS_LINE.search(ln) and "「" in ln]


def check_naver_basis(naver, main=None, raw_source_name="", srcs=None):
    """🔴 CP1(2026-10-26) — 법인 계약 네이버판이 본진(5956)의 근거 문장 없이 공급돼 pams_auto 가 키트를 못 만들었다.
    네이버판 생성·저장 전에 막는다. → 실패 사유 목록(빈 목록 = 통과). 순수 함수(테스트 대상).
      ① 네이버 본문(+출처 줄)에 sources.json 자료명이 하나도 없음 — 증빙 없이 접수할 수 없다(evidence_for 와 같은 판정)
      ② 본진에 근거 문장이 있는데 네이버에 없음 — 문장 위치·형식은 본진과 같게(건강검진판처럼)
      ③ 본진이 인용한 자료명이 네이버에서 빠짐"""
    if srcs is None:
        with open(SOURCES_JSON, encoding="utf-8") as fp:
            srcs = json.load(fp)["sources"]
    fails = []
    have = source_titles_in((naver or "") + (raw_source_name or ""), srcs)
    if not have:
        fails.append("네이버 본문에 configs/sources.json 자료명이 하나도 없습니다(근거 문장 0)")
    if main:
        if basis_lines(main) and not basis_lines(naver):
            fails.append("본진에는 근거 문장(「…」를 근거로)이 있는데 네이버 본문에는 없습니다 — 본진 문장을 그대로 옮기세요: "
                         + basis_lines(main)[0][:160])
        miss = [t for t in source_titles_in(main, srcs) if t not in have]
        if miss:
            fails.append("본진이 인용한 자료명이 네이버 본문에 없습니다 — " + " / ".join(miss))
    return fails


def source_line(s):
    if s.get("review_source_line"):
        return s["review_source_line"]
    # 수동 값이 없으면 기본 {org}_{title}_{published}. — title 은 sources.json 정본(원문 제목) 그대로. src/lib/source-line.ts 와 같은 형식.
    return f"{s['org']}_{s['title']}_{s.get('published', '')}."


def main_location(slug):
    """본진 게시위치 — 발행 전이라도 확정 URL(slug 는 발행 뒤 바뀌지 않는다)."""
    return f"{SITE_ORIGIN}/news/{slug}"


def kit_lines(slug, channel, title, title_from, sources, files, content_hash_=None):
    """PAMS 접수 문자열(.txt) 줄 — robert-os pams_apply 가 「게시명:」「게시위치:」「규격:」 줄을 읽는다(형식 고정: test_pams_kit)."""
    head = [
        f"[PAMS 접수 문자열] {issue_label(slug)} · {CH_LABEL[channel]} · {slug}",
        "",
        f"게시명: {title}",
        f"  (출처: {title_from} · 금지 특수문자 ' ? \" & 제거)",
    ]
    if channel == "main":
        head += [f"게시위치: {main_location(slug)}"] + ([f"규격: {MAIN_SPEC}"] if MAIN_SPEC.strip() else [])
    if channel == "naver":
        head += [f"게시위치: {NAVER_BLOG}"]
    head += [f"광고형태: {AD_FORM[channel]}", "", "증빙 자료명 (작성기관명, 자료명, 기준년도, 발표연도):"]
    tail = []
    if content_hash_:   # 심의본 = 게시본 대조용(scripts/review_lock.py) — 접수되면 이 값이 ad_reviews.notes 로 옮겨진다
        tail = ["", f"원고해시: sha256 {content_hash_}"]
    # 「← …」 꼬리는 robert-os pams_apply.zip목록 이 떼고 읽는다(파일 이름만 대조)
    listed = [f"- {fn}" + ("  ← 비공개 상태 증빙(광고시안 아님)" if fn.endswith(PRIVATE_PROOF_SUFFIX) else "") for fn in files]
    return head + [f"- {s}" for s in sources] + ["", "zip 안 파일:"] + listed + tail


# ── 로컬 서버 ────────────────────────────────────────────────
class LocalServer:
    def __init__(self, base_url=None, port=3939, log=print):
        self.base = base_url.rstrip("/") if base_url else f"http://localhost:{port}"
        self.port = port
        self.proc = None
        self.own = not base_url
        self.log = log

    def __enter__(self):
        if self.own:
            self.log(f"· 로컬 서버 기동(next dev :{self.port}) …")
            self.proc = subprocess.Popen(
                f"npx next dev -p {self.port}", cwd=ROOT, shell=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
            deadline = time.time() + 300
            while time.time() < deadline:
                try:
                    if requests.get(self.base + "/robots.txt", timeout=5).status_code < 500:
                        break
                except requests.RequestException:
                    pass
                time.sleep(2)
            else:
                self.__exit__(None, None, None)
                raise KitError("로컬 서버가 5분 안에 뜨지 않았습니다")
        return self

    def __exit__(self, *a):
        if self.proc and self.proc.poll() is None:
            if os.name == "nt":
                subprocess.run(f"taskkill /PID {self.proc.pid} /T /F", shell=True, creationflags=NO_WINDOW,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                self.proc.send_signal(signal.SIGTERM)


def preview_url(server, env, slug):
    token = env.get("PREVIEW_SECRET", "")
    if not token:
        raise KitError("PREVIEW_SECRET 가 .env.local 에 없습니다")
    return f"{server.base}/preview/news/{slug}?token={urllib.parse.quote(token)}"


def gate(url):
    """어드민 잠금과 같은 판정 — /preview 서버 게이트 화면을 본다. 첫 컴파일은 오래 걸린다."""
    r = requests.get(url, timeout=300)
    if r.status_code != 200:
        raise KitError(f"미리보기 응답 {r.status_code} — slug·PREVIEW_SECRET 확인")
    html = r.text
    if GATE_TEXT in html:
        m = re.search(r"<b>(\d+)(?:<!-- -->)?건</b>", html)
        raise KitError(f"컴플라이언스 확인이 끝나지 않았습니다 — 남은 {m.group(1) if m else '?'}건. "
                       "어드민 [컴플라이언스] 모달에서 확인을 끝낸 뒤 다시 실행하세요", gate=True)
    return html


def ensure_puppeteer(log=print):
    ok = subprocess.run('node -e "import(\'puppeteer\').then(()=>process.exit(0),()=>process.exit(1))"',
                        cwd=ROOT, shell=True, creationflags=NO_WINDOW).returncode == 0
    if not ok:
        log("· puppeteer 설치(npm install --no-save — CI 와 같은 방식) …")
        if subprocess.run("npm install --no-save puppeteer", cwd=ROOT, shell=True, creationflags=NO_WINDOW,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0:
            raise KitError("puppeteer 설치 실패")


def capture_to_pdf(src, dst):
    ext = os.path.splitext(src)[1].lower()
    if ext == ".pdf":
        shutil.copyfile(src, dst)
        return
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        raise KitError(f"캡처 형식을 모릅니다 — {ext} (pdf/png/jpg)")
    from PIL import Image
    Image.open(src).convert("RGB").save(dst, "PDF", resolution=150.0)


_ALNUM = re.compile(r"[^0-9A-Za-z가-힣]")
_IMG_MARKER = re.compile(r"^\[이미지\s*[①②③④⑤⑥⑦⑧⑨⑩0-9]*\]$")


def first_body_line(body):
    """원고(naver_blog_content)의 첫 본문 줄 — 사진 자리표시·빈 줄은 건너뛴다."""
    for ln in (body or "").splitlines():
        s = ln.strip()
        if s and not _IMG_MARKER.match(s):
            return s
    return ""


def capture_problems(page1, full, title, body):
    """네이버 비공개 글 PDF(크롬 인쇄본) 대조 — 순수 함수. 문제 문장 목록(없으면 []).

    🔴 2026-10-01 7호: 제목 끝에 마침표가 붙고 본문 첫 줄(따옴표 문장)이 빠진 채 PDF 가 들어왔는데
    zip 은 그대로 만들어졌다. 사람이 보고서로 잡았다 — 이제 기계가 막는다.
    ① 첫 장 맨 앞 = 제목 그대로(공백만 무시). 제목 뒤에 문장부호가 더 붙어 있으면 불일치.
    ② 원고 첫 본문 줄이 PDF 어딘가에 있어야 한다(글자·숫자만 비교 — 인쇄본은 띄어쓰기가 깨진다).
    """
    out = []
    want = re.sub(r"\s+", "", title or "")
    head = re.sub(r"\s+", "", page1 or "")
    shown = re.sub(r"\s+", " ", (page1 or "").strip())[:len(title or "") + 12]
    if not want:
        out.append("원고 제목(naver_title)이 비어 있어 대조할 수 없습니다")
    elif not head.startswith(want):
        out.append(f"제목 불일치: 기대 「{title}」 / 실제 「{shown}」")
    elif re.match(r"[.。!?…,·:;~\-—–]", head[len(want):len(want) + 1] or "x"):
        out.append(f"제목 불일치: 기대 「{title}」 / 실제 「{title}{head[len(want)]}」(끝 문장부호)")
    first = first_body_line(body)
    if first and _ALNUM.sub("", first) not in _ALNUM.sub("", full or ""):
        out.append(f"본문 첫 줄 누락: 「{first}」")
    return out


def check_capture(pdf_path, title, body, log=print):
    """네이버 캡처 PDF 를 원고와 대조한다. 문제면 KitError(zip 을 만들지 않는다). 그림 캡처는 글자가 없어 건너뛴다."""
    if os.path.splitext(pdf_path)[1].lower() != ".pdf":
        log("  · 그림 캡처라 제목·첫 줄 대조를 건너뜀(PDF 로 저장하면 자동 대조)")
        return
    from pypdf import PdfReader
    pages = PdfReader(pdf_path).pages
    texts = [(p.extract_text() or "") for p in pages]
    if not "".join(texts).strip():
        raise KitError("PDF 에서 글자를 읽지 못했습니다 — 네이버 글을 크롬 [인쇄 → PDF 로 저장] 으로 다시 저장하세요")
    bad = capture_problems(texts[0] if texts else "", "".join(texts), title, body)
    if bad:
        raise KitError(" · ".join(bad) + " — 비공개 글을 고친 뒤 다른 이름(예: N호_수정.pdf)으로 다시 저장하세요")


# ── 키트 ────────────────────────────────────────────────────
PROPOSAL_EXT = (".pdf", ".png", ".jpg", ".jpeg", ".hwp", ".hwpx")
# 🔴 네이버 비공개 상태 증빙 — 10/25 연금·건강검진 네이버 반송 「비공개 상태임이 확인되도록 캡처 또는 비공개 증빙자료」.
#    크롬 인쇄 PDF 머리에는 「비공개」 표시가 안 나온다 → 블로그 화면 상단 캡처(png)를 zip 에 같이 넣는다(광고시안 아님).
PRIVATE_PROOF_SUFFIX = "_비공개게시 확인.png"
PROOF_EXT = (".png", ".jpg", ".jpeg", ".webp")


def proof_name(title):
    return safe_filename(title) + PRIVATE_PROOF_SUFFIX


def proposal_files(names):
    """zip 안 파일 이름 → 광고시안(증빙 대장 configs/sources.json 의 evidence_file · 비공개 증빙이 아닌 문서·그림)."""
    with open(SOURCES_JSON, encoding="utf-8") as fp:
        evid = {s.get("evidence_file") for s in json.load(fp)["sources"] if s.get("evidence_file")}
    return [n for n in names if os.path.basename(n) not in evid and not os.path.basename(n).endswith(PRIVATE_PROOF_SUFFIX)
            and os.path.splitext(n)[1].lower() in PROPOSAL_EXT]


def copy_proof(src, dst):
    """비공개 증빙 그림 → dst(.png). png 는 그대로, jpg·webp 는 png 로 바꾼다."""
    ext = os.path.splitext(src)[1].lower()
    if ext not in PROOF_EXT:
        raise KitError(f"비공개 증빙 형식을 모릅니다 — {ext} (png/jpg)")
    if ext == ".png":
        shutil.copyfile(src, dst)
        return
    from PIL import Image
    Image.open(src).save(dst, "PNG")


def check_zip_members(names):
    """🔴 광고시안은 zip 안에 하나만. 2026-10-01 10호 네이버 반송 원문 「광고시안 2개이므로 하나만 올려주세요」
    (손으로 묶은 0930.zip 에 시안이 둘 들어갔다). 증빙은 몇 개든 된다."""
    p = proposal_files(names)
    if len(p) != 1:
        raise KitError(f"광고시안은 zip 안에 하나만 — 지금 {len(p)}개: {', '.join(p) or '없음'} "
                       "(10호 네이버 반송 「광고시안 2개이므로 하나만 올려주세요」)")
    return p[0]


def check_zip(path):
    """이미 만들어진 zip(손으로 묶은 것 포함)을 검사한다 → 시안 파일 이름. 문제면 KitError."""
    with zipfile.ZipFile(path) as z:
        return check_zip_members([i.filename for i in z.infolist() if not i.is_dir()])


def build_kit(env, article, channel, capture=None, server=None, out_dir=KIT_DIR, now=None, log=print, proof=None):
    """키트를 만든다. 게이트·증빙·캡처 문제면 KitError (파일은 하나도 남기지 않는다).
    server 를 주면 그 서버를 쓰고, 없으면 로컬 next dev 를 띄웠다 끈다.
    네이버는 proof(블로그 화면 상단 「비공개」가 보이는 캡처 그림)가 필수 — zip 에 <제목>_비공개게시 확인.png 로 들어간다."""
    slug = article["slug"]
    # 🔴 주제 중복 검사(2026-09-30) — 이미 있는 글·TOPIC-BANK ✅ 와 겹치면 키트를 만들지 않는다(관제탑 지시라도).
    import topic_guard
    topic_guard.guard_article(env, article, channel)
    if channel == "naver" and not capture:
        raise KitError("네이버 키트는 캡처 파일이 필요합니다")
    if capture and not os.path.exists(capture):
        raise KitError(f"캡처 파일이 없습니다 — {capture}")
    if channel == "naver" and not (proof and os.path.exists(proof)):
        raise KitError("네이버 키트는 비공개 상태 증빙 그림(png)이 필요합니다 — 글 상단 「비공개」 표시가 보이는 캡처"
                       "(10/25 반송 「비공개 상태임이 확인되도록 캡처 또는 비공개 증빙자료」)")
    if channel == "naver":   # 🔴 제목·첫 줄이 원고와 다르면 서버를 띄우기 전에 멈춘다
        check_capture(capture, article.get("naver_title") or "", article.get("naver_blog_content") or "", log)
    title, title_from = posting_title(article, channel)
    evid = evidence_for(article, channel)
    base = kit_basename(slug, channel, now)
    os.makedirs(out_dir, exist_ok=True)

    with tempfile.TemporaryDirectory() as stage:
        pdf_path = os.path.join(stage, safe_filename(title) + ".pdf")
        own = server is None
        srv = LocalServer(log=log) if own else server
        if own:
            srv.__enter__()
        try:
            url = preview_url(srv, env, slug)
            html = gate(url)  # 🔴 두 채널 모두 같은 게이트 — 통과 전에는 아무 파일도 만들지 않는다
            if channel == "main":
                if BLANK_REVIEW not in html:
                    raise KitError("미리보기에 공란 심의필 줄(제_____호)이 없습니다 — 제출용 화면이 아닙니다")
                ensure_puppeteer(log)
                rc = subprocess.run(["node", PRINT_JS, url, pdf_path], cwd=ROOT, creationflags=NO_WINDOW,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
                if rc == 3:
                    raise KitError("컴플라이언스 확인이 끝나지 않았습니다(인쇄 단계에서 재확인)", gate=True)
                if rc != 0 or not os.path.exists(pdf_path):
                    raise KitError(f"인쇄 PDF 생성 실패(rc={rc})")
        finally:
            if own:
                srv.__exit__(None, None, None)

        if channel == "naver":
            capture_to_pdf(capture, pdf_path)
            copy_proof(proof, os.path.join(stage, proof_name(title)))
        for _, p in evid:
            shutil.copyfile(p, os.path.join(stage, os.path.basename(p)))

        files = sorted(os.listdir(stage))
        check_zip_members(files)   # 🔴 광고시안 하나 + 증빙 — 둘이 되면 반송이다
        zip_path = os.path.join(out_dir, base + ".zip")
        tmp_zip = zip_path + ".part"
        with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as z:
            for fn in files:
                z.write(os.path.join(stage, fn), fn)
        os.replace(tmp_zip, zip_path)

    lines = kit_lines(slug, channel, title, title_from, [source_line(s) for s, _ in evid], files,
                      content_hash(article, channel))
    txt_path = os.path.join(out_dir, base + ".txt")
    open(txt_path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return {"zip": zip_path, "txt": txt_path, "name": base + ".zip", "title": title,
            "slug": slug, "channel": channel, "article_title": article.get("title"),
            "sources": [source_line(s) for s, _ in evid], "files": files,
            "hash": content_hash(article, channel)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("channel", choices=["main", "naver", "threads", "kakao"])
    ap.add_argument("--capture")
    ap.add_argument("--proof", help="naver: 글 상단 「비공개」 표시가 보이는 캡처(png/jpg) — 필수")
    ap.add_argument("--base-url")
    ap.add_argument("--body", help="스레드 본문 파일(threads). 기본 assets/threads/drafts/<slug>/body.txt")
    ap.add_argument("--reply-phrase", help="첫 댓글 문구(threads). 기본 문구는 pams_threads.REPLY_PHRASE")
    ap.add_argument("--photo", action="append", help="threads: 사진(여러 번, 게시 순서). 키트에 넣어 심의받는다")
    ap.add_argument("--stage", action="store_true",
                    help="threads: 준비 id 로 card-news/threads/<id>/ 에 body·사진을 미리 올린다(ad_reviews 는 안 만든다)")
    ap.add_argument("--name", help="threads: 키트 파일 이름(확장자 없이). 기본 MMDD_N호_스레드 — 같은 글 두 건이면 구분 이름을 준다")
    ap.add_argument("--prep-id", help="threads --stage: 이미 쓰던 준비 id 폴더를 다시 쓴다")
    ap.add_argument("--tag", help="threads: 주제 태그 1개(# 없이). 접수 원고 끝에 넣어 함께 심의받는다 — 예: 간병")
    ap.add_argument("--submitted", metavar="ZIP",
                    help="threads: PAMS 접수 뒤 — 그 키트의 body/reply 를 Storage 에 올리고 notes 에 해시 기록")
    if len(sys.argv) == 3 and sys.argv[1] == "--check-zip":   # 손으로 묶은 zip 검사: python scripts/pams_kit.py --check-zip <zip>
        try:
            print(f"통과 — 광고시안 1개: {check_zip(sys.argv[2])}")
        except KitError as e:
            print(f"❌ {e}")
            sys.exit(1)
        return
    a = ap.parse_args()
    env = load_env()
    try:
        if a.channel == "kakao":   # KC1 — slug 는 premium_articles 가 아니라 assets/kakao/drafts/<slug>
            import pams_kakao
            kit = pams_kakao.build_kakao_kit(env, a.slug)
            print(open(kit["txt"], encoding="utf-8").read())
            print(f"✅ {kit['zip']}\n✅ {kit['txt']}")
            return
        art = fetch_article(env, a.slug)
        server = LocalServer(a.base_url) if a.base_url else None
        if a.channel == "threads":
            import pams_threads as th
            if a.submitted:
                print(th.upload_submitted(env, art, a.submitted))
                return
            kit = th.build_threads_kit(env, art, body_path=a.body, phrase=a.reply_phrase, server=server,
                                       photos=a.photo, stage_upload=a.stage,
                                       name=a.name, prep_id=a.prep_id, tag=a.tag)
        else:
            kit = build_kit(env, art, a.channel, capture=a.capture, server=server, proof=a.proof)
    except KitError as e:
        print(f"\n⛔ {e}\n   키트를 만들지 않았습니다.", file=sys.stderr)
        sys.exit(3 if e.gate else 1)
    print(open(kit["txt"], encoding="utf-8").read())
    print(f"✅ {kit['zip']}\n✅ {kit['txt']}")
    tidy(env)


def tidy(env, log=print):
    """키트를 만든 뒤 승인 끝난 키트를 _접수완료\\ 로 옮긴다(scripts/pams_folder_tidy.py). 실패해도 키트는 그대로."""
    try:
        import pams_folder_tidy
        pams_folder_tidy.run(env, do_apply=True, log=log)
    except Exception as e:
        log(f"PAMS 폴더 정리 실패(키트는 정상): {type(e).__name__}: {str(e)[:120]}")


if __name__ == "__main__":
    main()
