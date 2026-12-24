"""Recompute the published summaries and two SVG figures using Python 3.10+."""
import csv
import random
from collections import defaultdict
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PI = 'pi-minimal'
FH = 'freehand-compact-both'
NAMES = {PI: 'Pi · Bash only', 'dsh': 'DeepSeek Harness', FH: 'FreeHand', 'openhands': 'OpenHands SDK'}


def read(name):
    with (ROOT / 'data' / name).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def passes(rows):
    return sum(int(r['passed']) for r in rows)


def cents(rows):
    return 100 * sum(float(r['usd']) for r in rows) / passes(rows)


def interval(values):
    ordered = sorted(values)
    return tuple(ordered[round(p * (len(values)-1))] for p in (0.025, 0.975))


def bootstrap(arms):
    """Use one common draw of issues across arms, carrying all rounds along."""
    tasks = sorted({r['task'] for r in arms[PI]})
    totals = {}
    for arm, rows in arms.items():
        by_task = defaultdict(list)
        for row in rows:
            by_task[row['task']].append(row)
        totals[arm] = [(passes(by_task[t]), sum(float(r['usd']) for r in by_task[t]))
                       for t in tasks]
    rng = random.Random(20261220)
    draws = defaultdict(list)
    for _ in range(20_000):
        indices = rng.choices(range(len(tasks)), k=len(tasks))
        cost = {}
        for arm, data in totals.items():
            n, usd = map(sum, zip(*(data[i] for i in indices)))
            draws[arm, 'rate'].append(100 * n / len(arms[arm]))
            cost[arm] = 100 * usd / n
            draws[arm, 'cost'].append(cost[arm])
        for arm in arms:
            draws[arm, 'saving'].append(100 * (1 - cost[PI] / cost[arm]))
    return {key: interval(values) for key, values in draws.items()}


def summaries(groups, public, ci):
    print('# Results by study\n')
    print('Costs include scored failures. ≥ marks incomplete usage. See [methods](METHODS.md). '
          'Study and arm labels are defined in the [glossary](GLOSSARY.md#arm-names-by-study).\n')
    print('| Study | Arm | Passed | Rate | Requests | Tools | USD | Cents per solve |')
    print('|---|---|---:|---:|---:|---:|---:|---:|')
    for study, arms in groups.items():
        for arm, rows in arms.items():
            mark = '≥' if any(int(r['unpriced_requests']) for r in rows) else ''
            total = sum(float(r['usd']) for r in rows)
            req = sum(int(r['requests']) for r in rows)
            tools = sum(int(r['tools']) for r in rows)
            print(f'| {study} | {arm} | {passes(rows)}/{len(rows)} | {passes(rows)/len(rows):.1%} '
                  f'| {req:,} | {tools:,} | {mark}{total:.5f} | {mark}{cents(rows):.4f} |')
    print('\n## Four harnesses · 95% issue bootstrap intervals\n')
    print('| Harness | Pass rate | Cents per solve | Saving with Pi |')
    print('|---|---:|---:|---:|')
    for arm, name in NAMES.items():
        lo, hi = ci[arm,'rate']
        a, b = ci[arm,'cost']
        x, y = ci[arm,'saving']
        saving = '—' if arm == PI else f'{x:.1f}–{y:.1f}%'
        print(f'| {name} | {lo:.1f}–{hi:.1f}% | {a:.2f}–{b:.2f} | {saving} |')
    print('\n## Minimal Pi · fully metered effort pairs\n')
    effort = groups['pi-effort']
    incomplete = {r['task'] for rows in effort.values() for r in rows if int(r['unpriced_requests'])}
    for arm, rows in effort.items():
        priced = [r for r in rows if r['task'] not in incomplete]
        print(f"- {arm} · {passes(priced)}/{len(priced)} passed · {cents(priced):.4f}¢ per solve")
    print('\n## Six-issue host pilot · outcomes only\n')
    pilot = read('swe6.csv')
    for arm in sorted({r['arm'] for r in pilot}):
        rows = [r for r in pilot if r['arm'] == arm]
        timeouts = sum(int(r['timeout']) for r in rows)
        missing = sum(int(r['missing_cost']) for r in rows)
        print(f'- {arm} · {passes(rows)}/{len(rows)} passed · {timeouts} timeouts · {missing} missing costs')
    print('\n## Public leaderboard · DeepSeek Flash\n')
    print('| Harnesses | Suite | Low passes | High passes | Low / high USD per solve | Low saving |')
    print('|---|---|---:|---:|---:|---:|')
    for group in ['original', 'added', 'all']:
        for suite in ['deep-swe', 'terminal-bench-2.1', 'both']:
            rows = [r for r in public if group in ('all', r['group'])
                    and suite in ('both', r['benchmark'])]
            parts, costs = [], []
            for effort in ('low', 'high'):
                n = sum(int(r[effort+'_passes']) for r in rows)
                total = sum(int(r[effort+'_attempts']) for r in rows)
                parts.append(f'{n:,}/{total:,}')
                costs.append(sum(float(r[effort+'_cost']) for r in rows) / n)
            low, high = costs
            print(f'| {group} | {suite} | {parts[0]} | {parts[1]} | {low:.4f} / {high:.4f} '
                  f'| {1-low/high:.1%} |')


