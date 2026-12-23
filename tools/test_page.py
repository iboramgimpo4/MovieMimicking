#!/usr/bin/env python3
"""MovieMimicking 페이지를 Playwright 로 검증한다 (로컬·라이브 공용).

  python3 tools/test_page.py http://127.0.0.1:8911/ local
  python3 tools/test_page.py https://iboramgimpo4.github.io/MovieMimicking/ live

확인: 200 응답, 3파트 42문장·핵심 표현 12개, YouTube 임베드(s3Co3y--8gY),
      3단계 자동(0.70× → 쉼 → 0.85× → 쉼 → 1.00×)의 상태 전환·playbackRate·currentTime 증가,
      일시정지/계속/멈추기, 단일 속도 모드, 쉼 시간 OFF, 해석 토글(전체·개별),
      파트 이동, 파트/전체 연속 연습, 핵심 표현 재생, 콘솔 오류 0건, 4xx/5xx 0건,
      가로 넘침 0건 (데스크톱 1280×900, 모바일 390×844), 스크린샷 촬영.
"""
import json
import os
import sys
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "screenshots")
SYSROOT = "/workspace/work/sysroot"
os.environ.setdefault("LD_LIBRARY_PATH", SYSROOT + "/usr/lib/x86_64-linux-gnu:" + SYSROOT + "/lib/x86_64-linux-gnu")

from playwright.sync_api import sync_playwright  # noqa: E402

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8911/"
PREFIX = sys.argv[2] if len(sys.argv) > 2 else "local"
with open(os.path.join(ROOT, "data", "scenes.json"), encoding="utf-8") as f:
    DATA = json.load(f)
SCENE = DATA["scenes"][0]
PART_LINES = [p["lines"] for p in SCENE["parts"]]
N_LINES = sum(len(x) for x in PART_LINES)
N_EXPR = len(SCENE["expressions"])
EXPECT_YT = "https://www.youtube.com/embed/s3Co3y--8gY"
EXPECT_YT_WATCH = "https://www.youtube.com/watch?v=s3Co3y--8gY"
AUDIO_BASE = urllib.parse.urljoin(URL if URL.endswith("/") else URL + "/", "assets/audio/inside-out-dinner/")

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("  PASS " if ok else "  FAIL ") + name + ((" — " + str(detail)) if detail and not ok else ""), flush=True)


def dbg(page):
    return page.evaluate("window.__mmDebug()")


def clear_events(page):
    page.evaluate("window.__mmEvents.length = 0")


def events(page):
    return page.evaluate("window.__mmEvents")


def wait_event(page, pred, timeout=40000, poll=70):
    start = time.time()
    while (time.time() - start) * 1000 < timeout:
        for e in events(page):
            if pred(e):
                return e
        page.wait_for_timeout(poll)
    return None


def wait_line_done(page, line_id, timeout=40000):
    return wait_event(page, lambda e: e.get("type") == "line-done" and e.get("lineId") == line_id, timeout)


def shot(page, name):
    path = os.path.join(SHOTS, f"{PREFIX}-{name}.png")
    page.screenshot(path=path)
    return path


def shot_el(locator, name):
    path = os.path.join(SHOTS, f"{PREFIX}-{name}.png")
    locator.screenshot(path=path)
    return path


def stage_events(evs, line_id):
    return [e for e in evs if e.get("lineId") == line_id and e.get("type") in ("audio", "rest", "line-done")]


