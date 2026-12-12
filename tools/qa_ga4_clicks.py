#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""차콜노트 GA4 제휴 버튼 전용 이벤트 — Playwright(Chromium) 전수 클릭 검증.

- 데스크톱(1366×900) / 모바일(390×844, 터치) 두 환경
- 홈 카드 · 상세 상단 한 줄 결론 CTA · 대체템 비교표 CTA · 본문 하단 CTA ·
  모바일 하단 고정 듀얼 CTA 바 · 허브 카드 · 비교표(가격 보기) · 원착장 판매처/사진 링크
- 각 클릭마다
    (1) gtag('event', …) 호출 여부와 인자
    (2) window.dataLayer 에 ['event', <이벤트명>] 적재 여부
    (3) 실제 GA4 collect 요청(en=…) 전송 여부(별도 배치 확인)
결과는 JSON 으로 저장하고 표준출력에도 요약한다.
"""
import json
import re
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8130
BASE = f"http://127.0.0.1:{PORT}/charcoal-note"
OUT = sys.argv[2] if len(sys.argv) > 2 else "qa/ga4_click_qa.json"

PROBE_JS = """
() => {
  window.__gtagProbe = [];
  if (window.__gtagProbeInstalled) return 'already';
  window.__gtagProbeInstalled = true;
  var orig = window.gtag;
  window.gtag = function () {
    var args = Array.prototype.slice.call(arguments);
    try {
      window.__gtagProbe.push({
        cmd: String(args[0]),
        name: args[1] === undefined ? null : String(args[1]),
        params: args[2] ? JSON.parse(JSON.stringify(args[2])) : null
      });
    } catch (e) {
      window.__gtagProbe.push({ cmd: String(args[0]), name: args[1] === undefined ? null : String(args[1]), params: null, err: String(e) });
    }
    return orig.apply(window, arguments);
  };
  return 'installed';
}
"""

BLOCK_NAV_JS = """
() => {
  if (window.__navBlocked) return 'already';
  window.__navBlocked = true;
  window.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('a') : null;
    if (a) e.preventDefault();
  }, true);
  return 'blocked';
}
"""

# 이름, URL, 클릭할 선택자, 기대 이벤트, 기대 placement, 기대 product_type
CLICKS = [
    # ---- 데스크톱: 홈
    ("d-home-card-original", "index.html", '[data-track-placement="card_original"]',
     "click_original_product", "card_original", "original"),
    ("d-home-card-alt", "index.html", '[data-track-placement="card_alternative"]',
     "click_alternative_product", "card_alternative", "alternative"),
    ("d-home-compare-table", "index.html", '[data-track-placement="compare_table"]',
     "click_original_product", "compare_table", "original"),
    # ---- 데스크톱: 상세
    ("d-item-conclusion-original", "items/dod-paisley-patchwork-padding.html",
     '#ctaOriginal', "click_original_product", "conclusion_original", "original"),
    ("d-item-conclusion-alt", "items/dod-paisley-patchwork-padding.html",
     '#ctaAlternative', "click_alternative_product", "conclusion_alternative", "alternative"),
    ("d-item-alt-table", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="alt_table"]', "click_alternative_product", "alt_table", "alternative"),
    ("d-item-buy-original", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="buy_original"]', "click_original_product", "buy_original", "original"),
    ("d-item-buy-alt", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="buy_alternative"]', "click_alternative_product", "buy_alternative", "alternative"),
    ("d-item-side-original", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="item_side_original"]', "click_original_product", "item_side_original", "original"),
    ("d-item-original-seller", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="original_seller"]', "click_original_product", "original_seller", "original"),
    ("d-item-image-credit", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="image_credit"]', "click_original_product", "image_credit", "original"),
    # ---- 데스크톱: 허브 · 가이드
    ("d-hub-card-original", "hubs/under-200k.html", '[data-track-placement="hub_card_original"]',
     "click_original_product", "hub_card_original", "original"),
    ("d-hub-card-alt", "hubs/under-200k.html", '[data-track-placement="hub_card_alternative"]',
     "click_alternative_product", "hub_card_alternative", "alternative"),
    ("d-guide-body-cta", "items/under-200k-broadcast-look.html",
     '[data-track-placement="guide_body_cta"]', "click_original_product", "guide_body_cta", "original"),
    ("d-guide-compare-cta", "items/under-200k-broadcast-look.html",
     '[data-track-placement="guide_side_alternative"]', "click_alternative_product",
     "guide_side_alternative", "alternative"),
]

MOBILE_CLICKS = [
    ("m-item-mobile-bar-original", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="mobile_bar_original"]', "click_original_product",
     "mobile_bar_original", "original"),
    ("m-item-mobile-bar-alt", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="mobile_bar_alternative"]', "click_alternative_product",
     "mobile_bar_alternative", "alternative"),
    ("m-item-alt-table", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="alt_table"]', "click_alternative_product", "alt_table", "alternative"),
    ("m-item-buy-original", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="buy_original"]', "click_original_product", "buy_original", "original"),
    ("m-item-buy-alt", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="buy_alternative"]', "click_alternative_product",
     "buy_alternative", "alternative"),
    ("m-home-card-original", "index.html", '[data-track-placement="card_original"]',
     "click_original_product", "card_original", "original"),
    ("m-home-card-alt", "index.html", '[data-track-placement="card_alternative"]',
     "click_alternative_product", "card_alternative", "alternative"),
    ("m-item-original-seller", "items/dod-paisley-patchwork-padding.html",
     '[data-track-placement="original_seller"]', "click_original_product", "original_seller", "original"),
]


def new_page(ctx):
    page = ctx.new_page()
    page.on("pageerror", lambda e: print("  PAGEERROR:", str(e)[:160]))
    return page


def open_page(ctx, path):
    page = new_page(ctx)
    page.goto(f"{BASE}/{path}", wait_until="load")
    page.wait_for_timeout(900)
    page.evaluate(PROBE_JS)
    page.evaluate(BLOCK_NAV_JS)
    page.evaluate("window.__gtagProbe = []")
    return page


def click_and_read(page, selector, click_mode="center"):
    loc = page.locator(selector).first
    loc.scroll_into_view_if_needed()
    page.wait_for_timeout(120)
    if click_mode == "inner":
        # 버튼 안쪽 텍스트(span)를 눌러도 잡히는지 — 이벤트 위임 확인
        loc.locator("span").last.click()
    else:
        loc.click()
    page.wait_for_timeout(350)
    probe = page.evaluate("window.__gtagProbe")
    dl = page.evaluate(
        "Array.from(window.dataLayer || []).filter(function (x) { return x && typeof x.length === 'number' && x[0] === 'event'; }).map(function (x) { return String(x[1]); })"
    )
    return probe, dl


def run_suite(browser, label, ctx_kwargs, clicks):
    ctx = browser.new_context(**ctx_kwargs)
    results = []
    for name, path, sel, want_event, want_placement, want_type in clicks:
        page = open_page(ctx, path)
        try:
            if page.locator(sel).count() == 0:
                results.append({"id": name, "url": path, "selector": sel, "pass": False,
                                "reason": "선택자 없음"})
                page.close()
                continue
            visible = page.locator(sel).first.is_visible()
            mode = "inner" if name.startswith("m-item-mobile-bar-alt") else "center"
            probe, dl = click_and_read(page, sel, mode)
            events = [p for p in probe if p["cmd"] == "event"]
            matched = [p for p in events if p["name"] == want_event]
            params = matched[0]["params"] if matched else (events[0]["params"] if events else None)
            checks = {
                "gtag_event": bool(matched),
                "event_name": matched[0]["name"] if matched else (events[0]["name"] if events else None),
                "only_one_event": len(events) == 1,
                "dataLayer": want_event in dl,
                "placement": (params or {}).get("placement") == want_placement,
                "product_type": (params or {}).get("product_type") == want_type,
                "page_location": str((params or {}).get("page_location", "")).endswith(path),
                "page_path": str((params or {}).get("page_path", "")).endswith("/" + path),
                "link_url": bool((params or {}).get("link_url")),
                "link_domain": bool((params or {}).get("link_domain")),
                "outbound": isinstance((params or {}).get("outbound"), bool),
                "send_to": (params or {}).get("send_to") == "G-G8C84LX3B4",
                "transport": (params or {}).get("transport_type") == "beacon",
            }
            ok = all(v is True for k, v in checks.items() if k not in ("event_name",))
            results.append({"id": name, "env": label, "url": path, "selector": sel, "visible": visible,
                            "event": checks["event_name"], "params": params, "dataLayer": dl,
                            "checks": checks, "pass": ok,
                            "reason": "" if ok else "실패 항목: " + ", ".join(
                                k for k, v in checks.items() if k != "event_name" and v is not True)})
            print(f"[{'PASS' if ok else 'FAIL'}] {label} {name} → {checks['event_name']}"
                  + ("" if ok else "  " + results[-1]["reason"]))
        finally:
            page.close()
    ctx.close()
    return results


def run_transmit_check(browser):
    """실제 GA4 collect 요청에 en=click_original_product / en=click_alternative_product 가 실리는지."""
    ctx = browser.new_context(viewport={"width": 1366, "height": 900})
    page = ctx.new_page()
    hits = []
    page.on("request", lambda r: hits.append(r.url) if "google-analytics.com" in r.url and "collect" in r.url else None)
    page.goto(f"{BASE}/items/dod-paisley-patchwork-padding.html", wait_until="load")
    page.wait_for_timeout(2500)
    page.evaluate(BLOCK_NAV_JS)
    page.locator("#ctaOriginal").click()
    page.wait_for_timeout(8000)
    page.locator('[data-track-placement="alt_table"]').first.click()
    page.wait_for_timeout(8000)
    events = []
    for u in hits:
        m = re.search(r"[?&]en=([^&]+)", u)
        if not m:
            continue
        ev = m.group(1)
        if ev in ("page_view", "click"):
            continue
        events.append({
            "event": ev,
            "tid": (re.search(r"[?&]tid=([^&]+)", u).group(1) if "tid=" in u else ""),
            "dl": (re.search(r"[?&]dl=([^&]+)", u).group(1) if "dl=" in u else ""),
            "has_outbound": "outbound" in u or "ep.outbound" in u,
            "raw_head": u[:380],
        })
    page.screenshot(path="qa/mobile_side_note.png") if False else None
    ctx.close()
    return events


def layout_checks(browser):
    """환경별 CTA 노출 설계 확인 — 데스크톱: 상단 결론 듀얼 CTA 노출/하단 바 숨김,
    모바일: 상단 결론 CTA 숨김/하단 고정 듀얼 바가 대신 노출."""
    out = []
    configs = (
        ("desktop", {"viewport": {"width": 1366, "height": 900}}),
        ("mobile", {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True}),
    )
    for label, kw in configs:
        ctx = browser.new_context(**kw)
        page = ctx.new_page()
        page.goto(f"{BASE}/items/dod-paisley-patchwork-padding.html", wait_until="load")
        page.wait_for_timeout(600)
        conc = page.locator("#ctaOriginal").is_visible()
        bar = page.locator(".mobile-cta").is_visible()
        want = (conc and not bar) if label == "desktop" else (bar and not conc)
        out.append({"env": label, "conclusion_cta_visible": conc,
                    "mobile_bar_visible": bar, "pass": want})
        print(f"[{'PASS' if want else 'FAIL'}] layout {label}: 상단 결론 CTA {conc} · 하단 듀얼 바 {bar}")
        ctx.close()
    return out


def main():
    srv = subprocess.Popen([sys.executable, "tools/serve.py", str(PORT)], cwd=".",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(1.2)
    report = {}
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            print("── 데스크톱 1366×900")
            desk = run_suite(b, "desktop", {"viewport": {"width": 1366, "height": 900}}, CLICKS)
            print("── 모바일 390×844 (터치)")
            mob = run_suite(b, "mobile", {
                "viewport": {"width": 390, "height": 844},
                "device_scale_factor": 3,
                "is_mobile": True,
                "has_touch": True,
                "user_agent": ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                               "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"),
            }, MOBILE_CLICKS)
            print("── 실제 GA4 전송(en=) 확인")
            transmits = run_transmit_check(b)
            for t in transmits:
                print("   en=", t["event"], "tid=", t["tid"], "dl=", t["dl"][:60])
            print("── 환경별 CTA 노출 설계")
            layout = layout_checks(b)
            b.close()
        report = {"desktop": desk, "mobile": mob, "transmit": transmits, "layout": layout,
                  "summary": {
                      "total": len(desk) + len(mob),
                      "passed": sum(1 for r in desk + mob if r["pass"]),
                      "failed": [r["id"] for r in desk + mob if not r["pass"]] + \
                                ["layout_" + r["env"] for r in layout if not r["pass"]],
                      "transmit_events": [t["event"] for t in transmits],
                  }}
        with open(OUT, "w", encoding="utf-8") as fp:
            json.dump(report, fp, ensure_ascii=False, indent=2)
        s = report["summary"]
        print(f"\n총 {s['total']}건 중 통과 {s['passed']}건 · 실패 {len(s['failed'])}건 {s['failed']}")
        print("실제 전송된 이벤트:", s["transmit_events"])
        print("리포트:", OUT)
        return 0 if not s["failed"] else 1
    finally:
        srv.terminate()


sys.exit(main())
