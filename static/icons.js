// Line icons share a 24-unit grid. Role marks appear in the profile and rosters.
const paths = {
  play: '<path fill="currentColor" stroke="none" d="M5 4.4c0-1.2 1.2-1.9 2.3-1.3l13.2 7.6a1.5 1.5 0 0 1 0 2.6L7.3 20.9C6.2 21.5 5 20.8 5 19.6z"/>',
  game: '<path d="M7.5 6h9C20 6 21 10 22 16c.5 3-2.5 4-4 2.4l-2.6-2.9H8.6L6 18.4C4.5 20 1.5 19 2 16 3 10 4 6 7.5 6ZM6 11h4M8 9v4m7-1h.1m2.5-2h.1"/>',
  history: '<path d="M3 11a9 9 0 1 1 2 7M3 5v6h5m4-4v5l3 2"/>',
  chart: '<path d="M4 19V9m6 10V4m6 15v-7m5 7H3"/>',
  arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  users:
    '<circle cx="9" cy="8" r="3.5"/><path d="M2 20v-1a6 5 0 0 1 6-5h2a6 5 0 0 1 6 5v1m0-15a3.5 3.5 0 0 1 0 6.8m2 2.5c3 .8 4 2.4 4 5.7"/>',
  person: '<circle cx="12" cy="8" r="3.6"/><path d="M5.2 20a6.8 5.5 0 0 1 13.6 0"/>',
  balance:
    '<path d="M12 3v17M7 21h10M3 6h18M5 6l-4 8a5 5 0 0 0 8 0L5 6m14 0-4 8a5 5 0 0 0 8 0l-4-8M1 14h8m6 0h8"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 6.5V12l4 2.5"/>',
  globe:
    '<circle cx="12" cy="12" r="9.5"/><ellipse cx="12" cy="12" rx="4" ry="9.5"/><path d="M2.5 12h19"/>',
  flash: '<path d="M14 2 4 14h7l-1 8 10-12h-7l1-8Z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.4"/>',
  pencil:
    '<path d="m4 15 12-12a1.5 1.5 0 0 1 2 0l3 3a1.5 1.5 0 0 1 0 2L9 20l-6 1 1-6Zm10-10 5 5"/>',
  flask: '<path d="M9 3h6m-5 0v6L4 18a2 2 0 0 0 1.7 3h12.6a2 2 0 0 0 1.7-3l-6-9V3M7 14h10"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
  accept: '<circle cx="12" cy="12" r="9.5"/><path d="m7.5 12 3 3 6-6"/>',
  rank: '<path d="m3 9 5-6h8l5 6-9 12L3 9Zm0 0h18M8 3l4 6 4-6m-4 6v12"/>',
  trophy: '<path d="M7 4h10v5a5 6 0 0 1-10 0Zm0 2H3q0 6 5 6m9-6h4q0 6-5 6m-4 3v5m-4 1h8"/>',
  target:
    '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2"/><path d="M12 1v5m0 12v5M1 12h5m12 0h5"/>',
  Flex: '<path d="m12 2 4 4-4 4-4-4 4-4ZM2 12l4-4 4 4-4 4-4-4Zm12 0 4-4 4 4-4 4-4-4Zm-2 2 4 4-4 4-4-4 4-4Z"/>',
  Duelist: '<path d="m4 20 6-10H5l12-7-5 10h6Z"/>',
  Sentinel: '<path d="M12 2 3.5 6v5q.5 7 8.5 11 8-4 8.5-11V6L12 2Zm0 5v9"/>',
  Initiator: '<path d="m3 5 8 7-8 7m9-14 8 7-8 7"/>',
  Controller: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18m-9-9v18M6 6l12 12"/>',
};

export function icon(name, size = 18) {
  return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24"
    stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    ${paths[name]}</svg>`;
}

export function avatar(index, size = 38) {
  const x = (index % 3) * 50,
    y = Math.floor(index / 3) * 50;
  return `<span aria-hidden="true" class="avatar" style="--size:${size}px;background-position:${x}% ${y}%"></span>`;
}
