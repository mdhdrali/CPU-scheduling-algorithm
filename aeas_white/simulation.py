"""
AEAS — Adaptive Energy-Aware Scheduler
Python Simulation + Graph Generator
OS Course Project — Module 03

Install:  pip install matplotlib numpy
Run:      python simulation.py

Outputs:
  energy_comparison.png
  gantt_chart.png
  cumulative_energy.png
"""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
from copy import deepcopy

# ─── CONSTANTS ───
FREQ = {
    'sleep': {'mhz': 0,    'power': 0.005},
    'low':   {'mhz': 300,  'power': 0.15},
    'mid':   {'mhz': 600,  'power': 0.45},
    'high':  {'mhz': 1000, 'power': 1.2},
}
SHORT = 3       # ms — tasks predicted below this run HIGH
ALPHA = 0.7     # EWMA learning rate
THERMAL_LIMIT = 10.0  # mJ per-task budget

# ─── SAMPLE PROCESSES ───
SAMPLE = [
    {'pid': 1, 'arrival': 0, 'burst': 4, 'deadline': 8,  'priority': 2},
    {'pid': 2, 'arrival': 1, 'burst': 2, 'deadline': 6,  'priority': 1},
    {'pid': 3, 'arrival': 0, 'burst': 7, 'deadline': 20, 'priority': 0},
    {'pid': 4, 'arrival': 3, 'burst': 3, 'deadline': 11, 'priority': 2},
    {'pid': 5, 'arrival': 2, 'burst': 5, 'deadline': 18, 'priority': 0},
]

COLORS = {1: '#c9a84c', 2: '#4a90e2', 3: '#27ae60', 4: '#e87070', 5: '#8e44ad'}


def init_procs(src):
    result = []
    for p in src:
        q = dict(p)
        q.update({'remaining': p['burst'], 'done': False, 'start': None, 'finish': None})
        result.append(q)
    return result


def all_done(procs):
    return all(p['done'] for p in procs)


def pick_edf(procs, t):
    ready = [p for p in procs if not p['done'] and p['arrival'] <= t]
    return min(ready, key=lambda p: p['deadline']) if ready else None


def aeas_freq(task, t, ewma, budgets):
    """5-step AEAS frequency selector — returns (freq_name, reason_string)"""
    bud  = budgets[task['pid']]
    pred = ewma[task['pid']]

    # ③ Thermal
    if bud < THERMAL_LIMIT * 0.20:
        return 'low', f'THERMAL ({bud:.2f}mJ < 20%) -> force LOW'

    # ④ EWMA
    if pred < SHORT:
        return 'high', f'EWMA pred={pred:.1f}ms < {SHORT} -> short -> HIGH'

    # Priority
    if task['priority'] == 2:
        return 'high', 'Priority=HIGH (interactive) -> HIGH'

    # ⑤ Slack
    slack = task['deadline'] - t - task['remaining']
    if slack > task['remaining'] * 2:
        return 'low',  f'slack={slack} > 2*remaining={task["remaining"]} -> LOW'
    if slack > task['remaining']:
        return 'mid',  f'slack={slack} > remaining={task["remaining"]} -> MID'
    return 'high', f'slack={slack} <= remaining={task["remaining"]} -> urgent -> HIGH'


def run_aeas(src):
    procs   = init_procs(src)
    ewma    = {p['pid']: float(p['burst']) for p in procs}
    budgets = {p['pid']: THERMAL_LIMIT for p in procs}
    tline, energy, t, idle = [], 0.0, 0, 0

    while not all_done(procs) and t < 150:
        task = pick_edf(procs, t)

        # ① Sleep coalescing
        if task is None:
            idle += 1
            tline.append({'t': t, 'pid': 0, 'freq': 'sleep',
                          'power': FREQ['sleep']['power'], 'missed': False,
                          'note': f'idle_acc={idle} -> sleep coalescing'})
            energy += FREQ['sleep']['power']; t += 1
            continue

        idle = 0
        if task['start'] is None:
            task['start'] = t

        fname, reason = aeas_freq(task, t, ewma, budgets)
        pw = FREQ[fname]['power']
        budgets[task['pid']] = max(0, budgets[task['pid']] - pw)
        energy += pw

        entry = {'t': t, 'pid': task['pid'], 'freq': fname, 'power': pw, 'missed': False,
                 'note': f"P{task['pid']} [EDF dl={task['deadline']}] -> "
                         f"{fname.upper()} ({FREQ[fname]['mhz']}MHz) | {reason}"}
        tline.append(entry)
        task['remaining'] -= 1; t += 1

        if task['remaining'] == 0:
            ewma[task['pid']] = ALPHA * task['burst'] + (1 - ALPHA) * ewma[task['pid']]
            task['done'] = True; task['finish'] = t
            if t > task['deadline']:
                entry['missed'] = True

    return {'tline': tline, 'energy': round(energy, 3), 'procs': procs}


