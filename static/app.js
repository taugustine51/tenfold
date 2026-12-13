import { icon, avatar } from "./icons.js";
import {
  playPage,
  historyPage,
  editProfile,
  playerDialog,
  rules,
  reportDialog,
  cancelDialog,
} from "./views.js";
import { simulatorPage, results } from "./simulator.js";

const $ = (selector) => document.querySelector(selector);
const dialog = $("dialog");
const pages = {
  play: ["game", "Play", playPage],
  history: ["history", "History", historyPage],
  simulator: ["flask", "Simulator", simulatorPage],
};
const route = () =>
  Object.hasOwn(pages, location.hash.slice(1)) ? location.hash.slice(1) : "play";

let state,
  offset = 0,
  busy = false,
  toastTimer,
  retry = 500,
  refreshPromise;
let latestRun;
const queued = () => state.queue.find((p) => p.id === state.me.id);
const now = () => Date.now() / 1000 + offset;
function duration(s) {
  const parts = [Math.floor(s / 60) % 60, s % 60];
  if (s >= 3600) parts.unshift(Math.floor(s / 3600));
  return parts.map((x) => String(x).padStart(2, "0")).join(":");
}

function tick() {
  if ($("#elapsed"))
    $("#elapsed").textContent = duration(Math.max(0, Math.floor(now() - queued().joined_at)));
  if ($("#deadline"))
    $("#deadline").textContent = duration(Math.max(0, Math.ceil(state.match.deadline - now())));
}

function toast(message) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  toastTimer = setTimeout(() => {
    $("#toast").hidden = true;
  }, 4000);
}

function modal(html) {
  dialog.innerHTML = `<button class="close" aria-label="Close" data-action="close">${icon("close")}</button>${html}`;
  if (!dialog.open) dialog.showModal();
}

async function request(action, body) {
  const signal = AbortSignal.timeout(10000);
  const response = await fetch(
    "/api/" + action,
    body === undefined
      ? { signal }
      : {
          signal,
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Tenfold": "1" },
          body: JSON.stringify(body),
        },
  );
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const error = new Error(data.error || "Could not complete this request. Try again.");
    error.inviteRequired = data.invite_required;
    throw error;
  }
  return response.json();
}

function render() {
  if (!state) return;
  $(".account").hidden = false;
  const page = route();
  const { name, avatar: index } = state.me;
  $("#user").innerHTML = `${avatar(index, 34)}<b>${name}</b>${icon("down", 16)}`;
  $("nav").innerHTML = Object.entries(pages)
    .map(
      ([id, [mark, label]]) =>
        `<a href="#${id}" ${id === page ? 'aria-current="page"' : ""}>${icon(mark, 19)}${label}
      ${id === "play" && (state.match || queued()) ? '<i class="dot on"></i>' : ""}</a>`,
    )
    .join("");
  document.title = pages[page][1] + " · Tenfold";
  $("#page").innerHTML = pages[page][2](state);
  if (page === "simulator") {
    if (latestRun) {
      for (const key of ["players", "rate", "seed"])
        $("#simulation").elements[key].value = latestRun[key];
      $("#results").innerHTML = results(latestRun);
    } else {
      simulate($("#simulation"));
    }
  }
  tick();
}

function update(next) {
  const old = state;
  if (old && old.me.id === next.me.id && next.revision < old.revision) return;
  offset = next.now - Date.now() / 1000;
  state = next;
  const before = old?.match,
    after = state.match;
  const switched = before?.id !== after?.id || before?.status !== after?.status;
  if (switched) {
    dialog.close();
    if (after) {
      location.hash = "play";
      window.scrollTo(0, 0);
    } else if (before) {
      const result = state.history.find((m) => m.id === before.id);
      if (result) toast(`Team ${result.winner} won. Result saved to history.`);
      else
        toast(queued() ? "Ready check ended. You kept your queue position." : "The lobby closed.");
    }
  }
  // Leave input focus, expanded history, and in-progress experiments alone on
  // unrelated updates from other players.
  const changed = (key) => JSON.stringify(old?.[key]) !== JSON.stringify(next[key]);
  if (
    !old ||
    switched ||
    changed("me") ||
    changed("history") ||
    (route() === "play" && (changed("match") || (!after && changed("queue")))) ||
    Boolean(old.queue.some((p) => p.id === old.me.id)) !== Boolean(queued())
  )
    render();
}