ULTRA = {PI: 'Pi · Bash only', 'pi-stock': 'Pi · default tools', 'dsh': 'DeepSeek Harness',
         FH: 'FreeHand', 'openhands': 'OpenHands SDK'}


def ultra():
    """500 issues on the Ultrafast route: totals and issue-paired intervals against Bash-only Pi."""
    rows = read('ultra500.csv')
    cells = defaultdict(list)
    for r in rows:
        cells[r['task']].append(r)
    done = {t for t, rs in cells.items() if all(r['status'] != 'ungraded' for r in rs)}
    tasks = sorted(done)
    arms = defaultdict(list)
    for r in rows:
        if r['task'] in done:
            arms[r['arm']].append(r)
    cost = lambda rs: sum(float(r['usd'] or 0) for r in rs)
    per = lambda rs: 100 * cost(rs) / passes(rs)
    columns = {}
    for arm, rs in arms.items():
        by_task = defaultdict(list)
        for r in rs:
            by_task[r['task']].append(r)
        columns[arm] = ([passes(by_task[t]) for t in tasks], [cost(by_task[t]) for t in tasks])
    rng = random.Random(20261224)
    draws = defaultdict(list)
    for _ in range(20_000):
        idx = rng.choices(range(len(tasks)), k=len(tasks))
        sums = {arm: (sum(map(p.__getitem__, idx)), sum(map(u.__getitem__, idx)))
                for arm, (p, u) in columns.items()}
        for arm, (n, usd) in sums.items():
            draws[arm, 'rate'].append(100 * n / len(arms[arm]))
            draws[arm, 'cost'].append(100 * usd / n)
            draws[arm, 'gap'].append(100 * (n - sums[PI][0]) / len(arms[arm]))
            draws[arm, 'saving'].append(100 * (1 - sums[PI][1] / sums[PI][0] * n / usd))
    ci = {key: interval(values) for key, values in draws.items()}
    print('\n## Five harnesses on 500 issues · DeepSeek Ultrafast\n')
    print(f'{len(tasks)} of {len(cells)} issues have a grade for all 15 attempts and are counted here. '
          f'{len(rows) - sum(len(v) for v in arms.values())} attempts on the other issues are left out. '
          '≥ marks an arm with an incompletely metered attempt, whose cost counts as zero. '
          'Intervals are 95% issue bootstrap intervals.\n')
    print('| Harness | Passed | Rate | Requests | USD | Cents per solve | Passes vs Bash-only Pi | Saving with Bash-only Pi |')
    print('|---|---:|---:|---:|---:|---:|---:|---:|')
    for arm, name in ULTRA.items():
        rs = arms[arm]
        mark = '≥' if any(r['usd'] == '' for r in rs) else ''
        lo, hi = ci[arm, 'rate']
        a, b = ci[arm, 'cost']
        gap = '—' if arm == PI else (f"{passes(rs) - passes(arms[PI]):+d} passes · "
                                     f"{100 * (passes(rs) - passes(arms[PI])) / len(rs):+.1f} points "
                                     f"({ci[arm, 'gap'][0]:+.1f} to {ci[arm, 'gap'][1]:+.1f})")
        saving = '—' if arm == PI else (f"{100 * (1 - per(arms[PI]) / per(rs)):.1f}% "
                                        f"({ci[arm, 'saving'][0]:.1f} to {ci[arm, 'saving'][1]:.1f}%)")
        print(f'| {name} | {passes(rs)}/{len(rs)} | {passes(rs) / len(rs):.1%} ({lo:.1f}–{hi:.1f}%) '
              f"| {sum(int(r['requests']) for r in rs):,} | {mark}{cost(rs):.2f} "
              f'| {mark}{per(rs):.2f} ({a:.2f}–{b:.2f}) | {gap} | {saving} |')
    print('\n### By cohort\n')
    print('| Cohort | Issues | ' + ' | '.join(ULTRA.values()) + ' |')
    print('|---|---:|' + '---:|' * len(ULTRA))
    for cohort in ('archive', 'new'):
        part = {arm: [r for r in rs if r['cohort'] == cohort] for arm, rs in arms.items()}
        n = len({r['task'] for r in part[PI]})
        print(f'| {cohort} | {n} | ' + ' | '.join(
            f"{passes(part[arm])}/{len(part[arm])} · "
            f"{'≥' if any(r['usd'] == '' for r in part[arm]) else ''}{per(part[arm]):.2f}¢" for arm in ULTRA) + ' |')
    django = lambda r: r['task'].startswith('django__')
    everything = [r for rs in arms.values() for r in rs]
    groups = [('Django, all in the new cohort', [r for r in everything if django(r)]),
              ('other new issues', [r for r in everything if not django(r) and r['cohort'] == 'new']),
              ('archive issues, none from Django', [r for r in everything if r['cohort'] == 'archive'])]
    print('\nPass rate over all five arms by repository group: ' + '; '.join(
        f"{name}, {passes(rs) / len(rs):.1%} on {len({r['task'] for r in rs})} issues" for name, rs in groups) + '.')
    partial = {r['task'] for r in everything if r['usd'] == ''}
    rest = {arm: [r for r in rs if r['task'] not in partial] for arm, rs in arms.items()}
    print(f"\nWithout the {len(partial)} issue with incompletely metered attempts ({', '.join(sorted(partial))}), "
          'the saving with Bash-only Pi is ' + ', '.join(
              f"{100 * (1 - per(rest[PI]) / per(rest[arm])):.1f}% against {name}"
              for arm, name in ULTRA.items() if arm != PI) + '.')
    solved = [sum(columns[arm][0][i] for arm in ULTRA) for i in range(len(tasks))]
    repos = {t.rsplit('-', 1)[0] for t in tasks}
    print(f'\n{sum(n == 15 for n in solved)} issues passed all 15 attempts and {sum(n == 0 for n in solved)} passed none. '
          f'The issues come from {len(repos)} repositories. '
          f"{sum(r['status'] == 'timeout' for rs in arms.values() for r in rs)} attempts timed out.")