def scenario_auto_3step(page, line_id, prefix_label=""):
    """한 문장을 3단계 자동으로 재생해 0.70× → 쉼 → 0.85× → 쉼 → 1.00× 를 확인한다."""
    clear_events(page)
    sel = f"#line-{line_id} .line-en"
    page.locator(f"#line-{line_id}").evaluate("el => el.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(350)
    page.locator(sel).click()

    e1 = wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == line_id and abs(e.get("rate", 0) - 0.7) < 1e-6, 5000)
    check(prefix_label + "클릭 → 0.70× 1단계 시작", e1 is not None, e1)
    page.wait_for_timeout(350)
    d1 = dbg(page)
    page.wait_for_timeout(500)
    d2 = dbg(page)
    check(prefix_label + "1단계 playbackRate=0.70·currentTime 증가",
          abs(d1["rate"] - 0.7) < 1e-6 and d2["rate"] == d1["rate"] and d2["currentTime"] > d1["currentTime"] + 0.12 and not d1["audioPaused"],
          (round(d1["currentTime"], 3), round(d2["currentTime"], 3), d1["rate"]))
    check(prefix_label + "1단계 진행 바 0~100% 갱신", 0 <= d1["pct"] <= 100 and d2["pct"] >= d1["pct"] and d2["pct"] > 0, (d1["pct"], d2["pct"]))

    r1 = wait_event(page, lambda e: e.get("type") == "rest" and e.get("lineId") == line_id, 8000)
    check(prefix_label + "쉼 시간 진입 (따라 말하기)", r1 is not None and r1.get("sec", 0) >= 1.2, r1)
    page.wait_for_timeout(220)
    cls = page.locator(f"#line-{line_id}").get_attribute("class") or ""
    txt = page.locator(f"#line-{line_id} .state-text").inner_text()
    check(prefix_label + "쉼 상태 표시(resting 클래스· 따라 말하세요)",
          "resting" in cls and "따라 말하세요" in txt, (cls, txt))
    return r1


