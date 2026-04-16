const $ = (id) => document.getElementById(id);
const charts = {};

function setStatus(msg, isError = false) {
  const el = $("status");
  el.textContent = msg;
  el.classList.toggle("error", isError);
}

function fmtNum(n, digits = 0) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function fmtPct(n, digits = 2) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return `${n.toFixed(digits)}%`;
}

// Symbol autocomplete
let searchTimer;
$("symbol").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  const q = e.target.value.trim();
  if (!q) {
    $("suggestions").innerHTML = "";
    return;
  }
  searchTimer = setTimeout(async () => {
    const res = await fetch(`/api/universe/search?q=${encodeURIComponent(q)}`);
    const items = await res.json();
    $("suggestions").innerHTML = items
      .map(
        (t) =>
          `<li data-ticker="${t.ticker}"><span class="ticker">${t.ticker}</span><span class="name">${t.name || ""}</span></li>`
      )
      .join("");
  }, 150);
});

$("suggestions").addEventListener("click", (e) => {
  const li = e.target.closest("li");
  if (!li) return;
  $("symbol").value = li.dataset.ticker;
  $("suggestions").innerHTML = "";
});

document.addEventListener("click", (e) => {
  if (!e.target.closest(".field")) $("suggestions").innerHTML = "";
});

// Default date range: 2 years
const today = new Date();
const twoYearsAgo = new Date();
twoYearsAgo.setFullYear(today.getFullYear() - 2);
$("end").value = today.toISOString().slice(0, 10);
$("start").value = twoYearsAgo.toISOString().slice(0, 10);

$("analyze").addEventListener("click", runAnalysis);
$("symbol").addEventListener("keydown", (e) => {
  if (e.key === "Enter") runAnalysis();
});

async function runAnalysis() {
  const symbol = $("symbol").value.trim().toUpperCase();
  if (!symbol) return setStatus("Enter a symbol.", true);
  const start = $("start").value;
  const end = $("end").value;

  setStatus(`Fetching data for ${symbol}...`);
  $("analyze").disabled = true;

  try {
    const res = await fetch(
      `/api/stock/${symbol}/analysis?start=${start}&end=${end}`
    );
    const data = await res.json();
    if (data.error) {
      setStatus(`Error: ${data.error}`, true);
      return;
    }
    renderSummary(data);
    renderCharts(data);
    renderShortTable(data.short_interest);
    const errs = data.errors || {};
    const errKeys = Object.keys(errs);
    const msg = `Loaded ${data.price_history.length} price bars and ${data.short_interest.length} short-interest reports.`;
    if (errKeys.length) {
      setStatus(
        `${msg} Partial data — ${errKeys.map((k) => `${k}: ${errs[k]}`).join("; ")}`,
        true
      );
    } else {
      setStatus(msg);
    }
  } catch (e) {
    setStatus(`Request failed: ${e.message}`, true);
  } finally {
    $("analyze").disabled = false;
  }
}

function renderSummary(data) {
  $("summary").classList.remove("hidden");
  const info = data.info || {};
  $("company-info").innerHTML = `
    <div class="kv"><span class="k">Name</span><span>${info.name || "—"}</span></div>
    <div class="kv"><span class="k">Sector</span><span>${info.sector || "—"}</span></div>
    <div class="kv"><span class="k">Market cap</span><span>${fmtNum(info.market_cap)}</span></div>
    <div class="kv"><span class="k">Shares outstanding</span><span>${fmtNum(info.shares_outstanding)}</span></div>
    <div class="kv"><span class="k">Float</span><span>${fmtNum(info.float_shares)}</span></div>
    <div class="kv"><span class="k">Short % of float (latest)</span><span>${info.short_percent_of_float ? fmtPct(info.short_percent_of_float * 100) : "—"}</span></div>
  `;

  const p = data.prediction || {};
  $("prediction").innerHTML = `
    <div class="kv"><span class="k">Direction</span><span><strong>${(p.prediction || "—").replace(/_/g, " ")}</strong></span></div>
    <div class="kv"><span class="k">Reason</span><span>${p.reason || "—"}</span></div>
    <div class="kv"><span class="k">Last settlement</span><span>${p.last_settlement_date || "—"}</span></div>
    <div class="kv"><span class="k">Days since report</span><span>${fmtNum(p.days_since_last_report)}</span></div>
    <div class="kv"><span class="k">Volume since report</span><span>${fmtNum(p.total_volume_since_report)}</span></div>
    <div class="kv"><span class="k">Volume intensity</span><span>${p.volume_intensity_vs_baseline ? p.volume_intensity_vs_baseline.toFixed(2) + "×" : "—"}</span></div>
    <div class="kv"><span class="k">Price change since report</span><span>${fmtPct(p.price_change_pct_since_report)}</span></div>
  `;
}

