import { icon, avatar } from "./icons.js";

export const roles = ["Flex", "Duelist", "Controller", "Initiator", "Sentinel"];
const number = (n) => n.toLocaleString("en-US");
const findMe = (m, me) => m.players.find((p) => p.id === me.id);
const total = (m, team) => m.players.reduce((n, p) => n + (p.team === team ? p.rating : 0), 0);
const gap = (m) => Math.abs(total(m, "A") - total(m, "B"));
const title = (mark, label) => `<h2>${icon(mark, 21)}${label}</h2>`;
const pageTitle = (label, description) =>
  `<div class="page-title"><h1>${label}</h1><p>${description}</p></div>`;
const timestamp = (t) =>
  new Date(t * 1000).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });

function hero(queued) {
  const actions = queued
    ? `
    <button class="secondary" data-action="leave">${icon("close")} Leave queue</button>
    <span class="elapsed">${icon("clock")} <b id="elapsed"></b></span>`
    : `
    <button class="primary" data-action="join">${icon("play", 19)} Join queue</button>
    <button class="secondary" data-action="demo" title="Ready up with nine simulated players">${icon("flask", 19)} Try demo</button>`;
  return `<section class="hero">
    <div class="eyebrow"><i></i> Private matchmaking</div>
    <h1>${queued ? "Finding <em>match</em>" : "Competitive <em>5v5</em>"}</h1>
    <div class="metadata">
      <span>${icon("globe")} US West</span><span>${icon("users")} 10 players</span>
      <span>${icon("balance")} Skill-based</span>
    </div>
    <div class="actions">${actions}</div>
  </section>`;
}

function queueCard(queue, queued) {
  const count = queue.length;
  const slots = Array.from({ length: Math.max(10, count) }, (_, i) => {
    const p = queue[i];
    return p
      ? `<button class="slot filled ${p === queued ? "self" : ""}" data-action="player"
      data-id="${p.id}" aria-label="View ${p.name}" title="${p.name} · ${p.role} · ${p.rating}">
      ${avatar(p.avatar, 50)}</button>`
      : `<span class="slot" aria-hidden="true">${icon("person", 21)}</span>`;
  });
  const status =
    count >= 10
      ? "Widening the rating range"
      : !count
        ? "Waiting for players"
        : `${10 - count} more player${count === 9 ? "" : "s"} needed`;
  return `<section class="card queue">
    <div class="row">${title("users", "Live queue")}
      <div class="count"><strong>${count}</strong> ${count > 10 ? "waiting" : "/ 10 players"}</div>
    </div>
    <div class="slots">${slots.join("")}</div>
    <div class="row foot"><span><i class="dot ${queued ? "on" : ""}"></i>${status}</span>
      <button class="link" data-action="rules">${icon("info", 15)} Queue rules</button>
    </div>
  </section>`;
}

function playerInfo(p) {
  return `<div class="player-summary">
    ${avatar(p.avatar, 66)}
    <div><h3>${p.name}</h3>
    <div class="stats"><span>${icon("rank", 17)} ${number(p.rating)} <small>MMR</small></span>
    <span>${icon(p.role, 16)}${p.role}</span></div></div>
  </div>`;
}

function profileCard(p) {
  return `<section class="card profile">
    <div class="row">${title("person", "Your profile")}
      <button class="link" data-action="edit">${icon("pencil", 15)} Edit</button></div>
    ${playerInfo(p)}
  </section>`;
}

export function editProfile(me) {
  return `<form id="profile-form"><h2 id="dialog-title">Edit profile</h2>
    <fieldset><legend>Avatar</legend><div class="portraits">
      ${Array.from(
        { length: 9 },
        (_, i) => `<label><input type="radio" name="avatar" value="${i}"
      aria-label="Avatar ${i + 1}" ${i === me.avatar ? "checked" : ""}>${avatar(i, 36)}</label>`,
      ).join("")}
    </div></fieldset>
    <label>Player name<input name="name" type="text" value="${me.name}" required
      pattern="[a-zA-Z0-9_\\-]{2,20}" minlength="2" maxlength="20" autocomplete="off"></label>
    <div class="fields">
      <label>Rating (MMR)<input type="number" name="rating" min="100" max="3000" required value="${me.rating}"></label>
      <label>Preferred role<select name="role">${roles
        .map((r) => `<option ${r === me.role ? "selected" : ""}>${r}</option>`)
        .join("")}</select></label>
    </div>
    <p>Use a rating from 100 to 3,000. The server saves your profile. A cookie lets this browser find it again.</p>
    <div class="error" role="alert"></div>
    <button class="primary">Save changes</button>
  </form>`;
}

const steps = [
  ["target", "Join the queue", "Set your rating and role, then queue up with your community."],
  ["accept", "Ready up", "When ten players match, everyone has 30 seconds to accept."],
  ["trophy", "Play your match", "Meet your team in the lobby. The host records the winner."],
];

export function playPage({ me, queue, match, history }) {
  if (match) return lobby(match, me);
  const queued = queue.find((p) => p.id === me.id);
  return `${hero(queued)}
    <div class="overview">${queueCard(queue, queued)}${profileCard(me)}</div>
    ${
      history.length
        ? `<section class="recent"><div class="row"><h2>Recent matches</h2>
      <a class="link" href="#history">View all ${icon("arrow", 16)}</a></div>
      ${historyRows(history.slice(0, 3), me)}</section>`
        : `
    <section class="steps"><h2>How it works</h2>
      <div>${steps
        .map(
          ([mark, label, text]) => `<article>
        <span class="step-icon">${icon(mark, 23)}</span>
        <div><h3>${label}</h3><p>${text}</p></div>
      </article>`,
        )
        .join("")}</div>
    </section>`
    }`;
}

