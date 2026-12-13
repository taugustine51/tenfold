# Tenfold study notes

## 1. Follow a click through the code

- Start in [app.js](../static/app.js). Clicking **Join queue** sends a POST request. The browser never chooses a team.
- Open [web.py](../arena/web.py). The handler reads the session cookie and runs the database work on a thread so the event loop can keep handling sockets.
- Follow `Store.change` in [store.py](../arena/store.py). It checks who made the request, looks for a seat, then inserts a row if needed.
- Follow `allocate` into [matching.py](../arena/matching.py). `select_group` answers **who plays next**. `balance` answers **who plays together**.
- Find `create_match`. It saves a snapshot of every player's profile and links each active seat to one match. The transaction commits the whole roster together.
- Follow `ticker` in [web.py](../arena/web.py). It checks the database every 300 ms and wakes WebSocket clients when the revision changes. This polling interval is one component of latency.
- Return to `update` in [app.js](../static/app.js). The browser gets a fresh snapshot and ignores older revisions for the same player.

## 2. Draw the state changes

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Queued: Join
    Queued --> Idle: Leave
    Queued --> Ready: Ten eligible players
    Idle --> Ready: Demo with nine bots
    Ready --> Queued: Another player declined
    Ready --> Queued: Accepted but check timed out
    Ready --> Idle: Declined or missed deadline
    Ready --> Live: All ten accepted
    Live --> Idle: Host saved winner
    Live --> Idle: Host cancelled or two hours elapsed
```

- The two requeue paths apply to human matches. A demo closes when declined or expired.
- The ready deadline is 30 seconds. The server checks the timestamp even when the cleanup worker runs late.
- A browser disconnect leaves database state intact. The same cookie can retrieve the existing lobby. The clock keeps running.
- The host is the oldest selected player. If a host disappears during play, the two-hour deadline prevents a permanent reservation. A future version could transfer hosting by a player vote.

## 3. Explain the algorithm on a whiteboard

- **Count the choices.** Ten choose five equals 252. Each split appears twice if switching the labels counts as another solution. Fix one player on A and choose four of nine. That gives 126.
- **Score one split.** If A totals 7,501 and B totals 7,499, the gap is 2. If two splits have the same gap, prefer the one with more unique roles summed over both teams.
- **Define the guarantee.** The chosen split minimizes the rating gap for those ten players. Picking the ten is a separate queue policy. The algorithm can miss a better group elsewhere in the queue.
- **Give a counterexample.** A team of five players rated 1,500 has the same total as five rated 1,000, 1,250, 1,500, 1,750 and 2,000. The totals match perfectly even though individual experience differs.
- **Discuss cost.** With ten players there are always 126 candidates. For a general team size k, candidate count grows as C(2k−1, k−1), and each score scans 2k players. A larger format might use approximate search.
- **Name a tradeoff.** An outlier at the front may delay ten compatible people behind them. The rating restriction disappears at 60 seconds. Waiting for enough people can take longer.

## 4. Prove what happens when things go wrong

Run these from the project root in a second Ubuntu terminal. They use temporary databases.

```bash
make replay
make test
```

| Failure | Why the result stays consistent | Where to look |
| --- | --- | --- |
| Two joins arrive for one player | The first creates a seat. The next sees the same primary key and returns. | `Store.change` and `seats.player_id` |
| Two workers choose the same player | `BEGIN IMMEDIATE` takes the write reservation before the queue read. The second worker sees the first worker's committed seats. | `Store.connection` and `test_workers_compete_when_one_rating_window_unlocks_two_groups` |
| The process stops mid-write | Closing an uncommitted transaction rolls it back. Persisted deadlines are checked on startup. | `Store.connection` and `Store.tick` |
| A user disconnects at 9/10 | The next server retrieves the same ready check. A missed deadline releases the absent seat. Accepted players keep their queue times. | `make replay` and `tests/test_store.py` |
| A delayed response refers to an old match | Membership, match ID, status and deadline are verified together. | `decide` and `tests/test_http.py` |
| A host reports the winner twice | Repeating the same winner returns the saved result. A conflicting winner is rejected. | `decide` and `make replay` |
| A player changes names | History reads the roster snapshot recorded when the match formed. | `roster` and `with_rosters` |

**Vocabulary**

- **Invariant** means a rule that must always hold. Here, one player can have at most one active seat.
- **Idempotent** means repeating an operation has the same effect. Joining twice while seated still leaves one seat.
- **Transaction** means related writes commit together or roll back together.
- **Revision** is a number that increases after a state change. A missed notification is recoverable because a browser can fetch the latest state.
- **p95** is the 95th percentile. It helps reveal long waits that an average can hide.

## 5. Practice a two-minute demonstration

- **0–30 seconds.** Edit your profile, click **Try demo**, refresh, then accept before the clock runs out. Point out that the server remembers your seat.
- **30–55 seconds.** Compare team totals. Point out a repeated role. Explain why role coverage breaks ties. Report a result and expand its history row.
- **55–85 seconds.** Run `make replay`. Show the same match ID before and after reconnecting. Explain why retrying a request is safe.
- **85–120 seconds.** Show the simulator at one arrival per second, then at 0.1 with the same seed. Explain when a small community might prefer FIFO.

## 6. Defend a design decision

- **Why SQLite?** One local community can keep queue seats, assignments and results in a single transaction. The cost is one writer at a time. Measure write wait and transaction latency before changing databases.
- **Why HTTP and WebSockets together?** HTTP gives each action a clear response. The socket only announces that newer data exists. Reconnection uses the same read path as the initial page.
- **Why use the same balancer in both simulations?** Otherwise you change two variables at once and cannot tell whether selection or team assignment caused the difference.
- **What would you measure with real players?** Ready-check timeouts, long waits, abandonment by rating, host disputes and win rates by predicted advantage. A synthetic rating gap cannot answer those questions.

## 7. Make a change you can defend

- Predict what happens if the window starts at 200 instead of 100 points. Change `rating_window` in a branch, update its boundary tests and run the ten-seed experiment in [experiment.md](experiment.md).
- Document the result even if it contradicts your prediction. Explain which rule you would choose for a quiet community.
- Before putting a claim on your résumé, run the commands yourself and practice explaining the code behind the claim.

**Résumé bullet to adapt**

- Built a Python and SQLite 5v5 matchmaker with WebSocket lobby updates and transactional seat reservations. Tested reconnects and duplicate requests across two server instances.
- Compared queue policies on 1,000 simulated arrivals. Reduced the mean team rating gap by 32% at a cost of 10.8 seconds of additional average wait in one seeded scenario.