function refresh() {
  if (!refreshPromise) {
    refreshPromise = request("state")
      .then(update)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

function connection(online) {
  $("#connection").textContent = online ? "Connected" : "Reconnecting";
  $("#connection").classList.toggle("online", online);
}

function invitation() {
  state = null;
  dialog.close();
  $("nav").innerHTML = "";
  $(".account").hidden = true;
  $("#page").innerHTML =
    `<section class="hero"><div class="eyebrow"><i></i> Private matchmaking</div>
    <h1>Community <em>5v5</em></h1>
    <form id="enter"><label>Invite code<input name="code" required autocomplete="off"></label>
      <button class="primary">Enter community</button><p class="error" role="alert"></p></form></section>`;
}

async function connect() {
  try {
    await refresh();
    const protocol = location.protocol === "https:" ? "wss" : "ws";
    const current = new WebSocket(`${protocol}://${location.host}/ws`);
    current.onopen = () => {
      connection(true);
      retry = 500;
    };
    current.onmessage = async (e) => {
      const expected = JSON.parse(e.data).revision;
      try {
        // A coalesced request can predate the latest event.
        if (expected > state.revision) await refresh();
        if (expected > state.revision) await refresh();
      } catch {
        current.close();
      }
    };
    current.onclose = reconnect;
  } catch (error) {
    if (error.inviteRequired) return invitation();
    if (!state) $("#page").innerHTML = '<p class="loading">Waiting for the server. Retrying…</p>';
    reconnect();
  }
}

function reconnect() {
  connection(false);
  setTimeout(connect, retry);
  retry = Math.min(retry * 2, 6000);
}

async function mutate(action, body = {}) {
  if (busy) return;
  busy = true;
  try {
    const next = await request(action, body);
    dialog.close();
    update(next);
    if (action === "profile") toast("Profile saved.");
    if (action === "join" && !next.match) toast("You joined the queue.");
  } catch (error) {
    if (dialog.open && $("dialog .error")) $("dialog .error").textContent = error.message;
    else {
      dialog.close();
      toast(error.message);
    }
    refresh().catch(() => {});
  } finally {
    busy = false;
  }
}

async function simulate(form) {
  const fields = Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, Number(v)]));
  const button = form.querySelector("button");
  button.disabled = true;
  button.textContent = "Simulating…";
  form.nextElementSibling.textContent = "";
  try {
    const data = await request("simulate", fields);
    if (!form.isConnected) return;
    latestRun = data;
    $("#results").innerHTML = results(data);
  } catch (error) {
    form.nextElementSibling.textContent = error.message;
  } finally {
    button.disabled = false;
    button.innerHTML = icon("play", 17) + " Run simulation";
  }
}

document.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  if (form.id === "simulation") return simulate(form);
  if (form.id === "enter") {
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      await request("enter", { code: form.elements.code.value.trim() });
      await connect();
    } catch (error) {
      form.querySelector(".error").textContent = error.message;
      button.disabled = false;
    }
    return;
  }
  const profile = Object.fromEntries(new FormData(form));
  profile.avatar = Number(profile.avatar);
  profile.rating = Number(profile.rating);
  mutate("profile", profile);
});

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (!button || !state || busy) return;
  const action = button.dataset.action,
    match_id = state.match?.id;
  switch (action) {
    case "edit":
      if (queued() || state.match)
        return toast("Leave the queue or finish your match to edit your profile.");
      return modal(editProfile(state.me));
    case "close":
      return dialog.close();
    case "rules":
      return modal(rules());
    case "player":
      return modal(playerDialog(state.queue.find((p) => p.id === button.dataset.id)));
    case "accept":
    case "decline":
      return mutate("ready", { match_id, accept: action === "accept" });
    case "report":
      return modal(reportDialog());
    case "cancel":
      return modal(cancelDialog());
    case "confirm-cancel":
      return mutate("cancel", { match_id });
    case "winner-a":
    case "winner-b":
      return mutate("result", { match_id, winner: action.at(-1).toUpperCase() });
    case "join":
    case "leave":
    case "demo":
      return mutate(action);
  }
});

window.addEventListener("hashchange", () => {
  dialog.close();
  render();
  window.scrollTo(0, 0);
});
window.addEventListener("online", () => {
  if (state) refresh().catch(() => {});
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && state) refresh().catch(() => {});
});
setInterval(tick, 250);
connect();