export function rules() {
  return `<h2 id="dialog-title">Queue rules</h2>
    <h3>One community, US West</h3>
    <p>Join solo. The oldest player gets the first seat. The next nine must be within 100 rating points of that player. The range grows by 100 every ten seconds and opens to everyone after one minute.</p>
    <h3>Two teams of five</h3>
    <p>Tenfold scores 126 splits by the difference in team rating totals. Ties favor more distinct preferred roles across the teams.</p>
    <h3>30-second ready check</h3>
    <p>If someone declines, the other nine keep their place. On timeout, only players who accepted return to the queue.</p>
    <h3>Want to play solo?</h3>
    <p>Try demo opens a private lobby with nine bots. Your demo results stay in your own history.</p>`;
}

export function playerDialog(p) {
  return `<h2 id="dialog-title">Queued player</h2>${playerInfo(p)}`;
}

function teams(m, me) {
  return `<div class="teams">${["A", "B"]
    .map(
      (team) => `<section class="card team team-${team}">
    <div class="row"><h2>${icon("rank", 22)}Team ${team} ${m.winner === team ? icon("trophy", 20) : ""}</h2>
      <span>${number(total(m, team))} MMR</span></div>
    ${m.players
      .filter((p) => p.team === team)
      .map(
        (p) => `<div class="roster">
      ${avatar(p.avatar)}
      <div><b>${p.name}${p.id === me.id ? " (you)" : ""}</b>
        <small>${p.role}${p.id === m.host ? " · Host" : p.id.startsWith("bot-") ? " · Bot" : ""}</small></div>
      <span>${number(p.rating)}</span>
      ${
        m.status === "ready"
          ? p.accepted
            ? `<span class="green" title="Ready">${icon("accept")}</span>`
            : `<span title="Waiting">${icon("clock")}</span>`
          : ""
      }
    </div>`,
      )
      .join("")}
    </section>`,
    )
    .join("")}</div>`;
}

function lobby(m, me) {
  const ready = m.status === "ready",
    accepted = findMe(m, me).accepted;
  const count = m.players.filter((p) => p.accepted).length;
  const host = m.players.find((p) => p.id === m.host);
  const actions = ready
    ? `
    <button class="primary" data-action="accept" ${accepted ? "disabled" : ""}>${icon("check")} ${accepted ? "Ready" : "Accept match"}</button>
    <button class="secondary" data-action="decline">Decline</button>`
    : host.id === me.id
      ? `
    <button class="primary" data-action="report">${icon("trophy")} Report result</button>
    <button class="secondary" data-action="cancel">Cancel match</button>`
      : `<span>${host.name} will report the result.</span>`;
  return `<section class="hero lobby">
      <div class="eyebrow"><i></i> ${m.demo ? "Demo · 9 bots" : "US West · Private 5v5"}</div>
      <h1>${ready ? "Match found" : "Match lobby"}</h1>
      <div class="metadata">${
        ready
          ? `<span>${count} / 10 ready</span>
         <span>${icon("clock")} <b id="deadline"></b></span>`
          : `<span>Host · ${host.name}</span><span>Closes in <b id="deadline"></b></span>`
      }</div>
      <div class="actions">${actions}</div>
    </section>
    <div class="row balance-line"><h2>Team lineups</h2>
      <button class="link" data-action="rules">${icon("balance")} ${gap(m)} MMR gap ${icon("info", 15)}</button>
    </div>
    ${teams(m, me)}
    <p class="hint">${
      ready
        ? "All ten players must accept. Refreshing the page keeps your seat."
        : "Use these teams in your private game. The host can report the winner here when you finish."
    }</p>`;
}

export function reportDialog() {
  return `<h2 id="dialog-title">Report result</h2><p>Choose the winning team. This result will be final and saved to match history.</p>
    <div class="choices"><button class="primary" data-action="winner-a">Team A won</button>
    <button class="secondary" data-action="winner-b">Team B won</button></div>`;
}

export function cancelDialog() {
  return `<h2 id="dialog-title">Cancel match?</h2><p>This closes the lobby for everyone. No winner will be recorded.</p>
    <div class="choices"><button class="primary" data-action="confirm-cancel">Cancel match</button>
    <button class="secondary" data-action="close">Keep playing</button></div>`;
}

function historyRows(history, me) {
  return `<div class="history">${history
    .map((m) => {
      const win = findMe(m, me).team === m.winner;
      return `<details class="card">
      <summary>
        <b class="${win ? "green" : "red"}">${win ? "Victory" : "Defeat"}</b>
        <span>Team ${m.winner} won ${m.demo ? '<small class="tag">Demo</small>' : ""}</span>
        <span class="gap">${gap(m)} MMR gap</span>
        <time>${timestamp(m.finished_at)}</time>${icon("down")}
      </summary>${teams(m, me)}
    </details>`;
    })
    .join("")}</div>`;
}

export function historyPage({ history, me }) {
  return `${pageTitle("Match history", "Your last 50 completed matches, including private demos.")}
    ${
      history.length
        ? historyRows(history, me)
        : `<section class="card empty">
    ${icon("history", 40)}<h2>No matches yet</h2><p>Finish a match to see the result and team lineups here.</p>
    <a class="primary" href="#play">Go to play ${icon("arrow")}</a></section>`
    }`;
}
