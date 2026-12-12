/* ==========================================================================
   차콜노트 — 공통 스크립트 (외부 라이브러리 없음)
   1) 모바일 내비  2) 메인 필터  3) 구매 체크리스트 저장
   4) 리뷰 영상 지연 로드  5) 애드센스 슬롯 마운트
   ========================================================================== */
(function () {
  "use strict";

  /* ---------------- 1. 내비게이션 ---------------- */
  function initNav() {
    var toggle = document.querySelector(".nav-toggle");
    var nav = document.querySelector(".site-nav");
    if (!toggle || !nav) return;
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
    nav.addEventListener("click", function (e) {
      if (e.target.tagName === "A") nav.classList.remove("open");
    });
  }

  /* ---------------- 2. 메인 필터 ---------------- */
  function initFilters() {
    if (!document.getElementById("filter")) return;
    if (!document.querySelectorAll("[data-card]").length) return;

    var cards = Array.prototype.slice.call(document.querySelectorAll("[data-card]"));
    var state = { program: "all", person: "all", situation: "all", category: "all", band: "all", q: "" };
    var ATTR = {
      program: "data-programs",
      person: "data-people",
      situation: "data-situations",
      category: "data-category",
      band: "data-band"
    };
    var summary = document.getElementById("filterSummary");
    var emptyTriggers = document.querySelectorAll("[data-empty-trigger]");

    function norm(s) { return (s || "").toLowerCase().replace(/\s+/g, " "); }

    function matches(card) {
      var multi = ["program", "person", "situation"];
      for (var k = 0; k < multi.length; k++) {
        var key = multi[k];
        if (state[key] === "all") continue;
        var raw = (card.getAttribute(ATTR[key]) || "").split(" ");
        if (raw.indexOf(state[key]) === -1) return false;
      }
      if (state.category !== "all" && card.getAttribute("data-category") !== state.category) return false;
      if (state.band !== "all" && card.getAttribute("data-band") !== state.band) return false;
      if (state.q) {
        var hay = norm(card.getAttribute("data-text"));
        var words = norm(state.q).split(" ").filter(Boolean);
        for (var i = 0; i < words.length; i++) {
          if (hay.indexOf(words[i]) === -1) return false;
        }
      }
      return true;
    }

    function render() {
      var shown = 0;
      cards.forEach(function (card) {
        var ok = matches(card);
        card.hidden = !ok;
        if (ok) shown++;
      });

      // 섹션 단위 빈 상태
      emptyTriggers.forEach(function (grid) {
        var any = Array.prototype.slice.call(grid.querySelectorAll("[data-card]")).some(function (c) { return !c.hidden; });
        var empty = grid.querySelector(".empty-state");
        if (empty) empty.hidden = any;
      });

      if (summary) {
        var label = [];
        ["program", "person", "situation", "category", "band"].forEach(function (key) {
          if (state[key] === "all") return;
          var chip = document.querySelector('.chip[data-key="' + key + '"][data-value="' + state[key] + '"]');
          var txt = chip ? chip.textContent.replace(/[0-9]+$/, "").trim() : state[key];
          label.push(txt);
        });
        summary.innerHTML = "조건에 맞는 착장 아이템 <b>" + shown + "개</b>" +
          (state.q ? " · 검색어 “" + escapeHtml(state.q) + "”" : "") +
          (label.length ? " · " + label.join(" / ") : "") +
          (shown === cards.length ? "" : ' <button type="button" data-reset>필터 초기화</button>');
        var reset = summary.querySelector("[data-reset]");
        if (reset) reset.addEventListener("click", resetAll);
      }
      // 칩 카운트 갱신
      document.querySelectorAll("[data-count-for]").forEach(function (el) {
        var key = el.getAttribute("data-count-for");
        var val = el.getAttribute("data-count-value");
        var attr = ATTR[key] || ("data-" + key);
        var n = val === "all" ? cards.length : cards.filter(function (c) {
          var raw = c.getAttribute(attr) || "";
          return raw.split(" ").indexOf(val) !== -1;
        }).length;
        el.textContent = n;
      });
    }

    function escapeHtml(s) {
      return String(s).replace(/[&<>"']/g, function (c) {
        return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
      });
    }

    function resetAll() {
      state = { program: "all", person: "all", situation: "all", category: "all", band: "all", q: "" };
      document.querySelectorAll(".chip[data-key]").forEach(function (c) {
        c.setAttribute("aria-pressed", c.getAttribute("data-value") === "all" ? "true" : "false");
      });
      var input = document.getElementById("filterSearch");
      if (input) input.value = "";
      render();
    }

    document.querySelectorAll(".chip[data-key]").forEach(function (chip) {
      chip.addEventListener("click", function () {
        var key = chip.getAttribute("data-key");
        var val = chip.getAttribute("data-value");
        state[key] = val;
        document.querySelectorAll('.chip[data-key="' + key + '"]').forEach(function (c) {
          c.setAttribute("aria-pressed", c === chip ? "true" : "false");
        });
        render();
      });
    });

    var input = document.getElementById("filterSearch");
    if (input) {
      var t;
      input.addEventListener("input", function () {
        clearTimeout(t);
        t = setTimeout(function () { state.q = input.value.trim(); render(); }, 120);
      });
      input.addEventListener("search", function () { state.q = input.value.trim(); render(); });
    }

    render();
  }

  /* ---------------- 3. 체크리스트 (localStorage) ---------------- */
  function initChecklist() {
    var box = document.querySelector(".checklist[data-slug]");
    if (!box) return;
    var slug = box.getAttribute("data-slug");
    var key = "charcoalnote.checklist." + slug;
    var items = Array.prototype.slice.call(box.querySelectorAll('input[type="checkbox"]'));
    var saved = [];
    try { saved = JSON.parse(localStorage.getItem(key) || "[]"); } catch (e) { saved = []; }

    items.forEach(function (cb) {
      cb.checked = saved.indexOf(cb.value) !== -1;
      cb.addEventListener("change", function () {
        var on = items.filter(function (c) { return c.checked; }).map(function (c) { return c.value; });
        try { localStorage.setItem(key, JSON.stringify(on)); } catch (e) {}
        paint();
      });
    });

    function paint() {
      var done = items.filter(function (c) { return c.checked; }).length;
      var pct = items.length ? Math.round((done / items.length) * 100) : 0;
      var counter = box.querySelector(".checklist-progress");
      var bar = box.querySelector(".bar i");
      if (counter) counter.textContent = done + " / " + items.length + " 완료";
      if (bar) bar.style.width = pct + "%";
    }
    paint();
  }

  /* ---------------- 4. 유튜브 리뷰 지연 임베드 ---------------- */
  function initVideo() {
    document.querySelectorAll("[data-video-id]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var id = btn.getAttribute("data-video-id");
        var frame = btn.parentNode;
        if (!id || !frame) return;
        var iframe = document.createElement("iframe");
        iframe.src = "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(id) + "?autoplay=1&rel=0";
        iframe.title = btn.getAttribute("data-video-title") || "제품 리뷰 영상";
        iframe.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture";
        iframe.allowFullscreen = true;
        frame.innerHTML = "";
        frame.appendChild(iframe);
      });
    });
  }

  /* ---------------- 5. 애드센스 ---------------- */
  function initAds() {
    var slots = document.querySelectorAll(".ad-slot[data-client][data-slot]");
    var live = Array.prototype.slice.call(slots).filter(function (s) {
      return s.getAttribute("data-client") && s.getAttribute("data-slot");
    });
    if (!live.length) return;
    if (!document.querySelector('script[src*="adsbygoogle.js"]')) {
      var script = document.createElement("script");
      script.async = true;
      script.src = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=" +
        encodeURIComponent(live[0].getAttribute("data-client"));
      script.crossOrigin = "anonymous";
      document.head.appendChild(script);
    }

    live.forEach(function (slot) {
      var ins = document.createElement("ins");
      ins.className = "adsbygoogle";
      ins.style.display = "block";
      ins.setAttribute("data-ad-client", slot.getAttribute("data-client"));
      ins.setAttribute("data-ad-slot", slot.getAttribute("data-slot"));
      ins.setAttribute("data-ad-format", "auto");
      ins.setAttribute("data-full-width-responsive", "true");
      var body = slot.querySelector(".ad-body") || slot;
      body.innerHTML = "";
      body.appendChild(ins);
      slot.setAttribute("data-state", "live");
      try { (window.adsbygoogle = window.adsbygoogle || []).push({}); } catch (e) {}
    });
  }

  function boot() {
    initNav();
    initFilters();
    initChecklist();
    initVideo();
    initAds();
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
