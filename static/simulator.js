import { icon } from "./icons.js";

export function simulatorPage() {
  return `<div class="page-title"><h1>Simulator</h1>
    <p>Replay the same player arrivals with two different queue rules.</p></div>
    <section class="card">
      <form id="simulation">
        <label>Players<input type="number" step="10" min="10" max="5000" name="players" required value="1000"></label>
        <label>Arrivals per second<input type="number" step="0.1" min="0.1" max="10" name="rate" required value="1"></label>
        <label>Random seed<input name="seed" type="number" min="0" max="999999" required value="42"></label>
        <button class="primary">${icon("play", 17)} Run simulation</button>
      </form>
      <p class="error" role="alert"></p>
    </section>
    <div id="results" aria-live="polite"></div>
    <section class="notes">
      <h2>What changes between policies?</h2>
      <p><b>First in, first out (FIFO)</b> takes the next ten players in arrival order.
        <b>Adaptive</b> starts with the oldest player and expands their rating range over 60 seconds.</p>
      <p>Both policies use the same 126 team splits. Each run draws ratings around 1,500 with a standard deviation of 300.
      These measurements describe a model. A small rating gap alone cannot predict a fair game.</p>
    </section>`;
}

const metrics = [
  ["wait", "Player wait", "Seconds from arrival to match assignment.", "s"],
  ["gap", "Team rating gap", "Difference between the teams’ total ratings.", ""],
  ["spread", "Lobby spread", "Highest rating minus lowest rating in a lobby.", ""],
];

const format = (n) => n.toLocaleString("en-US", { maximumFractionDigits: 2 });

export function results(data) {
  const { fifo, adaptive, players, seed, rate } = data;
  const delta = (a, b, unit) =>
    a === b
      ? "was unchanged"
      : `${b > a ? "increased" : "decreased"} by ${format(Math.abs(b - a))} ${unit}`;
  return `<div class="run-title"><h2>Policy comparison</h2>
    <span>${format(players)} players · ${fifo.groups} matches per policy · ${rate}/s · Seed ${seed}</span></div>
    <div class="card table">
      <div class="metric labels"><span>Metric</span><span>Policy</span><span>Mean</span><span>95th percentile</span></div>
      ${metrics
        .map(([key, label, description, unit]) => {
          const max = Math.max(
            1,
            ...[fifo, adaptive].flatMap((d) => [d[key + "_mean"], d[key + "_p95"]]),
          );
          const bar = (n) =>
            `<div class="bar"><i style="width:${(n / max) * 100}%"></i><b>${format(n)}${unit}</b></div>`;
          return `<div class="metric">
          <div class="metric-name"><b>${label}</b><small>${description}</small></div>
          ${[fifo, adaptive]
            .map(
              (d) => `<div class="series ${d === fifo ? "fifo" : "adaptive"}">
            <span>${d === fifo ? "FIFO" : "Adaptive"}</span>
            ${bar(d[key + "_mean"])}${bar(d[key + "_p95"])}
          </div>`,
            )
            .join("")}
        </div>`;
        })
        .join("")}
      <p class="takeaway">${icon("chart", 22)}<span>With adaptive matching, average wait ${delta(fifo.wait_mean, adaptive.wait_mean, "seconds")}
      and average team gap ${delta(fifo.gap_mean, adaptive.gap_mean, "points")}.</span></p>
    </div>
    <p class="hint">The 95th percentile is the value at or below which 95% of observations fall. Each metric has its own scale.</p>`;
}
