/* ==========================================================================
   차콜노트 CHARCOAL NOTE — v5 UI 훅
   1) 모바일 상세 필터 접기/펼치기
   2) 제휴 버튼 클릭 전용 GA4 이벤트
      - 원상품/공식 버튼  → click_original_product
      - 대체템/추천 버튼  → click_alternative_product
      버튼 HTML의 data-track(이벤트명)·data-track-category(original|alternative)를
      document 위임(capture)으로 잡아 gtag('event', …)로 보낸다.
   확인용: 주소 끝에 ?ga_debug=1 을 붙이면 debug_mode 파라미터가 함께 전송되어
      GA4 관리 > DebugView 에서 클릭 이벤트를 실시간으로 볼 수 있다.
   ========================================================================== */
(function () {
  "use strict";

  /* ---------------------------------------------------------------- 1. 필터 토글 */
  function setExpanded(bar, btn, open) {
    var more = document.getElementById(btn.getAttribute("aria-controls") || "filterMore");
    bar.classList.toggle("expanded", open);
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    var text = btn.querySelector(".ft-text");
    if (text) text.textContent = open ? "상세 필터 접기" : "상세 필터 열기";
    if (more) more.setAttribute("aria-hidden", open ? "false" : "true");
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest(".filter-toggle") : null;
    if (!btn) return;
    var bar = btn.closest(".filterbar");
    if (!bar) return;
    setExpanded(bar, btn, !bar.classList.contains("expanded"));
  });

  document.addEventListener("DOMContentLoaded", function () {
    var btn = document.querySelector(".filter-toggle");
    var bar = btn && btn.closest(".filterbar");
    if (btn && bar) setExpanded(bar, btn, false);
  });

  /* ---------------------------------------------------------------- 2. 제휴 버튼 클릭 이벤트 */
  /* data-track-category 값 → GA4 이벤트 이름 (data-track 속성이 있으면 그 값을 우선한다) */
  var EVENT_NAME = {
    original: "click_original_product",
    alternative: "click_alternative_product"
  };
  var KNOWN_EVENT = {
    click_original_product: "original",
    click_alternative_product: "alternative"
  };

  function categoryOf(el) {
    var raw = (el.getAttribute("data-track-category") || "").trim().toLowerCase();
    if (raw === "alternative" || raw === "alternative_product" || raw === "affiliate-alternative") return "alternative";
    if (raw === "original" || raw === "original_product" || raw === "affiliate") return "original";
    var explicit = (el.getAttribute("data-track") || "").trim();
    return KNOWN_EVENT[explicit] || "";
  }

  function eventNameFor(el, category) {
    var explicit = (el.getAttribute("data-track") || "").trim();
    if (KNOWN_EVENT[explicit]) return explicit;
    return EVENT_NAME[category] || EVENT_NAME.original;
  }

  function parseUrl(href) {
    try {
      return new URL(href, window.location.href);
    } catch (e) {
      return null;
    }
  }

  function clean(text, max) {
    return String(text == null ? "" : text).replace(/\s+/g, " ").trim().slice(0, max || 100);
  }

  function wantsDebug() {
    try {
      return /(?:^|[?&])ga_debug=1(?:&|$)/.test(window.location.search);
    } catch (e) {
      return false;
    }
  }

  /* gtag 호출 1회 = GA4 hit 1회. gtag이 없으면(광고차단 등) 큐에 남겨 두어
     뒤늦게 로드된 gtag이 처리할 수 있게 한다. */
  function send(name, params) {
    if (typeof window.gtag === "function") {
      window.gtag("event", name, params);
      return true;
    }
    window.__charcoalNoteQueue = window.__charcoalNoteQueue || [];
    window.__charcoalNoteQueue.push({ name: name, params: params });
    return false;
  }

  function track(el) {
    var category = categoryOf(el);
    if (!category) return null;
    var name = eventNameFor(el, category);
    var href = el.getAttribute("href") || "";
    var url = parseUrl(href);
    var external = !!url && url.host !== window.location.host;
    var label = el.getAttribute("data-track-label") || el.textContent || "";
    var params = {
      page_location: window.location.href,
      page_title: document.title,
      page_path: window.location.pathname,
      link_url: url ? url.href : href,
      link_domain: url ? url.hostname.replace(/^www\./, "") : "",
      outbound: external,
      product_type: category,
      product_label: clean(label, 100),
      placement: clean(el.getAttribute("data-track-placement") || "", 60),
      destination: clean(el.getAttribute("data-track-destination") || "", 60),
      transport_type: "beacon"
    };
    if (window.charcoalNoteGA4) params.send_to = window.charcoalNoteGA4;
    if (wantsDebug()) params.debug_mode = true;
    var sent = send(name, params);
    return { event: name, params: params, sent: sent };
  }

  function trackedFrom(node) {
    if (!node || !node.closest) return null;
    var el = node.closest("[data-track-category],[data-track]");
    if (!el) return null;
    return categoryOf(el) ? el : null;
  }

  /* capture 단계에서 잡아, 링크 이동이나 다른 스크립트의 stopPropagation과 무관하게 전송한다. */
  document.addEventListener("click", function (ev) {
    var el = trackedFrom(ev.target);
    if (!el) return;
    track(el);
  }, true);

  /* 휠클릭(가운데 버튼)·보조 클릭도 같은 이벤트로 집계 */
  document.addEventListener("auxclick", function (ev) {
    if (ev.button !== 1) return;
    var el = trackedFrom(ev.target);
    if (!el) return;
    track(el);
  }, true);

  /* 수동 확인·테스트용 훅 */
  window.__charcoalNoteTrack = track;
  window.__charcoalNoteEvents = EVENT_NAME;
})();
