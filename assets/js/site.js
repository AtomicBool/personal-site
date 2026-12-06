(function () {
  "use strict";

  var SITE = window.SITE || {};
  var docEl = document.documentElement;
  var reduced = window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ------------------------------------------------------------------ theme */
  document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var next = docEl.dataset.theme === "dark" ? "light" : "dark";
      docEl.dataset.theme = next;
      try { localStorage.setItem("theme", next); } catch (e) { /* ignore */ }
    });
  });

  /* ------------------------------------------------------------- back to top */
  var back = document.querySelector("[data-backtop]");
  if (back) {
    var onScroll = function () {
      back.classList.toggle("is-visible", window.scrollY > 420);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    back.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: reduced ? "auto" : "smooth" });
    });
  }

  /* ----------------------------------------------------------------- search */
  var indexPromise = null;

  function loadIndex() {
    /* data/search-{lang}.js sets window.SEARCH_INDEX. Loading it with a
       <script> instead of fetch means search also works when the HTML is
       opened directly via file://. */
    if (Array.isArray(window.SEARCH_INDEX)) {
      return Promise.resolve(window.SEARCH_INDEX);
    }
    if (!SITE.searchIndexUrl) {
      return Promise.resolve([]);
    }
    if (!indexPromise) {
      indexPromise = fetch(SITE.searchIndexUrl, { credentials: "same-origin" })
        .then(function (res) {
          if (!res.ok) throw new Error("search index: " + res.status);
          return res.json();
        })
        .catch(function () { return []; });
    }
    return indexPromise;
  }

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function highlight(text, query) {
    text = String(text == null ? "" : text);
    query = String(query == null ? "" : query);
    if (!query) return esc(text);
    var lower = text.toLowerCase();
    var q = query.toLowerCase();
    var out = "";
    var i = 0;
    var idx;
    while ((idx = lower.indexOf(q, i)) !== -1) {
      out += esc(text.slice(i, idx));
      out += "<mark>" + esc(text.slice(idx, idx + q.length)) + "</mark>";
      i = idx + q.length;
    }
    out += esc(text.slice(i));
    return out;
  }

  function normalize(value) {
    return String(value == null ? "" : value).toLowerCase();
  }

  function SearchBox(el) {
    var input = el.querySelector(".search-input");
    var panel = el.querySelector(".search-panel");
    var results = el.querySelector(".search-results");
    if (!input || !panel || !results) return;

    var items = [];
    var active = -1;
    var open = false;
    var seq = 0;
    var strings = SITE.strings || {};

    function setOpen(value) {
      open = value;
      panel.hidden = !value;
      if (!value) active = -1;
    }

    function rowHtml(item, query) {
      var meta = [item.date_display].concat(item.tags || []).join(" · ");
      return '<a class="search-result" href="' + SITE.root + item.url + '">' +
        '<span class="sr-title">' + highlight(item.title, query) + "</span>" +
        '<span class="sr-meta">' + esc(meta) + "</span>" +
        (item.excerpt
          ? '<span class="sr-excerpt">' + highlight(item.excerpt, query) + "</span>"
          : "") +
        "</a>";
    }

    function markActive() {
      var nodes = results.querySelectorAll(".search-result");
      nodes.forEach(function (node, i) {
        node.classList.toggle("is-active", i === active);
      });
      if (active >= 0 && nodes[active]) {
        nodes[active].scrollIntoView({ block: "nearest" });
      }
    }

    function renderList(list, query, heading) {
      items = list;
      active = -1;
      var html = heading
        ? '<div class="search-panel-head">' + esc(heading) + "</div>"
        : "";
      if (!list.length) {
        html += '<div class="search-empty">' +
          esc(query ? strings.noResults : strings.empty) + "</div>";
      } else {
        html += list.map(function (item) {
          return rowHtml(item, query);
        }).join("");
      }
      results.innerHTML = html;
      markActive();
    }

    function search(query) {
      return loadIndex().then(function (index) {
        var q = query.trim();
        if (!q) {
          return { list: index.slice(0, 6), heading: strings.recent || "" };
        }
        var tokens = normalize(q).split(/\s+/).filter(Boolean);
        var scored = [];
        index.forEach(function (item) {
          var title = normalize(item.title);
          var haystack = normalize(
            item.title + " " + (item.tags || []).join(" ") + " " + item.text
          );
          var matches = tokens.every(function (token) {
            return haystack.indexOf(token) !== -1;
          });
          if (!matches) return;
          var score = 0;
          tokens.forEach(function (token) {
            if (title.indexOf(token) !== -1) score += 10;
          });
          if (title === normalize(q)) score += 5;
          scored.push({ item: item, score: score });
        });
        scored.sort(function (a, b) {
          return b.score - a.score || (a.item.date < b.item.date ? 1 : -1);
        });
        return {
          list: scored.slice(0, 8).map(function (x) { return x.item; }),
          heading: strings.results || ""
        };
      });
    }

    function refresh() {
      var query = input.value;
      var mine = ++seq;
      setOpen(true);
      search(query).then(function (result) {
        if (mine !== seq || !open) return;
        renderList(result.list, query, result.heading);
      });
    }

    input.addEventListener("focus", refresh);
    input.addEventListener("input", refresh);

    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        setOpen(false);
        input.blur();
        return;
      }
      if (!open) {
        if (event.key === "ArrowDown") refresh();
        return;
      }
      var count = items.length;
      if (event.key === "ArrowDown") {
        event.preventDefault();
        active = count ? (active + 1) % count : -1;
        markActive();
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        active = count ? (active - 1 + count) % count : -1;
        markActive();
      } else if (event.key === "Enter") {
        var nodes = results.querySelectorAll(".search-result");
        var target = active >= 0 ? nodes[active] : nodes[0];
        if (target) {
          event.preventDefault();
          window.location.href = target.href;
        }
      }
    });

    /* Close when clicking anywhere outside the widget. Clicking inside (a
       result link, or scrolling the panel on touch) must keep it open. */
    document.addEventListener("pointerdown", function (event) {
      if (!el.contains(event.target)) setOpen(false);
    });
  }

  if (SITE.searchIndexUrl) {
    document.querySelectorAll("[data-search]").forEach(function (el) {
      new SearchBox(el);
    });
  }
})();
