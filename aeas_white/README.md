# AEAS — Adaptive Energy-Aware Scheduler
## OS Course Project

---

### What is AEAS?

AEAS (Adaptive Energy-Aware Scheduler) is a novel CPU scheduling algorithm that minimises energy consumption on mobile and embedded systems without compromising deadline adherence or performance.

It combines **three mechanisms not found together in any standard algorithm**:

1. **EWMA Burst Prediction** — learns each task's actual execution history to predict the next burst (α = 0.7), running short tasks at HIGH frequency and long tasks at scaled-down frequency
2. **Thermal Budget Tokens** — each task has a per-task energy budget (10 mJ); when budget < 20%, CPU throttles to LOW frequency to prevent overheating
3. **Sleep Coalescing** — batches idle ticks into deep sleep (0.005W) instead of polling at C1 halt (0.15W), saving transition energy

---

### Project Files

| File | Module | Purpose |
|------|--------|---------|
| `index.html` | 02 — GUI | Open in Chrome. Interactive simulator with Step+1 mode, Gantt chart, comparison tab |
| `aeas.c` | 01 — Core | C implementation. Compile and run to see decision log and comparison results |
| `simulation.py` | 03 — Analysis | Python simulation + matplotlib graph generator |
| `AEAS_Project_Report.docx` | Report | Full written report with all 5 guidelines, pseudocode, results table |

---

### How to Run

**Web Simulator (Module 02):**
```
Open index.html in Google Chrome
Click "Load Sample" → "Run Full" or use "Step +1" to walk through tick by tick
```

**C Implementation (Module 01):**
```bash
gcc -o aeas aeas.c -lm
./aeas
```

**Python Graphs (Module 03):**
```bash
pip install matplotlib numpy
python simulation.py
# Outputs: energy_comparison.png, gantt_chart.png, cumulative_energy.png
```

---

### Algorithm — 5-Step Decision Pipeline

```
function AEAS(ready_queue, t, ewma[], budgets[]):

  // ① Sleep coalescing
  if ready_queue.empty():
    idle_acc++; return (null, SLEEP)  // deep sleep 0.005W
  idle_acc = 0

  // ② EDF base selection
  task = min(ready_queue, key=task.deadline)

  // ③ Thermal budget check
  if budgets[task] < 0.20 × THERMAL_LIMIT:
    return (task, LOW)  // forced cooldown

  // ④ EWMA burst prediction
  if ewma[task] < SHORT_THRESHOLD (3ms):
    return (task, HIGH)  // finish short tasks fast

  // ⑤ Slack-based frequency scaling
  slack = task.deadline - t - task.remaining
  if priority == HIGH: return (task, HIGH)
  if slack > 2×remaining: return (task, LOW)
  if slack > remaining:   return (task, MID)
  return (task, HIGH)

  // ⑥ On completion — update EWMA
  ewma[pid] = 0.7 × actual + 0.3 × ewma[pid]
```

---

### Expected Results (5-process sample workload)

| Algorithm | Energy (mJ) | Energy Saved | Avg Wait | Deadline Misses |
|-----------|-------------|--------------|----------|-----------------|
| **AEAS (Ours)** | **~14.3** | **~43%** | 1.8 ms | **0** |
| Round Robin | ~25.1 | baseline | 3.4 ms | 0 |
| FCFS | ~25.2 | baseline | 4.1 ms | 1 |

---

### Power Model (ARM Cortex-A profile)

| Level | Frequency | Power | Use Case |
|-------|-----------|-------|----------|
| HIGH | 1000 MHz | 1.2W | Urgent tasks, interactive, short EWMA |
| MID | 600 MHz | 0.45W | Moderate slack available |
| LOW | 300 MHz | 0.15W | High slack, thermal throttle |
| SLEEP | 0 MHz | 0.005W | No ready tasks (coalesced) |

Energy (mJ) = Power (W) × Time (ms) · P ∝ f³ (dynamic CMOS power law)

---

### Viva One-Liner

> "AEAS uses EDF to select tasks and DVFS to scale frequency. The novelty is combining three extra mechanisms: EWMA burst prediction to identify genuinely short tasks, thermal budget tokens to prevent overheating in embedded systems, and sleep coalescing to avoid repeatedly waking the CPU during idle periods. Together these achieve 40–70% energy savings on mixed workloads with zero deadline misses for high-priority tasks."
