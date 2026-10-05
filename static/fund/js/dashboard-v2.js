(function () {
  "use strict";
  const dataElement = document.getElementById("dv-chart-data");
  if (!dataElement || !window.ApexCharts) return;
  const data = JSON.parse(dataElement.textContent);
  const root = document.querySelector(".fpf-dashboard-v2");
  const charts = [];
  const styles = getComputedStyle(root);
  function draw(id, rows, sparkline) {
    const element = document.getElementById(id);
    if (!element) return;
    const chart = new ApexCharts(element, {
      chart: { type: "area", height: sparkline ? 76 : 240, fontFamily: "inherit",
        foreColor: styles.getPropertyValue("--dv-muted").trim(), toolbar: { show: false },
        animations: { enabled: false }, zoom: { enabled: false }, sparkline: { enabled: sparkline } },
      // Number conversion is for plot coordinates only; all amounts and tooltip text come from Django.
      series: [{ name: sparkline ? "Contributions" : "Closed value", data: rows.map(row => row.value === null ? null : Number(row.value)) }],
      colors: [sparkline ? "#329276" : "#7D77F5"],
      stroke: { curve: "straight", width: 2 },
      fill: { type: "solid", opacity: 0.07 },
      dataLabels: { enabled: false },
      markers: { size: sparkline ? 0 : 3, hover: { size: 5 } },
      grid: { borderColor: styles.getPropertyValue("--dv-border").trim(), strokeDashArray: 3 },
      xaxis: { categories: rows.map(row => row.label), axisBorder: { show: false }, axisTicks: { show: false },
        labels: { rotate: 0, hideOverlappingLabels: true, trim: true, style: { fontSize: "10px" } }, tooltip: { enabled: false } },
      yaxis: { labels: { formatter: value => new Intl.NumberFormat(document.documentElement.lang, { maximumFractionDigits: 0 }).format(value), style: { fontSize: "10px" } } },
      tooltip: { theme: "light", y: { formatter: (value, point) => rows[point.dataPointIndex].display } },
      responsive: [{ breakpoint: 360, options: { xaxis: { labels: { show: false } }, yaxis: { labels: { show: false } } } }],
    });
    charts.push(chart);
    chart.render().catch(() => {
      element.hidden = true; // Exact values remain available in the server-rendered tables.
      if (!document.getElementById("dv-chart-error")) {
        const notice = document.createElement("p");
        notice.id = "dv-chart-error";
        notice.className = "dv-caption";
        notice.setAttribute("role", "status");
        notice.textContent = "Data temporarily unavailable";
        root.prepend(notice);
      }
    });
  }
  draw("dv-nav-chart", data.nav, false);
  draw("dv-contribution-chart", data.contributions, true);
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    const updated = getComputedStyle(root);
    charts.forEach(chart => chart.updateOptions({ chart: { foreColor: updated.getPropertyValue("--dv-muted").trim() }, grid: { borderColor: updated.getPropertyValue("--dv-border").trim() } }));
  });
})();