INK, MUTED, TEAL, BLUE = '#102b41', '#44596d', '#007466', '#3a5e9d'


class Figure:
    def __init__(self, title, subtitle, height):
        self.items = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" '
                      f'viewBox="0 0 1000 {height}" font-family="Arial, sans-serif">',
                      f'<title>{escape(title)}</title>', '<rect width="100%" height="100%" fill="#f7fafc"/>']
        self.text(36, 45, title, 30, bold=True)
        self.text(36, 78, subtitle, 19, MUTED)

    def text(self, x, y, value, size=20, color=INK, anchor='start', bold=False):
        self.items.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                          f'fill="{color}" font-weight="{700 if bold else 400}">{escape(value)}</text>')

    def line(self, x, y, x2, y2, color, width=2):
        self.items.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" '
                          f'stroke="{color}" stroke-width="{width}"/>')

    def save(self, name):
        (ROOT / 'plots' / name).write_text('\n'.join(self.items + ['</svg>', '']), encoding='utf-8')


def costs(arms, ci):
    fig = Figure('Bash-only Pi had the lowest cost per verified fix',
                 '36 Python issues × 3 rounds per harness   /   DeepSeek V4.1 Flash 1214 · high effort', 432)
    fig.text(36, 128, 'Harness', 17, MUTED, bold=True)
    fig.text(265, 128, 'US cents per solve', 17, MUTED, bold=True)
    fig.text(940, 128, 'Passed', 17, MUTED, 'end', True)
    for tick in range(4):
        x = 265 + 145*tick
        fig.line(x, 143, x, 350, '#d6e0e8')
        fig.text(x, 373, str(tick), 16, MUTED, 'middle')
    for i, (arm, name) in enumerate(NAMES.items()):
        y = 169 + 52*i
        color = TEAL if arm == PI else BLUE
        cost = cents(arms[arm])
        fig.text(36, y+7, name, 21, bold=arm == PI)
        x = 265 + cost*145
        fig.line(265, y, x, y, color, 24)
        fig.text(x+13, y+7, f'{cost:.2f}¢', 20, color, bold=True)
        fig.text(940, y+7, f'{passes(arms[arm])}/{len(arms[arm])}', 21, INK, 'end', True)
    lo, hi = ci[FH, 'saving']
    fig.text(36, 410, f'Pi saved {1-cents(arms[PI])/cents(arms[FH]):.1%} vs FreeHand per solve. '
             f'Paired 95% bootstrap interval for savings: {lo:.1f}–{hi:.1f}%.', 19, MUTED)
    fig.save('cost.svg')


