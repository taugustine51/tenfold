# Does waiting for closer ratings help?

Run from the project root with Python 3.11 or newer.

```bash
python3 -m arena.simulate --players 1000 --seed 42 --rate 1
python3 -m unittest discover -s tests -p test_matching.py -v
```

## What changes between runs

- **FIFO** takes the first ten available players in queue order.
- **Adaptive** starts with the longest-waiting player. It takes the first nine
  others within 100 points of that player's rating. The radius grows by 100
  every ten seconds. At 60 seconds it accepts any rating.
- **Both** replay the same arrivals and call the same team balancer. This
  isolates the effect of deciding who enters a lobby.

The oldest player always gets a seat in the next group. This can hold up an
otherwise compatible group of ten if the oldest player is an outlier. The
60-second cutoff removes the rating restriction. A queue of nine still needs
a tenth player.

## How the team split works

1. Put the first player on team A. Swapping every team label would produce
   exactly the same matchup.
2. Pick four teammates from the remaining nine. There are 126 choices.
3. For each choice, calculate the absolute difference between team rating sums.
   A team totaling 7,501 against one totaling 7,499 has a gap of **2**.
4. Keep the smallest gap. Break ties by maximizing the sum of distinct
   preferred roles on the two sides. Flex counts as one role. Further ties
   go to the first assignment in queue order.

This finds the minimum gap for the chosen ten. It never searches all possible
groups in the larger queue. Roles remain preferences and can repeat.

## Measured example

One synthetic run with seed 42, 1,000 players and one arrival per second on
average produced 100 matches under each policy.

| Metric | FIFO mean | Adaptive mean | FIFO p95 | Adaptive p95 |
| --- | ---: | ---: | ---: | ---: |
| Wait per player, seconds | 4.58 | 15.38 | 11.23 | 36.59 |
| Team total gap per match, points | 10.04 | 6.84 | 34 | 17 |
| Lobby spread per match, points | 888.77 | 440.36 | 1,255 | 620 |

- **Wait** runs from queue entry to assignment. A p95 of 36.59 seconds
  means at least 95% of the 1,000 players were assigned by roughly that wait.
- **Gap** measures how close the two team totals are.
- **Spread** subtracts the lowest lobby rating from the highest. A small gap
  can hide a large spread if each team has very strong and very weak players.

The adaptive policy cost an extra **10.80 seconds** per player on average
in this example. It cut the average lobby spread by **448.41 points**.

## Does the result hold when traffic changes?

The comparison covers seeds 0–9 with 1,000 players per seed.
Each cell below averages ten run means. The same seeds at each rate keep
the player ratings and roles fixed while changing the time between arrivals.

| Arrivals per second | Queue | Wait (s) | Team gap | Lobby spread |
| ---: | --- | ---: | ---: | ---: |
| 0.1 | FIFO | 44.82 | 10.66 | 929.18 |
| 0.1 | Adaptive | 45.69 | 10.87 | 924.72 |
| 1 | FIFO | 4.48 | 10.66 | 929.18 |
| 1 | Adaptive | 17.20 | 7.17 | 466.17 |
| 4 | FIFO | 1.12 | 10.66 | 929.18 |
| 4 | Adaptive | 15.59 | 4.92 | 332.78 |

At low traffic the rating window often opens fully before ten players
arrive. The average team gap actually increased slightly. A small community
could test FIFO during quiet hours and offer a narrower rating window when
enough players are online.

Reproduce the traffic sweep with the same simulator.

```bash
python3 - <<'PY'
from statistics import fmean
from arena.simulate import compare

for rate in (0.1, 1.0, 4.0):
    runs = [compare(1000, seed, rate) for seed in range(10)]
    for policy in ("fifo", "adaptive"):
        print(rate, policy, {
            key: round(fmean(run[policy][key] for run in runs), 2)
            for key in ("wait_mean", "gap_mean", "spread_mean")
        })
PY
```

## Assumptions and limits

- Each simulated player arrives once. Independent exponential interarrival
  times model a steady traffic rate. Ratings are normal draws centered on
  1,500 with standard deviation 300, rounded and clipped to 100–3,000.
  Each of the five preferred roles is equally likely.
- The simulation advances to each arrival or rating-window change. It
  processes every full group and requires a multiple of ten players so
  nobody gets dropped from wait statistics. Percentiles use nearest rank.
- Results measure the queue model. They exclude server latency, declines,
  party constraints, rating errors and player departures. The simulation
  has no win outcomes, so it cannot establish real match fairness.
