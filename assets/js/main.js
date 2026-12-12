/* ==========================================================================
   차콜노트 CHARCOAL NOTE — v4 UI 훅
   1) 모바일 상세 필터 접기/펼치기
   2) 전환 링크 클릭 이벤트 분리 — original_click / alternative_click (GA4 gtag)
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

  /* ---------------------------------------------------------------- 2. 클릭 이벤트 분리 */
  /* data-track-category 값으로 GA4 이벤트 이름을 나눈다.
     - original    → original_click    (원착장 버튼: 쿠팡 파트너스 링크)
     - alternative → alternative_click (대체 상품 버튼·링크) */
  var EVENT_NAME = {
    original: "original_click",
    alternative: "alternative_click",
    affiliate: "affiliate_click",
    "affiliate-alternative": "alternative_click"
  };

  function eventNameFor(category) {
    return EVENT_NAME[category] || "affiliate_click";
  }

  function track(payload) {
    var eventName = eventNameFor(payload.category);
    try {
      if (typeof window.gtag === "function") {
        window.gtag("event", eventName, {
          event_category: payload.category,
          event_label: payload.label,
          link_url: payload.url,
          link_domain: payload.domain,
          destination: payload.destination,
          transport_type: "beacon",
          non_interaction: false
        });
      }
      window.dataLayer = window.dataLayer || [];
      window.dataLayer.push({
        event: eventName,
        click_type: payload.category,
        event_category: payload.category,
        event_label: payload.label,
        click_destination: payload.destination,
        link_url: payload.url
      });
    } catch (e) {
      /* 추적 실패가 링크 이동을 막지 않도록 조용히 무시 */
    }
  }

  function domainOf(url) {
    try {
      return new URL(url, window.location.href).hostname.replace(/^www\./, "");
    } catch (e) {
      return "";
    }
  }

  document.addEventListener("click", function (ev) {
    var a = ev.target.closest ? ev.target.closest("[data-track-category]") : null;
    if (!a) return;
    track({
      action: a.getAttribute("data-track-action") || "click",
      category: a.getAttribute("data-track-category") || "affiliate",
      label: a.getAttribute("data-track-label") || "",
      destination: a.getAttribute("data-track-destination") || "",
      url: a.getAttribute("href") || "",
      domain: domainOf(a.getAttribute("href") || "")
    });
  });

  /* 외부 스크립트(애드센스·GA4)가 없어도 추적 큐가 쌓이도록 준비 */
  window.__charcoalNoteTrack = track;
})();