def run_rr(src, quantum=2):
    procs = init_procs(src)
    tline, energy, t = [], 0.0, 0
    queue, inq = [], set()

    while not all_done(procs) and t < 150:
        for p in procs:
            if not p['done'] and p['arrival'] <= t and p['pid'] not in inq:
                queue.append(p); inq.add(p['pid'])
        if not queue:
            tline.append({'t': t, 'pid': 0, 'freq': 'sleep',
                          'power': FREQ['sleep']['power'], 'missed': False})
            energy += FREQ['sleep']['power']; t += 1; continue

        task = queue[0]
        if task['start'] is None: task['start'] = t
        pw = FREQ['high']['power']
        tline.append({'t': t, 'pid': task['pid'], 'freq': 'high', 'power': pw, 'missed': False})
        energy += pw; task['remaining'] -= 1; t += 1

        if task['remaining'] == 0:
            task['done'] = True; task['finish'] = t; queue.pop(0)
            if t > task['deadline']: tline[-1]['missed'] = True
        elif (t - task['start']) % quantum == 0 and len(queue) > 1:
            queue.append(queue.pop(0))

    return {'tline': tline, 'energy': round(energy, 3), 'procs': procs}


def run_fcfs(src):
    procs = sorted(init_procs(src), key=lambda p: p['arrival'])
    tline, energy, t = [], 0.0, 0
    for task in procs:
        while t < task['arrival']:
            tline.append({'t': t, 'pid': 0, 'freq': 'sleep',
                          'power': FREQ['sleep']['power'], 'missed': False}); energy += FREQ['sleep']['power']; t += 1
        task['start'] = t
        for _ in range(task['burst']):
            pw = FREQ['high']['power']
            tline.append({'t': t, 'pid': task['pid'], 'freq': 'high', 'power': pw, 'missed': False})
            energy += pw; t += 1
        task['done'] = True; task['finish'] = t
        if t > task['deadline']: tline[-1]['missed'] = True
    return {'tline': tline, 'energy': round(energy, 3), 'procs': procs}


def metrics(r):
    done  = [p for p in r['procs'] if p['done']]
    waits = [(p['start'] or 0) - p['arrival'] for p in done]
    tats  = [(p['finish'] or 0) - p['arrival'] for p in done]
    miss  = sum(1 for p in done if (p['finish'] or 0) > p['deadline'])
    busy  = sum(1 for e in r['tline'] if e['pid'] != 0)
    return {
        'wait':  round(sum(waits)/len(waits), 1) if waits else 0,
        'tat':   round(sum(tats)/len(tats),   1) if tats  else 0,
        'miss':  miss,
        'util':  round(busy / max(len(r['tline']), 1) * 100, 1),
    }


def dark_style(ax, fig):
    fig.patch.set_facecolor('#0a0a0a')
    ax.set_facecolor('#111')
    ax.tick_params(colors='#555', labelsize=9)
    ax.xaxis.label.set_color('#777')
    ax.yaxis.label.set_color('#777')
    for spine in ax.spines.values(): spine.set_edgecolor('#222')
    ax.grid(True, color='#1a1a1a', linewidth=0.5, linestyle='--')