function destroyChart(key) {
  if (charts[key]) {
    charts[key].destroy();
    delete charts[key];
  }
}

function renderCharts(data) {
  $("charts").classList.remove("hidden");
  const prices = data.price_history;
  const labels = prices.map((p) => p.date);

  destroyChart("price");
  charts.price = new Chart($("priceChart"), {
    data: {
      labels,
      datasets: [
        {
          type: "line",
          label: "Close",
          data: prices.map((p) => p.close),
          yAxisID: "y",
          borderColor: "#3ea6ff",
          backgroundColor: "transparent",
          borderWidth: 1.5,
          pointRadius: 0,
        },
        {
          type: "bar",
          label: "Volume",
          data: prices.map((p) => p.volume),
          yAxisID: "y1",
          backgroundColor: "rgba(136, 146, 160, 0.35)",
        },
      ],
    },
    options: {
      responsive: true,
      interaction: { mode: "index", intersect: false },
      scales: {
        y: { position: "left", ticks: { color: "#8892a0" }, grid: { color: "#2a313c" } },
        y1: { position: "right", ticks: { color: "#8892a0" }, grid: { display: false } },
        x: { ticks: { color: "#8892a0", maxTicksLimit: 10 }, grid: { color: "#2a313c" } },
      },
      plugins: { legend: { labels: { color: "#e6e8eb" } } },
    },
  });

  destroyChart("pct");
  charts.pct = new Chart($("pctChart"), {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Daily % change",
          data: prices.map((p) => p.pct_change),
          backgroundColor: prices.map((p) =>
            p.pct_change >= 0 ? "rgba(62, 207, 142, 0.6)" : "rgba(255, 107, 107, 0.6)"
          ),
        },
      ],
    },
    options: {
      responsive: true,
      scales: {
        y: { ticks: { color: "#8892a0" }, grid: { color: "#2a313c" } },
        x: { ticks: { color: "#8892a0", maxTicksLimit: 10 }, grid: { color: "#2a313c" } },
      },
      plugins: { legend: { display: false } },
    },
  });

  const si = data.short_interest;
  destroyChart("short");
  charts.short = new Chart($("shortChart"), {
    data: {
      labels: si.map((r) => r.settlement_date),
      datasets: [
        {
          type: "line",
          label: "Short interest",
          data: si.map((r) => r.current_short),
          borderColor: "#f2c94c",
          backgroundColor: "transparent",
          yAxisID: "y",
          tension: 0.2,
        },
        {
          type: "line",
          label: "% of float",
          data: si.map((r) => r.pct_of_float),
          borderColor: "#ff6b6b",
          backgroundColor: "transparent",
          yAxisID: "y1",
          tension: 0.2,
        },
      ],
    },
    options: {
      responsive: true,
      scales: {
        y: { position: "left", ticks: { color: "#8892a0" }, grid: { color: "#2a313c" } },
        y1: { position: "right", ticks: { color: "#8892a0" }, grid: { display: false } },
        x: { ticks: { color: "#8892a0", maxTicksLimit: 10 }, grid: { color: "#2a313c" } },
      },
      plugins: { legend: { labels: { color: "#e6e8eb" } } },
    },
  });
}

function renderShortTable(records) {
  $("short-table-wrap").classList.remove("hidden");
  const tbody = document.querySelector("#short-table tbody");
  tbody.innerHTML = records
    .slice()
    .reverse()
    .map((r) => {
      const changeClass = r.short_change > 0 ? "neg" : r.short_change < 0 ? "pos" : "";
      const priceClass =
        r.price_change_since_prev_pct > 0
          ? "pos"
          : r.price_change_since_prev_pct < 0
          ? "neg"
          : "";
      return `
      <tr>
        <td>${r.settlement_date}</td>
        <td>${fmtNum(r.current_short)}</td>
        <td>${fmtNum(r.previous_short)}</td>
        <td class="${changeClass}">${fmtNum(r.short_change)}</td>
        <td class="${changeClass}">${fmtPct(r.short_change_pct)}</td>
        <td>${fmtPct(r.pct_of_float)}</td>
        <td>${fmtPct(r.pct_of_shares_outstanding)}</td>
        <td>${r.days_to_cover ? r.days_to_cover.toFixed(2) : "—"}</td>
        <td>${fmtNum(r.avg_daily_volume)}</td>
        <td>${fmtNum(r.volume_since_prev_report)}</td>
        <td class="${priceClass}">${fmtPct(r.price_change_since_prev_pct)}</td>
        <td><span class="signal signal-${r.short_trend_signal}">${r.short_trend_signal.replace(/_/g, " ")}</span></td>
      </tr>`;
    })
    .join("");
}
