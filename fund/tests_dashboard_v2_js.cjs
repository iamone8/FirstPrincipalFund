// Dependency-free chart adapter tests, not browser or screenshot tests.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

const source = fs.readFileSync(path.join(__dirname, "../static/fund/js/dashboard-v2.js"), "utf8");
function run({ available = true, fail = false } = {}) {
  const charts = [];
  const notices = [];
  const rows = [
    { label: "Aug 2026", value: null, display: "No closed value" },
    { label: "Sep 2026", value: "1234.50", display: "GBP 1,234.50" },
  ];
  const root = { prepend: notice => notices.push(notice) };
  const elements = {
    "dv-chart-data": { textContent: JSON.stringify({ nav: rows, contributions: rows }) },
    "dv-nav-chart": {}, "dv-contribution-chart": {},
  };
  class Chart {
    constructor(element, options) { this.element = element; this.options = options; charts.push(this); }
    render() { return fail ? Promise.reject(new Error("fixture render failure")) : Promise.resolve(); }
    updateOptions(options) { this.updated = options; }
  }
  let mediaChange;
  const context = {
    document: {
      documentElement: { lang: "en-GB" },
      getElementById: id => id === "dv-chart-error" ? notices[0] : elements[id],
      querySelector: () => root,
      createElement: () => ({ setAttribute: () => {} }),
    },
    window: { ApexCharts: available ? Chart : undefined,
      matchMedia: () => ({ addEventListener: (event, listener) => { mediaChange = listener; } }) },
    ApexCharts: Chart, getComputedStyle: () => ({ getPropertyValue: () => "#626879" }),
  };
  vm.runInNewContext(source, context);
  return { charts, notices, elements, mediaChange };
}

test("plot coordinates preserve missing valuations instead of manufacturing zeroes", () => {
  const { charts } = run();
  assert.equal(charts.length, 2);
  assert.equal(charts[0].options.series[0].data[0], null);
  assert.equal(charts[0].options.series[0].data[1], 1234.5);
  assert.equal(charts[0].options.stroke.curve, "straight");
});
test("tooltip uses exact server-formatted money, not the chart's float argument", () => {
  const { charts } = run();
  assert.equal(charts[0].options.tooltip.y.formatter(99999, { dataPointIndex: 1 }), "GBP 1,234.50");
});
test("stable chart sizes, narrow-screen axes and no animation", () => {
  const { charts } = run();
  assert.equal(charts[0].options.chart.height, 240);
  assert.equal(charts[1].options.chart.height, 76);
  assert.equal(charts[0].options.chart.animations.enabled, false);
  assert.equal(charts[0].options.responsive[0].options.xaxis.labels.show, false);
});
test("missing library leaves server-rendered values usable", () => {
  assert.equal(run({ available: false }).charts.length, 0);
});
test("multiple render failures show one generic message", async () => {
  const { notices, elements } = run({ fail: true });
  await Promise.resolve();
  assert.equal(notices.length, 1);
  assert.equal(notices[0].textContent, "Data temporarily unavailable");
  assert.equal(elements["dv-nav-chart"].hidden, true);
});
test("system theme changes update chart text and grid", () => {
  const { charts, mediaChange } = run();
  mediaChange();
  assert.equal(charts[0].updated.chart.foreColor, "#626879");
  assert.equal(charts[1].updated.grid.borderColor, "#626879");
});