def rounds(arms):
    fig = Figure('The lead changed on the same eight tasks',
                 'Terminal-Bench 2.1 subset   /   Verified solves out of eight in each round', 406)
    for x, label in [(320,'Round 1'),(700,'Round 2')]:
        fig.text(x, 126, label, 19, MUTED, 'middle', True)
    for n in range(5,9):
        y = 157 + (8-n)*53
        fig.line(320, y, 700, y, '#d6e0e8')
    for arm, color in [(FH, BLUE), (PI, TEAL)]:
        rows = arms[arm]
        scores = [passes([r for r in rows if r['round']==i]) for i in ('1','2')]
        a, b = [157+(8-n)*53 for n in scores]
        fig.line(320,a,700,b,color,5)
        for x,y in [(320,a),(700,b)]:
            fig.items.append(f'<circle cx="{x}" cy="{y}" r="8" fill="{color}"/>')
        fig.text(297,a+7,f'{NAMES[arm]}   {scores[0]}/8',21,color,'end',True)
        fig.text(723,b+7,f'{scores[1]}/8   {NAMES[arm]}',21,color,bold=True)
    fig.text(36,378,'Both finished at 13/16. A single round would have picked a different winner each time.',20)
    fig.save('rounds.svg')


if __name__ == '__main__':
    data = defaultdict(lambda: defaultdict(list))
    for row in read('local.csv'):
        data[row['study']][row['arm']].append(row)
    intervals = bootstrap(data['harnesses'])
    summaries(data, read('leaderboard.csv'), intervals)
    ultra()
    costs(data['harnesses'], intervals)
    rounds(data['terminal8'])