# ── PLOT 1: Energy Comparison ──
def plot_energy(results):
    names  = ['AEAS (Ours)', 'Round Robin', 'FCFS']
    vals   = [results[k]['energy'] for k in ['aeas', 'rr', 'fcfs']]
    colors = ['#c9a84c', '#4a90e2', '#e87070']

    fig, ax = plt.subplots(figsize=(9, 5))
    dark_style(ax, fig)

    bars = ax.bar(names, vals, color=colors, width=0.45, edgecolor='#000', linewidth=0.8)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.2,
                f'{v:.3f} mJ', ha='center', va='bottom',
                color='#e0e0e0', fontsize=10, fontweight='bold', fontfamily='monospace')

    base   = vals[2]
    saving = (base - vals[0]) / base * 100
    ax.annotate(f'AEAS saves {saving:.1f}%\nvs FCFS baseline',
                xy=(0, vals[0]), xytext=(0.7, vals[2]*0.65),
                arrowprops=dict(arrowstyle='->', color='#c9a84c', lw=1.5),
                color='#c9a84c', fontsize=9, fontfamily='monospace', ha='center')

    ax.set_ylabel('Energy Consumption (mJ)', fontsize=10)
    ax.set_title('Energy Comparison: AEAS vs Baselines',
                 color='#ffffff', fontsize=13, fontweight='bold', pad=14)
    ax.set_ylim(0, max(vals) * 1.3)
    fig.tight_layout()
    fig.savefig('energy_comparison.png', dpi=150, bbox_inches='tight', facecolor='#0a0a0a')
    plt.close(fig)
    print('  [saved] energy_comparison.png')


# ── PLOT 2: Gantt ──
def plot_gantt(r, title='AEAS — Gantt Chart (Module 01)'):
    tl   = r['tline']
    pids = sorted({e['pid'] for e in tl if e['pid'] != 0})
    freq_alpha = {'sleep': 0.1, 'low': 0.28, 'mid': 0.55, 'high': 0.95}

    fig, axes = plt.subplots(len(pids)+1, 1, figsize=(14, len(pids)*1.05+1.5),
                              gridspec_kw={'hspace': 0.1})
    fig.patch.set_facecolor('#0a0a0a')

    for ax_i, pid in enumerate(pids):
        ax = axes[ax_i]
        ax.set_facecolor('#111')
        ax.set_xlim(0, len(tl)); ax.set_ylim(0, 1); ax.set_yticks([])
        ax.set_ylabel(f'P{pid}', color=COLORS.get(pid,'#888'), fontsize=9,
                      fontfamily='monospace', rotation=0, labelpad=20, va='center')
        for sp in ax.spines.values(): sp.set_edgecolor('#1e1e1e')
        ax.tick_params(colors='#333', labelsize=7)
        for e in tl:
            alpha = freq_alpha.get(e['freq'], 0.1)
            c = COLORS.get(e['pid'], '#444') if e['pid']==pid else '#1a1a1a'
            if e['pid'] != pid: alpha = 0.07
            ax.barh(0.5, 1, left=e['t'], height=0.65, color=c, alpha=alpha, linewidth=0)
        p_obj = next((p for p in r['procs'] if p['pid']==pid), None)
        if p_obj:
            ax.axvline(p_obj['deadline'], color='#ff4444', lw=0.7, linestyle='--', alpha=0.6)
        if ax_i < len(pids)-1: ax.set_xticks([])

    fc = axes[-1]
    fc.set_facecolor('#0d0d0d'); fc.set_xlim(0, len(tl)); fc.set_ylim(0, 1); fc.set_yticks([])
    fc.set_ylabel('freq', color='#444', fontsize=8, fontfamily='monospace', rotation=0, labelpad=20, va='center')
    fc_colors = {'sleep': '#1a1a1a', 'low': '#27ae60', 'mid': '#c9a84c', 'high': '#e87070'}
    for e in tl:
        fc.barh(0.5, 1, left=e['t'], height=0.55, color=fc_colors.get(e['freq'],'#111'), alpha=0.55, linewidth=0)
    fc.set_xlabel('Time (ms)', color='#555', fontsize=9)
    fc.tick_params(colors='#333', labelsize=7)
    for sp in fc.spines.values(): sp.set_edgecolor('#1e1e1e')

    legend = [mpatches.Patch(color='#27ae60', alpha=0.8, label='LOW 300MHz'),
              mpatches.Patch(color='#c9a84c', alpha=0.8, label='MID 600MHz'),
              mpatches.Patch(color='#e87070', alpha=0.8, label='HIGH 1000MHz'),
              mpatches.Patch(color='#ff4444', alpha=0.6, label='Deadline')]
    axes[0].legend(handles=legend, loc='upper right', framealpha=0.3, facecolor='#1a1a1a',
                   edgecolor='#333', fontsize=8, labelcolor='#aaa')

    fig.suptitle(title, color='#fff', fontsize=12, fontweight='bold', y=1.01)
    fig.tight_layout()
    fig.savefig('gantt_chart.png', dpi=150, bbox_inches='tight', facecolor='#0a0a0a')
    plt.close(fig)
    print('  [saved] gantt_chart.png')


