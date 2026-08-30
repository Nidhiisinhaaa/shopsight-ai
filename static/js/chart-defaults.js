/* Freight Manifest Chart.js defaults. Loaded after chart.umd.min.js. */
(function () {
  var css = getComputedStyle(document.documentElement);
  var c = function (name) {
    return css.getPropertyValue(name).trim();
  };

  window.SS = window.SS || {};
  SS.colors = {
    mist: c("--mist"),
    ink: c("--ink"),
    teal: c("--teal"),
    signal: c("--signal"),
    dock: c("--dock"),
    paper: c("--paper"),
  };
  SS.fontBody = "'IBM Plex Sans', system-ui, sans-serif";
  SS.fontMono = "'IBM Plex Mono', ui-monospace, monospace";

  if (!window.Chart) return;

  Chart.defaults.font.family = SS.fontBody;
  Chart.defaults.font.size = 12;
  Chart.defaults.color = SS.colors.ink;
  Chart.defaults.borderColor = SS.colors.dock;
  Chart.defaults.animation.duration = 200;
  Chart.defaults.maintainAspectRatio = false;

  // Single-series charts opt out of the legend; multi-series opt back in.
  Chart.defaults.plugins.legend.display = false;
  Chart.defaults.plugins.legend.labels.boxWidth = 12;
  Chart.defaults.plugins.legend.labels.font = { family: SS.fontBody };

  Chart.defaults.plugins.tooltip.titleFont = { family: SS.fontMono };
  Chart.defaults.plugins.tooltip.bodyFont = { family: SS.fontMono };
  Chart.defaults.plugins.tooltip.backgroundColor = SS.colors.ink;

  Chart.defaults.scale.grid.color = SS.colors.dock;
  Chart.defaults.scale.grid.drawTicks = false;
  Chart.defaults.scale.ticks.font = { family: SS.fontMono };
})();
