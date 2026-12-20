# How stable is the Harness Leaderboard cost ranking?

20 December 2026 · [Source and settings](harness-leaderboard-source.md) · [Local comparison](harness-four.md) · [Reproduction script](../benchmarks/harness/leaderboard_cost.py)

I reproduced the 21 positions in the screenshot from [release v0.1.18](https://huggingface.co/buckets/harness-hub/harness-leaderboard/tree/releases/v0.1.18/20261217T171304Z). The public [v0.1.20 board](https://huggingface.co/buckets/harness-hub/harness-leaderboard/tree/releases/v0.1.20/20261220T075659Z) adds four harnesses, with Goose at $0.07988 ahead of Vibe. This is a reanalysis of completed attempts. I ran no paid inference.

## What changes the order?

| USD per scored attempt | All models | Excluding Flint | DeepSeek Flash high |
|---|---:|---:|---:|
| Mistral Vibe | 0.08029 | 0.07016 | 0.07001 |
| OpenHands SDK | 0.08076 | 0.07719 | 0.07512 |
| fx | 0.08087 | 0.06390 | 0.07984 |
| Pi | 0.10876 | 0.07110 | 0.06592 |
| DeepSeek Harness | 0.12378 | 0.10711 | 0.08268 |
| Antigravity | 0.19361 | 0.11914 | 0.07971 |

Vibe ranked cheapest in 44.1% of task resamples, fx in 31.2% and OpenHands in 24.5%. These frequencies describe sensitivity to the sampled tasks. They are not posterior probabilities. The screenshot's first three cost estimates span less than 0.73%. Vibe's board score was 41.38%, OpenHands' 49.09% and fx's 42.96%. Cost alone misses this tradeoff.

| Difference per attempt | Estimate | Paired 95% interval |
|---|---:|---:|
| OpenHands minus Vibe | $0.00048 | −$0.00323 to $0.00393 |
| fx minus Vibe | $0.00058 | −$0.00441 to $0.00558 |
| fx minus OpenHands | $0.00010 | −$0.00446 to $0.00469 |
| Pi minus Vibe | $0.02848 | $0.02343 to $0.03371 |
| DeepSeek Harness minus OpenHands | $0.04301 | $0.03617 to $0.05057 |
| Antigravity minus Vibe | $0.11332 | $0.10150 to $0.12553 |
| OpenHands minus Pi, DeepSeek high only | $0.00921 | $0.00646 to $0.01194 |

Flint costs $0.25941 on Pi and $0.09506 on OpenHands. With a one-fifth model weight that gap contributes $0.03287 to Pi's $0.02800 overall premium. The other models collectively offset part of it. Removing Flint is an exploratory sensitivity analysis. The result illustrates why model weights should reflect expected use.

## Why our costs are lower

For DeepSeek high, board Pi averaged 75.6 calls, 65,049 output tokens and 7.22 million cached input tokens. [Our 108 Pi attempts](harness-samples/four.csv) averaged 18.7 calls, 12,641 output tokens and 522,000 cached input tokens. The board used four Pi tools, different providers, different time limits and 195 tasks from two benchmarks. Our Bash-only Pi ran 36 historical Python repairs on Fireworks 1214. These differences prevent attributing the gap to a single harness feature.

At the local rates of $0.15 uncached input, $0.003 cached input and $0.60 output per million, the board's Pi usage would cost $0.07580 per attempt versus the reported $0.06592. Our observed usage cost $0.01645 per attempt. Repricing holds usage and cache hits fixed. It cannot predict how a new provider would change either.

## Reproduction

Download [trials.csv.gz](https://huggingface.co/buckets/harness-hub/harness-leaderboard/resolve/releases/v0.1.18/20261217T171304Z/trials.csv.gz) into a temporary directory. The downloaded SHA-256 matched the [release index](https://huggingface.co/buckets/harness-hub/harness-leaderboard/resolve/releases/v0.1.18/20261217T171304Z/index.json) at `9f45f64df2cf89416e0a467ca876a67cb2a8d482a65341b63976d5523e8dda3b`. Run from the repository root with Python and NumPy.

```bash
/bin/bash -c 'python3 -B benchmarks/harness/leaderboard_cost.py "$1"' _ /path/to/trials.csv.gz
```

I kept 85,993 scored attempts after dropping infrastructure exclusions and the deprecated Ripple model. Each setup uses the mean recorded trial cost, then equal effort weights within model and equal weights across five models. Two setups lack one attempt each. Missing auxiliary token and call fields count as zero. All scored costs were present. Infrastructure retries can add real spend.

I drew 20,000 paired bootstrap samples with seed 20261220, resampling 108 DeepSWE and 87 Terminal-Bench 2.1 tasks separately. Each draw keeps all repeats, models and harnesses together for a task. The intervals are exploratory percentile intervals, without adjustment for multiple comparisons or selection of the cheapest rows. They capture task mix uncertainty conditional on these observed runs. They do not address provider drift, correlated tasks within projects or future model changes.