# ── PLOT 3: Cumulative Energy ──
def plot_cumulative(results):
    fig, ax = plt.subplots(figsize=(12, 5))
    dark_style(ax, fig)

    cfgs = [('aeas','AEAS (Ours)','#c9a84c','-',2.2),
            ('rr',  'Round Robin','#4a90e2','--',1.8),
            ('fcfs','FCFS',       '#e87070',':',1.8)]
    mxL = max(len(results[k]['tline']) for k in ['aeas','rr','fcfs'])

    for key, label, color, ls, lw in cfgs:
        tl  = results[key]['tline']
        s, out = 0.0, []
        for i in range(mxL):
            s += tl[i]['power'] if i < len(tl) else 0
            out.append(round(s, 3))
        ax.plot(out, label=label, color=color, linestyle=ls, linewidth=lw, alpha=0.9)

    ax.fill_between(range(mxL),
                    [results['aeas']['tline'][i]['power'] if i < len(results['aeas']['tline']) else 0
                     for i in range(mxL)], 0, alpha=0.05, color='#c9a84c')
    ax.set_xlabel('Time (ms)', fontsize=10)
    ax.set_ylabel('Cumulative Energy (mJ)', fontsize=10)
    ax.set_title('Cumulative Energy Over Time — AEAS vs Baselines',
                 color='#fff', fontsize=13, fontweight='bold', pad=14)
    ax.legend(framealpha=0.3, facecolor='#1a1a1a', edgecolor='#333', labelcolor='#ccc', fontsize=10)
    fig.tight_layout()
    fig.savefig('cumulative_energy.png', dpi=150, bbox_inches='tight', facecolor='#0a0a0a')
    plt.close(fig)
    print('  [saved] cumulative_energy.png')


# ── CONSOLE TABLE ──
def print_table(results):
    print('\n  ' + '─' * 76)
    print(f"  {'Algorithm':<22} {'Energy':>9} {'Saved':>9} {'Avg Wait':>10} {'Avg TAT':>9} {'Misses':>8} {'Util%':>7}")
    print('  ' + '─' * 76)
    base = results['fcfs']['energy']
    for name, key in [('AEAS (Ours)','aeas'),('Round Robin','rr'),('FCFS','fcfs')]:
        r = results[key]; m = metrics(r)
        saved = f"{((base-r['energy'])/base*100):.1f}%" if key != 'fcfs' else 'baseline'
        print(f"  {name:<22} {r['energy']:>9.3f} {saved:>9} {m['wait']:>10} {m['tat']:>9} {m['miss']:>8} {m['util']:>7}%")
    print('  ' + '─' * 76)
    print(f"\n  AEAS saves {((base-results['aeas']['energy'])/base*100):.1f}% energy vs FCFS")
    print(f"  AEAS saves {((results['rr']['energy']-results['aeas']['energy'])/results['rr']['energy']*100):.1f}% energy vs Round Robin\n")


# ── MAIN ──
if __name__ == '__main__':
    print('\n  AEAS — Python Simulation + Graph Generator')
    print('  ' + '─' * 46)

    results = {
        'aeas': run_aeas(SAMPLE),
        'rr':   run_rr(SAMPLE),
        'fcfs': run_fcfs(SAMPLE),
    }

    print_table(results)

    print('  Generating graphs...')
    plot_energy(results)
    plot_gantt(results['aeas'])
    plot_cumulative(results)

    print('\n  Done. Insert the PNG files into your report.\n')
