#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""차콜노트 GA4 제휴 버튼 전용 이벤트 — 전 페이지 전수(훅 배선) 검증.

모든 HTML 페이지의 모든 [data-track] 버튼을 하나씩 클릭해
  · 정확히 1회 gtag('event', …) 가 호출되고
  · 이벤트 이름이 버튼의 data-track 값과 같고
  · params.product_type 이 data-track-category 와 같고
  · params.page_path 가 그 페이지 경로이며 placement 가 채워지는지
확인한다. (실제 마우스 클릭·오버레이 판정은 tools/qa_ga4_clicks.py 담당)
"""
import glob
import json
import os
import re
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8160
BASE = f"http://127.0.0.1:{PORT}/charcoal-note"
OUT = sys.argv[2] if len(sys.argv) > 2 else "qa/ga4_full_sweep.json"

PROBE = """
() => {
  if (!window.__gtagProbeInstalled) {
    window.__gtagProbeInstalled = true;
    window.__gtagProbe = [];
    var orig = window.gtag;
    window.gtag = function () {
      var args = Array.prototype.slice.call(arguments);
      try {
        window.__gtagProbe.push({ cmd: String(args[0]),
          name: args[1] === undefined ? null : String(args[1]),
          params: args[2] ? JSON.parse(JSON.stringify(args[2])) : null });
      } catch (e) {}
      return orig.apply(window, arguments);
    };
    window.addEventListener('click', function (e) {
      var a = e.target && e.target.closest ? e.target.closest('a') : null;
      if (a) e.preventDefault();
    }, true);
  }
  return 'ok';
}
"""

SWEEP = """
() => {
  var out = [];
  var els = Array.prototype.slice.call(document.querySelectorAll('[data-track]'));
  els.forEach(function (el, i) {
    window.__gtagProbe = [];
    try { el.click(); } catch (e) {}
    var evs = window.__gtagProbe.filter(function (p) { return p.cmd === 'event'; });
    out.push({
      index: i,
      tag: el.tagName.toLowerCase(),
      cls: el.getAttribute('class') || '',
      text: (el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 40),
      want: el.getAttribute('data-track'),
      category: el.getAttribute('data-track-category'),
      placement: el.getAttribute('data-track-placement'),
      events: evs.map(function (e) { return e.name; }),
      params: evs.length ? evs[0].params : null,
      href: el.getAttribute('href') || ''
    });
  });
  return out;
}
"""


def main():
    pages = [p for p in sorted(glob.glob("**/*.html", recursive=True))
             if not p.startswith(("qa/", "tools/"))]
    srv = subprocess.Popen([sys.executable, "tools/serve.py", str(PORT)], cwd=".",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(1.2)
    results, fails = [], []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1366, "height": 900})
            page = ctx.new_page()
            for path in pages:
                url = f"{BASE}/{path}"
                page.goto(url, wait_until="load")
                page.wait_for_timeout(400)
                page.evaluate(PROBE)
                rows = page.evaluate(SWEEP)
                page_results = []
                for r in rows:
                    pr = r["params"] or {}
                    checks = {
                        "one_event": r["events"] == [r["want"]],
                        "event_name": r["events"][0] if len(r["events"]) == 1 else r["events"],
                        "product_type": pr.get("product_type") == r["category"],
                        "placement": (pr.get("placement") or "") == (r["placement"] or ""),
                        "page_path": str(pr.get("page_path", "")).endswith("/" + path),
                        "link_url": bool(pr.get("link_url")),
                        "send_to": pr.get("send_to") == "G-G8C84LX3B4",
                    }
                    ok = all(v is True for k, v in checks.items() if k != "event_name")
                    row = {"page": path, **r, "checks": checks, "pass": ok}
                    page_results.append(row)
                    if not ok:
                        fails.append(row)
                results.append({"page": path, "count": len(rows),
                                 "passed": sum(1 for r in page_results if r["pass"]),
                                 "rows": page_results})
                print(f"{path}: {sum(1 for r in page_results if r['pass'])}/{len(rows)} 통과")

            # 키보드(Enter) 활성화도 같은 이벤트로 잡히는지
            page.goto(f"{BASE}/items/dod-paisley-patchwork-padding.html", wait_until="load")
            page.wait_for_timeout(400)
            page.evaluate(PROBE)
            page.evaluate("window.__gtagProbe = []")
            page.locator("#ctaOriginal").focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(250)
            kb = [x["name"] for x in page.evaluate("window.__gtagProbe") if x["cmd"] == "event"]
            print("키보드 Enter 활성화 이벤트:", kb)
            b.close()
    finally:
        srv.terminate()

    total = sum(r["count"] for r in results)
    passed = sum(r["passed"] for r in results)
    data = {"total_buttons": total, "passed": passed, "failed": len(fails),
            "keyboard_enter": kb, "pages": results}
    with open(OUT, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
    print(f"\n전수 {total}개 버튼 중 통과 {passed}개 · 실패 {len(fails)}개")
    for f in fails[:10]:
        print(" FAIL", f["page"], f["placement"], f["events"], f["checks"])
    print("키보드 Enter:", kb, "리포트:", OUT)
    return 0 if not fails else 1


sys.exit(main())