def main():
    os.makedirs(SHOTS, exist_ok=True)
    print(f"== {URL} ({PREFIX}) ==", flush=True)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"])

        # ───────────── Desktop ─────────────
        ctx = b.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        errs, bad = [], []
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
        page.on("response", lambda r: bad.append(f"{r.status} {r.url}") if r.status >= 400 else None)

        resp = page.goto(URL, wait_until="networkidle")
        check("200 OK", resp.status == 200, f"{resp.status} {URL}")
        page.wait_for_function("document.documentElement.dataset.app === 'ready'", timeout=8000)
        check("제목", "Movie Mimicking" in page.title() and "인사이드 아웃" in page.title(), page.title())
        check("문장 카드 42개", page.locator(".line").count() == N_LINES, page.locator(".line").count())
        check("파트 3개", page.locator(".part-panel").count() == 3 and page.locator(".part-tab").count() == 3,
              (page.locator(".part-tab").count()))
        check("파트별 문장 수 6/12/24",
              [page.locator(f"#panel-{p['id']} .line").count() for p in SCENE["parts"]] == [len(x) for x in PART_LINES],
              [page.locator(f"#panel-{p['id']} .line").count() for p in SCENE["parts"]])
        check("핵심 표현 12개", page.locator(".expr").count() == N_EXPR, page.locator(".expr").count())

        # YouTube
        yt_src = page.locator("#ytFrame").get_attribute("src")
        check("YouTube iframe = s3Co3y--8gY", yt_src == EXPECT_YT, yt_src)
        yt_link = page.locator("#ytLink").get_attribute("href")
        check("원본 링크 = s3Co3y--8gY", yt_link == EXPECT_YT_WATCH, yt_link)
        box = page.locator("#ytFrame").bounding_box()
        check("YouTube iframe 크기(16:9)", box and box["width"] > 500 and box["height"] > 280, box)
        frames = [f.url for f in page.frames]
        check("YouTube 임베드 프레임 로드", any("youtube.com/embed/s3Co3y--8gY" in u for u in frames), frames[:4])
        check("상단 문장이 트리밍된 대본 시작(So! How was the first day of school?)",
              "How was the first day of school?" in page.locator("#line-p1-01 .en-text").inner_text()
              and page.locator("#line-p2-01 .en-text").inner_text().startswith("Something's definitely going on."),
              page.locator("#line-p1-01 .en-text").inner_text())
        last_line = page.locator("#panel-p3 .line").last
        check("마지막 문장이 Well, that was a disaster.", "Well, that was a disaster." in last_line.inner_text()
              and "gatinha" not in page.locator("#partPanels").inner_text(), last_line.locator(".en-text").inner_text())
        ow = page.evaluate("document.documentElement.scrollWidth")
        check("데스크톱 가로 넘침 없음", ow <= 1280, ow)

        shot(page, "01-desktop-top")
        shot_el(page.locator(".video-card"), "02-desktop-video")

        page.locator("#partTabs").scroll_into_view_if_needed()
        page.wait_for_timeout(350)
        shot(page, "03-desktop-script-part1")

        # ── 3단계 자동: p1-02 (1.92초, 짧은 문장) ──
        r1 = scenario_auto_3step(page, "p1-02", "3단계: ")
        shot(page, "05-desktop-rest-countdown")
        # 0.7× 듣는 중 스크린샷을 위해 새로 시작해서 1단계 중간에 찍는다
        clear_events(page)
        page.locator("#line-p1-01 .line-en").scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        page.locator("#line-p1-01 .line-en").click()
        wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-01", 4000)
        page.wait_for_timeout(1200)
        dp = dbg(page)
        chip_on = page.locator("#line-p1-01 .chip-rate.on").inner_text()
        check("듣는 중 표시(0.70× 칩 활성·상태 문구)",
              abs(dp["rate"] - 0.7) < 1e-6 and "0.70×" in page.locator("#line-p1-01 .state-text").inner_text() and "0.70×" in chip_on,
              (page.locator("#line-p1-01 .state-text").inner_text(), chip_on))
        shot(page, "04-desktop-listening-0.70x")
        page.locator("#stopBtn").click()
        page.wait_for_timeout(250)
        check("멈추기 → 정지·lines 초기화", not dbg(page)["playing"] and dbg(page)["activeLineId"] is None
              and page.locator("#stopBtn").is_hidden() and page.locator("#pauseBtn").is_hidden(),
              dbg(page))

        # 이어서 p1-02의 나머지 0.85·1.00 단계와 완료 이벤트 확인
        clear_events(page)
        page.locator("#line-p1-02 .line-en").click()
        wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-02" and abs(e.get("rate", 0) - 0.85) < 1e-6, 12000)
        d3 = dbg(page)
        check("2단계 playbackRate=0.85", abs(d3["rate"] - 0.85) < 1e-6 and d3["stage"] == 2, (d3["rate"], d3["stage"]))
        wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-02" and abs(e.get("rate", 0) - 1.0) < 1e-6, 12000)
        d4 = dbg(page)
        check("3단계 playbackRate=1.00", abs(d4["rate"] - 1.0) < 1e-6 and d4["stage"] == 3, (d4["rate"], d4["stage"]))
        page.wait_for_timeout(500)
        d5 = dbg(page)
        check("3단계 currentTime 증가", d5["currentTime"] > d4["currentTime"], (d4["currentTime"], d5["currentTime"]))
        done_ev = wait_line_done(page, "p1-02", 8000)
        check("문장 완료(line-done)", done_ev is not None, done_ev)
        page.wait_for_timeout(250)
        seq = [(e["type"], e.get("rate")) for e in stage_events(events(page), "p1-02")]
        check("이벤트 순서 0.70→쉼→0.85→쉼→1.00→완료",
              seq == [("audio", 0.7), ("rest", None), ("audio", 0.85), ("rest", None), ("audio", 1.0), ("line-done", None)], seq)
        check("완료 표시(✅)", page.locator("#line-p1-02").evaluate("el => el.classList.contains('done')")
              and "완료" in page.locator("#line-p1-02 .state-text").inner_text(),
              page.locator("#line-p1-02 .state-text").inner_text())

        # ── 해석 토글 (전체 + 개별) ──
        page.locator("#line-p1-01").scroll_into_view_if_needed()
        check("해석 기본 보임", page.locator("#line-p1-01 .line-ko").is_visible())
        page.locator("#koToggle").click()
        page.wait_for_timeout(200)
        check("전체 해석 가리기 → ko 숨김", not dbg(page)["koOn"] and not page.locator("#line-p1-01 .line-ko").is_visible()
              and page.locator("body").evaluate("el => el.classList.contains('hide-ko')"))
        page.locator("#koToggle").click()
        page.wait_for_timeout(200)
        check("전체 해석 보기 → 다시 보임", dbg(page)["koOn"] and page.locator("#line-p1-01 .line-ko").is_visible())
        page.locator("#line-p1-01 .ko-eye").click()
        page.wait_for_timeout(150)
        check("개별 문장 해석 가리기", not page.locator("#line-p1-01 .line-ko").is_visible()
              and page.locator("#line-p1-02 .line-ko").is_visible())
        page.locator("#line-p1-01 .ko-eye").click()
        page.wait_for_timeout(150)
        check("개별 문장 해석 보이기", page.locator("#line-p1-01 .line-ko").is_visible())

        # ── 단일 속도 모드 0.85×만 ──
        clear_events(page)
        page.locator("#modeSeg button[data-mode='0.85']").click()
        check("모드 전환 → 0.85×만", dbg(page)["mode"] == "0.85")
        page.locator("#line-p1-03 .line-en").click()
        wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-03", 4000)
        page.wait_for_timeout(350)
        m1 = dbg(page)
        page.wait_for_timeout(450)
        m2 = dbg(page)
        check("0.85×만: playbackRate=0.85·currentTime 증가", abs(m1["rate"] - 0.85) < 1e-6 and m2["currentTime"] > m1["currentTime"] + 0.1,
              (m1["rate"], m1["currentTime"], m2["currentTime"]))
        done3 = wait_line_done(page, "p1-03", 12000)
        seq3 = [(e["type"], e.get("rate")) for e in stage_events(events(page), "p1-03")]
        check("0.85×만: 한 번만 재생하고 완료", done3 is not None and seq3 == [("audio", 0.85), ("line-done", None)], seq3)
        page.locator("#modeSeg button[data-mode='auto']").click()
        check("모드 3단계 자동 복귀", dbg(page)["mode"] == "auto")

        # ── 따라 말하기 쉼 시간 OFF ──
        clear_events(page)
        page.locator("#restToggle").click()
        check("쉼 시간 OFF 토글", dbg(page)["restOn"] is False)
        page.locator("#line-p1-04 .line-en").scroll_into_view_if_needed()
        page.wait_for_timeout(150)
        page.locator("#line-p1-04 .line-en").click()
        done4 = wait_line_done(page, "p1-04", 30000)
        seq4 = [(e["type"], e.get("rate")) for e in stage_events(events(page), "p1-04")]
        check("쉼 OFF: 0.70→0.85→1.00 쉼 없이 연속", done4 is not None
              and seq4 == [("audio", 0.7), ("audio", 0.85), ("audio", 1.0), ("line-done", None)], seq4)
        page.locator("#restToggle").click()
        check("쉼 시간 ON 복귀", dbg(page)["restOn"] is True)

        # ── 일시정지 / 계속하기 / 멈추기 ──
        clear_events(page)
        page.locator("#line-p1-05 .line-en").scroll_into_view_if_needed()
        page.wait_for_timeout(150)
        page.locator("#line-p1-05 .line-en").click()
        wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-05", 4000)
        page.wait_for_timeout(650)
        check("재생 중 일시정지·멈추기 버튼 표시", page.locator("#pauseBtn").is_visible() and page.locator("#stopBtn").is_visible())
        page.locator("#pauseBtn").click()
        page.wait_for_timeout(200)
        p1 = dbg(page)
        page.wait_for_timeout(600)
        p2 = dbg(page)
        check("일시정지: paused·audio 정지·currentTime 멈춤",
              p1["paused"] and p1["audioPaused"] and abs(p2["currentTime"] - p1["currentTime"]) < 0.05,
              (p1["paused"], p1["audioPaused"], p1["currentTime"], p2["currentTime"]))
        check("계속하기 버튼 문구", "계속" in page.locator("#pauseBtn").inner_text(), page.locator("#pauseBtn").inner_text())
        page.locator("#pauseBtn").click()
        page.wait_for_timeout(500)
        p3 = dbg(page)
        check("계속하기: 일시정지 해제·currentTime 다시 증가", (not p3["paused"]) and (not p3["audioPaused"])
              and p3["currentTime"] > p2["currentTime"] + 0.15, (p3["paused"], p3["currentTime"]))
        page.locator("#stopBtn").click()
        page.wait_for_timeout(250)
        p4 = dbg(page)
        check("멈추기: 재생 종료·UI 초기화", (not p4["playing"]) and p4["activeLineId"] is None
              and page.locator("#pauseBtn").is_hidden() and page.locator("#stopBtn").is_hidden()
              and not page.locator("#line-p1-05").evaluate("el => el.classList.contains('playing')")
              and page.locator("#line-p1-05 .state-text").inner_text() == "눌러서 듣고 따라 말해요",
              p4)
        seq5 = [e["type"] for e in events(page)]
        check("pause → resume → stop 이벤트 기록", "pause" in seq5 and "resume" in seq5 and seq5[-1] == "stop", seq5)

        # ── 파트 이동 ──
        page.locator(".part-tab[data-part='p2']").click()
        page.wait_for_timeout(200)
        check("Part 2 탭 → Part 2 패널 보임", dbg(page)["partId"] == "p2"
              and page.locator("#panel-p2").is_visible() and not page.locator("#panel-p1").is_visible())
        check("Part 2 12문장", page.locator("#panel-p2 .line").count() == 12, page.locator("#panel-p2 .line").count())
        page.locator(".part-tab[data-part='p3']").click()
        page.wait_for_timeout(200)
        check("Part 3 탭 → Part 3 패널 보임(24문장)", dbg(page)["partId"] == "p3"
              and page.locator("#panel-p3").is_visible() and page.locator("#panel-p3 .line").count() == 24,
              page.locator("#panel-p3 .line").count())
        page.locator("#panel-p3 .part-head").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        shot(page, "06-desktop-part3")
        ow2 = page.evaluate("document.documentElement.scrollWidth")
        check("데스크톱 가로 넘침 없음(Part 3)", ow2 <= 1280, ow2)

        # ── 핵심 표현 ──
        page.locator("#exprGrid").scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        shot(page, "07-desktop-expressions")
        clear_events(page)
        page.locator("#expr-e01 .expr-play[data-rate='1']").click()
        wait_event(page, lambda e: e.get("type") == "expr" and e.get("exprId") == "e01", 3000)
        page.wait_for_timeout(1000)
        ex1 = dbg(page)
        check("표현 듣기: e01 재생·playbackRate 1.0·currentTime 증가",
              ex1["activeExprId"] == "e01" and abs(ex1["rate"] - 1.0) < 1e-6 and ex1["currentTime"] > 0.3
              and "inside-out-dinner/exp-e01.mp3" in ex1["src"], (ex1["activeExprId"], ex1["rate"], ex1["currentTime"], ex1["src"]))
        shot_el(page.locator("#exprGrid"), "08-desktop-expression-playing")
        exd = wait_event(page, lambda e: e.get("type") == "expr-done" and e.get("exprId") == "e01", 8000)
        check("표현 듣기 완료", exd is not None and "잘 들었어요" in page.locator("#expr-e01 .state-text").inner_text(),
              page.locator("#expr-e01 .state-text").inner_text())
        clear_events(page)
        page.locator("#expr-e02 .expr-play[data-rate='0.7']").click()
        wait_event(page, lambda e: e.get("type") == "expr" and e.get("exprId") == "e02", 3000)
        page.wait_for_timeout(400)
        ex2 = dbg(page)
        check("표현 천천히(0.7×): playbackRate 0.7", ex2["activeExprId"] == "e02" and abs(ex2["rate"] - 0.7) < 1e-6,
              (ex2["activeExprId"], ex2["rate"]))
        wait_event(page, lambda e: e.get("type") == "expr-done" and e.get("exprId") == "e02", 8000)
        # 예문 듣기 → 해당 문장으로 이동 + 재생
        clear_events(page)
        page.locator("#expr-e06 .expr-example").click()
        ev_line = wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p3-04", 5000)
        check("표현 예문 듣기 → p3-04 문장 재생·Part 3 자동 전환",
              ev_line is not None and dbg(page)["activeLineId"] == "p3-04" and dbg(page)["partId"] == "p3",
              (ev_line, dbg(page)["activeLineId"], dbg(page)["partId"]))
        page.wait_for_timeout(300)
        check("예문 문장 mp3 재생", "p3-04.mp3" in dbg(page)["src"], dbg(page)["src"])
        page.locator("#stopBtn").click()
        page.wait_for_timeout(200)
        page.locator(".part-tab[data-part='p1']").click()
        page.wait_for_timeout(200)

        # ── 파트 연속 연습 (3단계 자동: 첫 문장 완료 후 다음 문장으로 넘어감) ──
        clear_events(page)
        page.locator("#panel-p1 .part-head").scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        page.locator(".part-play[data-part='p1']").click()
        first_audio = wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-01", 4000)
        check("파트 연속: p1-01 시작·대기열 6문장", first_audio is not None and dbg(page)["queueLength"] == 6
              and "문장 1/6" in page.locator("#nowLabel").inner_text(),
              (first_audio, dbg(page)["queueLength"], page.locator("#nowLabel").inner_text()))
        d1 = wait_line_done(page, "p1-01", 30000)
        d2 = wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-02", 6000)
        check("파트 연속: p1-01 완료 후 p1-02 자동 진행", d1 is not None and d2 is not None)
        page.wait_for_timeout(300)
        check("연속 진행 표시(문장 2/6·nowbar)", "문장 2/6" in page.locator("#nowLabel").inner_text()
              and dbg(page)["activeLineId"] == "p1-02", page.locator("#nowLabel").inner_text())
        page.locator("#stopBtn").click()
        page.wait_for_timeout(250)
        check("파트 연속 멈추기", not dbg(page)["playing"] and dbg(page)["activeLineId"] is None)

        # ── 전체 연속 연습 (1.0× 빠른 모드로 42문장 자동 진행 확인) ──
        page.locator("#modeSeg button[data-mode='1.0']").click()
        clear_events(page)
        page.locator("#playAllBtn").click()
        a1 = wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-01", 4000)
        check("전체 연속: 42문장 대기열 시작", a1 is not None and dbg(page)["queueLength"] == 42
              and abs(a1.get("rate", 0) - 1.0) < 1e-6, (dbg(page)["queueLength"], a1))
        done_a = wait_line_done(page, "p1-01", 12000)
        a2 = wait_event(page, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-02", 4000)
        page.wait_for_timeout(300)
        check("전체 연속: 다음 문장 자동 진행·진행률 표시",
              done_a is not None and a2 is not None and "문장 2/42" in page.locator("#nowLabel").inner_text()
              and page.locator("#nowPct").inner_text().endswith("%"),
              (page.locator("#nowLabel").inner_text(), page.locator("#nowPct").inner_text()))
        page.locator("#stopBtn").click()
        page.wait_for_timeout(200)
        page.locator("#modeSeg button[data-mode='auto']").click()
        page.locator("#playAllBtn").scroll_into_view_if_needed()
        page.wait_for_timeout(100)

        check("데스크톱 콘솔 오류 0건", not errs, errs[:6])
        check("데스크톱 4xx/5xx 0건", not bad, bad[:6])
        ctx.close()

        # ───────────── Mobile 390×844 ─────────────
        m = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                          user_agent=("Mozilla/5.0 (Linux; Android 13; SM-S911N) AppleWebKit/537.36 "
                                      "(KHTML, like Gecko) Chrome/120 Mobile Safari/537.36"))
        mp = m.new_page()
        merr, mbad = [], []
        mp.on("console", lambda x: merr.append(x.text) if x.type == "error" else None)
        mp.on("pageerror", lambda e: merr.append("pageerror: " + str(e)))
        mp.on("response", lambda r: mbad.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        mr = mp.goto(URL, wait_until="networkidle")
        check("모바일 200 OK", mr.status == 200, mr.status)
        mp.wait_for_function("document.documentElement.dataset.app === 'ready'", timeout=8000)
        check("모바일 문장 42·표현 12", mp.locator(".line").count() == N_LINES and mp.locator(".expr").count() == N_EXPR,
              (mp.locator(".line").count(), mp.locator(".expr").count()))
        ow = mp.evaluate("document.documentElement.scrollWidth")
        check("모바일 가로 넘침 없음(상단)", ow <= 390, ow)
        shot(mp, "09-mobile-top")

        # 3단계 자동 재생 (모바일 tap)
        clear_events(mp)
        mp.locator("#line-p1-02 .line-en").scroll_into_view_if_needed()
        mp.wait_for_timeout(350)
        shot(mp, "10-mobile-lines")
        mp.locator("#line-p1-02 .line-en").tap()
        e1 = wait_event(mp, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-02" and abs(e.get("rate", 0) - 0.7) < 1e-6, 5000)
        mp.wait_for_timeout(400)
        md1 = dbg(mp)
        mp.wait_for_timeout(400)
        md2 = dbg(mp)
        check("모바일: 탭 → 0.70× 재생·currentTime 증가", e1 is not None and abs(md1["rate"] - 0.7) < 1e-6
              and md2["currentTime"] > md1["currentTime"] + 0.1 and not md1["audioPaused"],
              (e1, md1["rate"], md1["currentTime"], md2["currentTime"]))
        shot(mp, "11-mobile-listening")
        r1 = wait_event(mp, lambda e: e.get("type") == "rest" and e.get("lineId") == "p1-02", 10000)
        mp.wait_for_timeout(250)
        cls = mp.locator("#line-p1-02").get_attribute("class") or ""
        rest_txt = mp.locator("#line-p1-02 .state-text").inner_text()
        rest_pct = mp.locator("#line-p1-02 .state-pct").inner_text()
        check("모바일: 쉼 시간 표시(따라 말하세요·카운트다운)",
              r1 is not None and "resting" in cls and "따라 말하세요" in rest_txt and "초" in rest_pct,
              (r1, cls, rest_txt, rest_pct))
        shot(mp, "12-mobile-rest-countdown")
        # 0.85 → 1.00 단계 continued
        e2 = wait_event(mp, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-02" and abs(e.get("rate", 0) - 0.85) < 1e-6, 10000)
        e3 = wait_event(mp, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-02" and abs(e.get("rate", 0) - 1.0) < 1e-6, 10000)
        mdone = wait_line_done(mp, "p1-02", 8000)
        mseq = [(e["type"], e.get("rate")) for e in stage_events(events(mp), "p1-02")]
        check("모바일: 0.70→쉼→0.85→쉼→1.00→완료 순서", e2 is not None and e3 is not None and mdone is not None
              and mseq == [("audio", 0.7), ("rest", None), ("audio", 0.85), ("rest", None), ("audio", 1.0), ("line-done", None)], mseq)
        # 일시정지/멈추기
        mp.locator("#line-p1-03 .line-en").scroll_into_view_if_needed()
        mp.wait_for_timeout(250)
        mp.locator("#line-p1-03 .line-en").tap()
        wait_event(mp, lambda e: e.get("type") == "audio" and e.get("lineId") == "p1-03", 4000)
        mp.wait_for_timeout(500)
        mp.locator("#pauseBtn").tap()
        mp.wait_for_timeout(200)
        mpause = dbg(mp)
        check("모바일: 일시정지 동작", mpause["paused"] and mpause["audioPaused"], (mpause["paused"], mpause["audioPaused"]))
        mp.locator("#pauseBtn").tap()
        mp.wait_for_timeout(400)
        mres = dbg(mp)
        check("모바일: 계속하기 동작", (not mres["paused"]) and (not mres["audioPaused"]) and mres["currentTime"] > mpause["currentTime"],
              (mres["paused"], mres["currentTime"]))
        mp.locator("#stopBtn").tap()
        mp.wait_for_timeout(200)
        check("모바일: 멈추기 동작", not dbg(mp)["playing"] and dbg(mp)["activeLineId"] is None)

        # 모바일 모드·해석 토글
        mp.locator("#modeSeg button[data-mode='0.85']").tap()
        check("모바일: 모드 0.85× 전환", dbg(mp)["mode"] == "0.85")
        mp.locator("#modeSeg button[data-mode='auto']").tap()
        mp.locator("#koToggle").tap()
        mp.wait_for_timeout(150)
        check("모바일: 전체 해석 가리기", (not dbg(mp)["koOn"]) and not mp.locator("#line-p1-01 .line-ko").is_visible())
        mp.locator("#koToggle").tap()
        mp.wait_for_timeout(150)
        check("모바일: 전체 해석 보기", dbg(mp)["koOn"] and mp.locator("#line-p1-01 .line-ko").is_visible())

        # 모바일 파트 이동
        mp.locator(".part-tab[data-part='p3']").tap()
        mp.wait_for_timeout(250)
        check("모바일: Part 3 이동·24문장", dbg(mp)["partId"] == "p3" and mp.locator("#panel-p3").is_visible()
              and mp.locator("#panel-p3 .line").count() == 24)
        ow3 = mp.evaluate("document.documentElement.scrollWidth")
        check("모바일 가로 넘침 없음(Part 3)", ow3 <= 390, ow3)
        mp.locator("#panel-p3 .part-head").scroll_into_view_if_needed()
        mp.wait_for_timeout(300)
        shot(mp, "13-mobile-part3")
        # 모바일 핵심 표현
        mp.locator("#exprGrid").scroll_into_view_if_needed()
        mp.wait_for_timeout(400)
        ow4 = mp.evaluate("document.documentElement.scrollWidth")
        check("모바일 가로 넘침 없음(핵심 표현)", ow4 <= 390, ow4)
        shot(mp, "14-mobile-expressions")
        mp.locator("#expr-e03 .expr-play[data-rate='1']").tap()
        wait_event(mp, lambda e: e.get("type") == "expr" and e.get("exprId") == "e03", 3000)
        mp.wait_for_timeout(500)
        mex = dbg(mp)
        check("모바일: 표현 재생", mex["activeExprId"] == "e03" and mex["currentTime"] > 0.1 and "exp-e03.mp3" in mex["src"],
              (mex["activeExprId"], mex["currentTime"], mex["src"]))
        wait_event(mp, lambda e: e.get("type") == "expr-done" and e.get("exprId") == "e03", 8000)

        check("모바일 콘솔 오류 0건", not merr, merr[:6])
        check("모바일 4xx/5xx 0건", not mbad, mbad[:6])
        m.close()
        b.close()

    print(f"\n{sum(results)}/{len(results)} 통과")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
