/* Filter bar + fetch orchestration for the ShopSight dashboard.
   All chart data comes from /api/v1/; nothing is read from template context. */
(function () {
  window.SS = window.SS || {};

  var FIELDS = ["start", "end", "state", "category"];

  SS.filters = function () {
    var p = new URLSearchParams(location.search);
    var f = {};
    FIELDS.forEach(function (k) {
      f[k] = p.get(k) || "";
    });
    return f;
  };

  SS.qs = function (extra) {
    var p = new URLSearchParams();
    var f = SS.filters();
    FIELDS.forEach(function (k) {
      if (f[k]) p.set(k, f[k]);
    });
    if (extra) {
      Object.keys(extra).forEach(function (k) {
        var v = extra[k];
        if (v !== null && v !== undefined && v !== "") p.set(k, v);
      });
    }
    return p.toString();
  };

  SS.api = function (path, extra) {
    var qs = SS.qs(extra);
    return fetch("/api/v1/" + path + (qs ? "?" + qs : "")).then(function (r) {
      if (!r.ok) throw new Error(path + " -> " + r.status);
      return r.json();
    });
  };

  SS._refreshers = [];
  SS.onRefresh = function (fn) {
    SS._refreshers.push(fn);
    try {
      fn();
    } catch (e) {
      console.error("[ShopSight] refresher failed", e);
    }
  };
  SS.refresh = function () {
    SS.wireDownloads();
    SS._refreshers.forEach(function (fn) {
      try {
        fn();
      } catch (e) {
        console.error("[ShopSight] refresh failed", e);
      }
    });
  };

  /* Keep every "Download CSV" / "Export report" link pointed at the current
     filter state. [data-endpoint] -> /api/v1/<endpoint>/?...&format=csv */
  SS.wireDownloads = function () {
    document.querySelectorAll("[data-endpoint]").forEach(function (a) {
      a.href = "/api/v1/" + a.dataset.endpoint + "?" + SS.qs({ format: "csv" });
    });
    document.querySelectorAll("[data-report]").forEach(function (a) {
      var q = SS.qs();
      a.href = "/reports/overview.pdf" + (q ? "?" + q : "");
    });
  };

  /* state: 'loading' | 'ready' | 'empty' — flat --dock skeleton, no spinner. */
  SS.setChartState = function (el, state) {
    if (!el) return;
    el.classList.toggle("loading", state === "loading");
    var empty = el.querySelector(".chart-empty");
    if (empty) empty.hidden = state !== "empty";
  };

  SS.setURL = function (params) {
    var p = new URLSearchParams(location.search);
    Object.keys(params).forEach(function (k) {
      var v = params[k];
      if (v === null || v === undefined || v === "") p.delete(k);
      else p.set(k, v);
    });
    var q = p.toString();
    history.replaceState(null, "", q ? "?" + q : location.pathname);
  };

  /* ---- number/format helpers ---- */
  SS.fmtInt = function (n) {
    return (n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
  };
  SS.fmtMoney = function (n) {
    return "R$ " + (n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
  };
  SS.fmtPct = function (r) {
    return (100 * (r || 0)).toFixed(1) + "%";
  };
  SS.fmtDelta = function (v) {
    if (v === null || v === undefined) return { text: "—", cls: "" };
    var sign = v >= 0 ? "+" : "−";
    return {
      text: sign + Math.abs(v).toFixed(1) + "%",
      cls: v >= 0 ? "up" : "down",
    };
  };
  SS.applyDelta = function (el, v) {
    var d = SS.fmtDelta(v);
    el.textContent = d.text + " vs prev period";
    el.className = "kpi-delta " + d.cls;
  };

  /* ---- colour interpolation for the cohort heatmap ---- */
  function hexToRgb(h) {
    h = h.replace("#", "");
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    return [
      parseInt(h.slice(0, 2), 16),
      parseInt(h.slice(2, 4), 16),
      parseInt(h.slice(4, 6), 16),
    ];
  }
  SS.mix = function (c1, c2, t) {
    t = Math.max(0, Math.min(1, t));
    var a = hexToRgb(c1);
    var b = hexToRgb(c2);
    return (
      "rgb(" +
      Math.round(a[0] + (b[0] - a[0]) * t) +
      "," +
      Math.round(a[1] + (b[1] - a[1]) * t) +
      "," +
      Math.round(a[2] + (b[2] - a[2]) * t) +
      ")"
    );
  };

  /* ---- server-parity manifest strip renderer (used on filter change) ---- */
  SS.renderManifestStrip = function (host, data) {
    var days = (data && data.days) || [];
    var H = 34,
      W = 3,
      GAP = 1;
    if (!days.length) {
      host.innerHTML =
        '<svg class="manifest-strip" width="0" height="' + H + '"></svg>';
      return;
    }
    var maxVol = days.reduce(function (m, d) {
      return Math.max(m, d.volume);
    }, 0) || 1;
    var width = days.length * (W + GAP) - GAP;
    var rects = days
      .map(function (d, i) {
        var h = Math.max(1, Math.round((d.volume / maxVol) * H));
        var x = i * (W + GAP);
        var fill = d.above_average ? "var(--teal)" : "var(--signal)";
        return (
          '<rect x="' + x + '" y="' + (H - h) + '" width="' + W + '" height="' +
          h + '" fill="' + fill + '"><title>' + d.date + ": " + d.volume +
          " orders</title></rect>"
        );
      })
      .join("");
    host.innerHTML =
      '<svg class="manifest-strip" role="img" aria-label="Daily order volume, last ' +
      days.length +
      ' days" width="' +
      width +
      '" height="' +
      H +
      '" viewBox="0 0 ' +
      width +
      " " +
      H +
      '">' +
      rects +
      "</svg>";
  };

  /* ---- filter bar wiring ---- */
  function initFilterBar() {
    var bar = document.getElementById("filter-bar");
    if (!bar) return;
    var f = SS.filters();
    // Lock the resolved default dates into the URL so every request is explicit.
    var needSeed = !location.search;
    bar.querySelectorAll("[name]").forEach(function (el) {
      if (f[el.name]) el.value = f[el.name];
    });
    if (needSeed) {
      var seed = {};
      bar.querySelectorAll("[name]").forEach(function (el) {
        if (el.value) seed[el.name] = el.value;
      });
      SS.setURL(seed);
    }
    bar.addEventListener("change", function () {
      var params = {};
      bar.querySelectorAll("[name]").forEach(function (el) {
        params[el.name] = el.value || "";
      });
      SS.setURL(params);
      SS.refresh();
    });
  }

  function init() {
    initFilterBar();
    SS.wireDownloads();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
