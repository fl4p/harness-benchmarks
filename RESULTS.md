# Results by study

Costs include scored failures. ≥ marks incomplete usage. See [methods](METHODS.md). Study and arm labels are defined in the [glossary](GLOSSARY.md#arm-names-by-study).

| Study | Arm | Passed | Rate | Requests | Tools | USD | Cents per solve |
|---|---|---:|---:|---:|---:|---:|---:|
| crossover | fh-compact | 84/108 | 77.8% | 2,348 | 2,752 | 1.82698 | 2.1750 |
| crossover | fh-pi | 86/108 | 79.6% | 2,043 | 2,554 | 1.70423 | 1.9817 |
| crossover | pi-compact | 82/108 | 75.9% | 2,358 | 2,763 | ≥1.70770 | ≥2.0826 |
| crossover | pi-pi | 85/108 | 78.7% | 2,058 | 2,638 | 1.66038 | 1.9534 |
| evidence-fresh | both | 15/36 | 41.7% | 1,020 | 1,238 | 0.94647 | 6.3098 |
| evidence-fresh | evidence | 15/36 | 41.7% | 1,079 | 1,329 | ≥1.01014 | ≥6.7342 |
| evidence-fresh | review | 15/36 | 41.7% | 1,689 | 2,159 | 1.51693 | 10.1129 |
| evidence-pilot | both | 10/37 | 27.0% | 995 | 1,116 | 0.89671 | 8.9671 |
| evidence-pilot | evidence | 17/37 | 45.9% | 1,027 | 1,222 | 1.01482 | 5.9695 |
| evidence-pilot | review | 11/37 | 29.7% | 1,704 | 2,142 | 1.51489 | 13.7717 |
| fh-effort | high | 273/306 | 89.2% | 4,618 | 5,345 | 3.03306 | 1.1110 |
| fh-effort | low | 264/306 | 86.3% | 3,772 | 3,901 | 1.99257 | 0.7548 |
| guides | after | 48/48 | 100.0% | 160 | 112 | 0.08366 | 0.1743 |
| guides | before | 48/48 | 100.0% | 168 | 120 | 0.12290 | 0.2560 |
| harnesses | dsh | 83/108 | 76.9% | 2,227 | 2,978 | 2.07623 | 2.5015 |
| harnesses | freehand-compact-both | 86/108 | 79.6% | 2,475 | 3,002 | 2.19158 | 2.5483 |
| harnesses | openhands | 86/108 | 79.6% | 2,402 | 2,931 | 2.38139 | 2.7691 |
| harnesses | pi-minimal | 86/108 | 79.6% | 2,018 | 2,746 | 1.77700 | 2.0663 |
| neighbor-first | both | 233/474 | 49.2% | 10,812 | 13,405 | 9.64195 | 4.1382 |
| neighbor-first | neighbor | 235/474 | 49.6% | 11,509 | 14,265 | ≥10.45669 | ≥4.4497 |
| neighbor-repeat | both | 137/273 | 50.2% | 7,010 | 8,467 | ≥6.23379 | ≥4.5502 |
| neighbor-repeat | neighbor | 134/273 | 49.1% | 7,267 | 8,938 | 6.58353 | 4.9131 |
| pi-effort | high | 33/60 | 55.0% | 1,387 | 1,781 | ≥1.28317 | ≥3.8884 |
| pi-effort | low | 33/60 | 55.0% | 1,173 | 1,519 | 0.99735 | 3.0223 |
| swe8 | freehand-compact-both | 7/16 | 43.8% | 608 | 691 | 0.64564 | 9.2235 |
| swe8 | pi-minimal | 5/16 | 31.2% | 531 | 706 | 0.56107 | 11.2214 |
| terminal6 | freehand-compact-both | 11/12 | 91.7% | 178 | 169 | 0.38651 | 3.5137 |
| terminal6 | freehand-stock | 12/12 | 100.0% | 203 | 191 | 0.44247 | 3.6872 |
| terminal6 | pi-minimal | 12/12 | 100.0% | 180 | 172 | 0.42774 | 3.5645 |
| terminal8 | freehand-compact-both | 13/16 | 81.2% | 172 | 185 | 0.17408 | 1.3391 |
| terminal8 | pi-minimal | 13/16 | 81.2% | 132 | 149 | 0.11839 | 0.9107 |
| tools | freehand-compact-both | 12/12 | 100.0% | 69 | 60 | 0.07490 | 0.6242 |
| tools | pi-4tool | 12/12 | 100.0% | 64 | 64 | 0.05620 | 0.4683 |
| tools | pi-minimal | 12/12 | 100.0% | 50 | 42 | 0.04411 | 0.3676 |

## Four harnesses · 95% issue bootstrap intervals

| Harness | Pass rate | Cents per solve | Saving with Pi |
|---|---:|---:|---:|
| Pi · Bash only | 66.7–91.7% | 1.47–2.89 | — |
| DeepSeek Harness | 63.9–88.9% | 1.71–3.63 | 7.1–26.0% |
| FreeHand | 66.7–90.7% | 1.76–3.68 | 4.6–31.0% |
| OpenHands SDK | 66.7–91.7% | 1.94–3.89 | 18.1–32.0% |

## Minimal Pi · fully metered effort pairs

- high · 33/59 passed · 3.6996¢ per solve
- low · 33/59 passed · 2.8463¢ per solve

## Six-issue host pilot · outcomes only

- freehand-compact-both · 7/18 passed · 2 timeouts · 2 missing costs
- pi-4tool · 6/18 passed · 3 timeouts · 2 missing costs
- pi-minimal · 9/18 passed · 4 timeouts · 4 missing costs

## Public leaderboard · DeepSeek Flash

| Harnesses | Suite | Low passes | High passes | Low / high USD per solve | Low saving |
|---|---|---:|---:|---:|---:|
| original | deep-swe | 4,072/6,804 | 4,226/6,804 | 0.1415 / 0.1725 | 17.9% |
| original | terminal-bench-2.1 | 4,055/5,481 | 4,075/5,481 | 0.0329 / 0.0447 | 26.4% |
| original | both | 8,127/12,285 | 8,301/12,285 | 0.0873 / 0.1097 | 20.4% |
| added | deep-swe | 754/1,296 | 765/1,296 | 0.1270 / 0.1547 | 17.9% |
| added | terminal-bench-2.1 | 777/1,044 | 750/1,044 | 0.0308 / 0.0421 | 27.0% |
| added | both | 1,531/2,340 | 1,515/2,340 | 0.0782 / 0.0989 | 21.0% |
| all | deep-swe | 4,826/8,100 | 4,991/8,100 | 0.1393 / 0.1698 | 18.0% |
| all | terminal-bench-2.1 | 4,832/6,525 | 4,825/6,525 | 0.0325 / 0.0443 | 26.5% |
| all | both | 9,658/14,625 | 9,816/14,625 | 0.0859 / 0.1081 | 20.6% |

## Five harnesses on 500 issues · DeepSeek Ultrafast

498 of 500 issues have a grade for all 15 attempts and are counted here. 30 attempts on the other issues are left out. ≥ marks an arm with an incompletely metered attempt, whose cost counts as zero. Intervals are 95% issue bootstrap intervals.

| Harness | Passed | Rate | Requests | USD | Cents per solve | Passes vs Bash-only Pi | Saving with Bash-only Pi |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pi · Bash only | 833/1494 | 55.8% (51.7–59.8%) | 26,741 | ≥77.50 | ≥9.30 (8.22–10.55) | — | — |
| Pi · default tools | 822/1494 | 55.0% (50.9–59.0%) | 26,417 | ≥76.87 | ≥9.35 (8.24–10.64) | -11 passes · -0.7 points (-2.4 to +0.9) | 0.5% (-4.1 to 4.9%) |
| DeepSeek Harness | 821/1494 | 55.0% (50.9–59.0%) | 29,018 | ≥86.46 | ≥10.53 (9.31–11.95) | -12 passes · -0.8 points (-2.3 to +0.7) | 11.7% (7.9 to 15.2%) |
| FreeHand | 820/1494 | 54.9% (50.8–59.0%) | 31,440 | 88.09 | 10.74 (9.45–12.21) | -13 passes · -0.9 points (-2.4 to +0.7) | 13.4% (9.3 to 17.4%) |
| OpenHands SDK | 827/1494 | 55.4% (51.3–59.4%) | 31,884 | ≥87.77 | ≥10.61 (9.34–12.10) | -6 passes · -0.4 points (-1.9 to +1.2) | 12.3% (8.1 to 16.5%) |

### By cohort

| Cohort | Issues | Pi · Bash only | Pi · default tools | DeepSeek Harness | FreeHand | OpenHands SDK |
|---|---:|---:|---:|---:|---:|---:|
| archive | 248 | 362/744 · ≥12.60¢ | 359/744 · ≥12.46¢ | 363/744 · ≥13.95¢ | 351/744 · 14.56¢ | 364/744 · ≥14.22¢ |
| new | 250 | 471/750 · 6.77¢ | 463/750 · 6.94¢ | 458/750 · 7.82¢ | 469/750 · 7.88¢ | 463/750 · 7.77¢ |

Pass rate over all five arms by repository group: Django, all in the new cohort, 63.9% on 229 issues; other new issues, 41.3% on 21 issues; archive issues, none from Django, 48.4% on 248 issues.

Without the 1 issue with incompletely metered attempts (sympy__sympy-21271), the saving with Bash-only Pi is 0.4% against Pi · default tools, 11.6% against DeepSeek Harness, 12.6% against FreeHand, 12.2% against OpenHands SDK.

197 issues passed all 15 attempts and 141 passed none. The issues come from 11 repositories. 12 attempts timed out.
