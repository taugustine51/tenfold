# Tenfold

Private 5v5 matchmaking for one gaming community. Tenfold selects ten players, evaluates all 126 unique team splits, runs a ready check and records a host-reported result.

![Tenfold skyline with a player overlooking the city](static/skyline.png)

**Python · aiohttp · SQLite · WebSockets · JavaScript**

## Try it in a minute

Use Ubuntu with Python 3.12 or 3.14, venv and Make. The frontend ships with its fonts, artwork and JavaScript. No game API credentials or frontend build are needed.

```bash
make setup      # once per checkout
make run
```

Open [Tenfold](http://localhost:8765/). For a different port, run `make run PORT=9000`. Stop the foreground server with Ctrl+C.

1. **Edit** the suggested profile. Choose a name, preferred role and internal matchmaking rating (MMR).
2. **Try demo** opens a private ready check with nine bots. Refresh the page during the countdown, then **Accept match** within 30 seconds.
3. Compare the two team totals. Choose **Report result** and the winner. Expand the row in **History** to see both original lineups.
4. Open **Simulator**. Keep the seed fixed and change the arrival rate from 1 to 0.1 players per second. Watch how the value of waiting changes.

## Run a community session

- **Join queue** enters the human queue. **Leave queue** withdraws before assignment. Demo players never occupy a human queue seat.
- Use independent browser profiles for different players. Tabs in the same profile share a cookie. Reopen the same origin in that browser to recover a seat.
- `make private` starts a loopback server with a fresh invite code printed in the terminal. Each restart changes the code. The server retains player profiles and history in `data/arena.sqlite3`.
- For an isolated, trusted network, the CLI accepts `.venv/bin/python -m arena.web --host <private-interface-IP> --port 8765`. Replace the placeholder with an address assigned to the host. Non-loopback binds automatically require an invite. WSL networking can limit inbound access. This demo uses plain HTTP and is intended for local development or a trusted test network.
- The oldest selected player hosts the lobby. All ten players must accept. Play the game separately using the displayed teams. The host can record a winner or cancel. A result preserves the original ratings and roles. Ratings remain self-reported.

## Verify the engineering

| Command | What to look for |
| --- | --- |
| `make test` | Unit, transaction, HTTP and WebSocket tests with temporary databases |
| `make replay` | Ten clients, two server instances and twenty concurrent joins. Disconnect one client, resume on the other server, retry the result and check all histories. |
| `make simulate` | Two policies on the same 1,000 synthetic arrivals, with mean and p95 values |
| `.venv/bin/python -m arena.simulate --rate 0.1 --seed 42 --players 1000` | Lower-traffic comparison |

The replay runs two application instances in one Python process on separate loopback ports sharing one disposable SQLite file. It checks each step and exits with an error if a condition fails. The GitHub Actions workflow runs the tests, JavaScript syntax checks, replay and simulator on push and pull request.

### A measured tradeoff

With seed 42, 1,000 synthetic players and one arrival per second on average, both policies formed 100 matches.

| Metric | First ten waiting | Adaptive rating window |
| --- | ---: | ---: |
| Mean wait per player | 4.58 s | 15.38 s |
| 95th percentile wait | 11.23 s | 36.59 s |
| Mean gap between team totals | 10.04 | 6.84 |
| Mean highest-to-lowest rating spread | 888.77 | 440.36 |

The average team gap fell about **32%** at a cost of **10.80 extra seconds per player**. At 0.1 arrivals per second with the same seed, the average team gaps were equal. These are model measurements. They do not establish a win probability or actual game fairness. See [the experiment and ten-seed sweep](docs/experiment.md).

## How it works

```mermaid
flowchart LR
    U[Browser] -->|JSON actions| W[aiohttp]
    W -->|Transaction| S[(SQLite)]
    T[Deadline worker] -->|Every 300 ms| S
    W --> M[Queue selection and team scoring]
    T --> M
    T -->|WebSocket revision| U
    U -->|GET current state| W
    R[Seeded simulator] --> M
```

- **Selection.** Start with the oldest player. Pick the earliest nine others within 100 MMR of them. Widen the range by 100 every ten seconds. Remove the restriction at 60 seconds.
- **Assignment.** Keep the oldest player on team A. Choose four of the remaining nine. Minimize the absolute difference in team totals, then maximize distinct role preferences across the two sides.
- **Consistency.** A player has at most one active seat. SQLite reserves the writer before reading the queue. Match creation and all ten assignments commit together.
- **Recovery.** The server sends the latest revision over a WebSocket. The browser retrieves the current snapshot after changes or reconnection. A delayed ready response or result must reference the original match ID.

## Code map

| File | Responsibility |
| --- | --- |
| [matching.py](arena/matching.py) | Queue window, eligible players and exhaustive team split |
| [store.py](arena/store.py) and [schema.sql](arena/schema.sql) | Identity, transactions, seat ownership, deadlines and historical rosters |
| [web.py](arena/web.py) | HTTP commands, invite gate, WebSocket notifications and timer |
| [app.js](static/app.js) and [views.js](static/views.js) | Browser state, reconnects, lobby and history |
| [simulate.py](arena/simulate.py) and [simulator.js](static/simulator.js) | Repeatable experiment and interactive charts |
| [replay.py](arena/replay.py) | Two-server disconnect and retry demonstration |
| [tests](tests) | Independent scoring oracle, concurrent workers, HTTP and recovery tests |

## Design limits

- One community, one region label (US West), solo players. No Valorant integration, party constraints, latency measurement or automatic skill updates.
- A cookie identifies a browser. Clearing it loses access to that profile. A shared invite and host-reported results assume a trusted group. Before public deployment, add account recovery, encrypted transport, request limits and a way to dispute results.
- An offline queued player retains their place until they leave or reach a ready check. A disconnected host has two hours to return to a live lobby before it is cancelled.
- SQLite serializes writers on one machine. Revision notifications are community-wide. Multi-host deployment would need shared membership, a network database and narrower notifications.

See [study and interview notes](docs/field-guide.md) for the failure cases and a guided code walkthrough. [Artwork and font credits](docs/artwork.md) include the generation prompts and bundled font licenses.
