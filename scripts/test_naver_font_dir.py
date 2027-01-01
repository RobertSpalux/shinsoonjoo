"""naver_images 폰트 폴더 후보 순서 시험 — 임시 폴더만 쓴다.

실행: py -3.14 -X utf8 -I scripts/test_naver_font_dir.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import naver_images as ni  # noqa: E402


def touch_all(d):
    os.makedirs(d, exist_ok=True)
    for n in ni._FONT_FILES:
        open(os.path.join(d, n), "wb").close()


def main():
    with tempfile.TemporaryDirectory() as t:
        la = os.path.join(t, "local")
        envdir = os.path.join(t, "envfonts")
        shin = os.path.join(la, "SHIN", "fonts")

        # 후보 순서
        c = ni.font_candidates({"NAVER_FONT_DIR": envdir, "LOCALAPPDATA": la})
        assert c == [envdir, shin, ni._LINUX_FONT_DIR], c

        # 환경변수 없음 + LOCALAPPDATA 6종 있음 → LOCALAPPDATA
        touch_all(shin)
        assert ni.resolve_font_dir({"LOCALAPPDATA": la}) == shin

        # 환경변수 6종 있으면 환경변수 우선
        touch_all(envdir)
        assert ni.resolve_font_dir({"NAVER_FONT_DIR": envdir, "LOCALAPPDATA": la}) == envdir

        # 환경변수 경로가 비어 있으면 다음 후보로
        os.remove(os.path.join(envdir, ni._FONT_FILES[0]))
        assert ni.resolve_font_dir({"NAVER_FONT_DIR": envdir, "LOCALAPPDATA": la}) == shin

        # LOCALAPPDATA 가 6종 미만이면 건너뛰기(모두 없으면 첫 후보)
        os.remove(os.path.join(shin, ni._FONT_FILES[0]))
        got = ni.resolve_font_dir({"LOCALAPPDATA": la})
        assert got in (ni._LINUX_FONT_DIR, shin), got
    print("OK")


if __name__ == "__main__":
    main()
