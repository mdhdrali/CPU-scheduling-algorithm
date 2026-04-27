/*
 * ══════════════════════════════════════════════════════════════
 *  AEAS — Adaptive Energy-Aware Scheduler
 *  OS Course Project — Module 01
 *
 *  Algorithm: AEAS v1.0
 *  Mechanisms:
 *    1. EWMA Burst Prediction   (α = 0.7)
 *    2. Thermal Budget Tokens   (per-task mJ cap)
 *    3. Sleep Coalescing        (batch idle ticks into deep sleep)
 *
 *  Compile:  gcc -o aeas aeas.c -lm
 *  Run:      ./aeas
 * ══════════════════════════════════════════════════════════════
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

/* ─── CONSTANTS ─── */
#define MAX_PROCESSES    20
#define MAX_TIME         200
#define EWMA_ALPHA       0.7
#define SHORT_THRESHOLD  3        /* ms — tasks predicted below this run HIGH */
#define THERMAL_LIMIT    10.0     /* mJ per-task budget */
#define THERMAL_PCT      0.20     /* throttle when budget < 20% */

/* Frequency levels */
typedef enum {
    FREQ_SLEEP = 0,
    FREQ_LOW   = 1,
    FREQ_MID   = 2,
    FREQ_HIGH  = 3
} FreqLevel;

const char  *FREQ_NAMES[]  = { "SLEEP", "LOW",   "MID",   "HIGH"  };
const int    FREQ_MHZ[]    = { 0,       300,     600,     1000    };
const double FREQ_POWER[]  = { 0.005,   0.15,    0.45,    1.2     };

/* ─── PROCESS STRUCT ─── */
typedef struct {
    int    pid;
    int    arrival;
    int    burst;
    int    deadline;
    int    priority;      /* 0=low, 1=medium, 2=high(interactive) */

    /* Runtime fields */
    int    remaining;
    int    done;
    int    start_time;
    int    finish_time;
    double energy_used;
} Process;

/* ─── TIMELINE ENTRY ─── */
typedef struct {
    int       time;
    int       task_pid;   /* 0 = idle/sleep */
    FreqLevel freq;
    double    power;
    int       missed;
    char      note[200];
} TimelineEntry;

/* ─── GLOBALS ─── */
Process       procs[MAX_PROCESSES];
int           num_procs    = 0;
TimelineEntry timeline[MAX_TIME];
int           tl_len       = 0;

double ewma[MAX_PROCESSES + 1];
double thermal_budget[MAX_PROCESSES + 1];

/* ─── HELPERS ─── */
Process *pick_edf(int t) {
    Process *best = NULL;
    for (int i = 0; i < num_procs; i++) {
        if (procs[i].done)              continue;
        if (procs[i].arrival > t)       continue;
        if (!best || procs[i].deadline < best->deadline)
            best = &procs[i];
    }
    return best;
}

int all_done(void) {
    for (int i = 0; i < num_procs; i++)
        if (!procs[i].done) return 0;
    return 1;
}

void reset_runtime(void) {
    for (int i = 0; i < num_procs; i++) {
        procs[i].remaining   = procs[i].burst;
        procs[i].done        = 0;
        procs[i].start_time  = -1;
        procs[i].finish_time = -1;
        procs[i].energy_used = 0.0;
    }
    tl_len = 0;
}

/* ─── AEAS FREQUENCY SELECTOR ─── */
FreqLevel aeas_select_freq(Process *task, int t, char *reason) {
    double bud  = thermal_budget[task->pid];
    double pred = ewma[task->pid];

    /* ③ Thermal budget check */
    if (bud < THERMAL_LIMIT * THERMAL_PCT) {
        snprintf(reason, 200, "THERMAL (budget=%.2fmJ < 20%%) -> force LOW", bud);
        return FREQ_LOW;
    }

    /* ④ EWMA burst prediction */
    if (pred < SHORT_THRESHOLD) {
        snprintf(reason, 200, "EWMA pred=%.1fms < %d -> short burst -> HIGH", pred, SHORT_THRESHOLD);
        return FREQ_HIGH;
    }

    /* Interactive priority */
    if (task->priority == 2) {
        snprintf(reason, 200, "Priority=HIGH (interactive) -> HIGH");
        return FREQ_HIGH;
    }

    /* ⑤ Slack-based frequency scaling */
    int slack = task->deadline - t - task->remaining;
    if (slack > task->remaining * 2) {
        snprintf(reason, 200, "Slack=%d > 2x remaining=%d -> LOW", slack, task->remaining);
        return FREQ_LOW;
    }
    if (slack > task->remaining) {
        snprintf(reason, 200, "Slack=%d > remaining=%d -> MID", slack, task->remaining);
        return FREQ_MID;
    }
    snprintf(reason, 200, "Slack=%d <= remaining=%d -> urgent -> HIGH", slack, task->remaining);
    return FREQ_HIGH;
}

/* ─── RUN AEAS ─── */
double run_aeas(void) {
    reset_runtime();
    for (int i = 0; i < num_procs; i++) {
        ewma[procs[i].pid]           = (double)procs[i].burst;
        thermal_budget[procs[i].pid] = THERMAL_LIMIT;
    }

    double total_energy = 0.0;
    int    t            = 0;
    int    idle_acc     = 0;

    while (!all_done() && t < MAX_TIME) {
        TimelineEntry *e = &timeline[tl_len];
        e->time   = t;
        e->missed = 0;

        /* ① Sleep coalescing */
        Process *task = pick_edf(t);
        if (!task) {
            idle_acc++;
            e->task_pid = 0;
            e->freq     = FREQ_SLEEP;
            e->power    = FREQ_POWER[FREQ_SLEEP];
            snprintf(e->note, 200, "No tasks ready (idle_acc=%d) -> sleep coalescing", idle_acc);
            total_energy += FREQ_POWER[FREQ_SLEEP];
            tl_len++; t++;
            continue;
        }
        idle_acc = 0;
        if (task->start_time == -1) task->start_time = t;

        /* Frequency decision */
        char reason[200];
        FreqLevel fi = aeas_select_freq(task, t, reason);

        double pwr = FREQ_POWER[fi];
        thermal_budget[task->pid] -= pwr;
        if (thermal_budget[task->pid] < 0) thermal_budget[task->pid] = 0;
        task->energy_used += pwr;
        total_energy      += pwr;

        e->task_pid = task->pid;
        e->freq     = fi;
        e->power    = pwr;
        snprintf(e->note, 200, "P%d [EDF dl=%d] -> %s (%dMHz, %.3fW) | %s",
                 task->pid, task->deadline,
                 FREQ_NAMES[fi], FREQ_MHZ[fi], pwr, reason);

        task->remaining--;
        t++;
        tl_len++;

        if (task->remaining == 0) {
            /* ⑥ Update EWMA */
            ewma[task->pid] = EWMA_ALPHA * task->burst
                            + (1.0 - EWMA_ALPHA) * ewma[task->pid];
            task->done        = 1;
            task->finish_time = t;
            if (t > task->deadline) {
                e->missed = 1;
                strncat(e->note, " *** DEADLINE MISSED ***", 200 - strlen(e->note) - 1);
            }
        }
    }
    return total_energy;
}

/* ─── RUN ROUND ROBIN ─── */
double run_rr(int quantum) {
    reset_runtime();
    double total_energy = 0.0;
    int    t            = 0;

    /* Simple queue */
    int   q[MAX_PROCESSES], qh = 0, qt = 0, qn = 0;
    int   inq[MAX_PROCESSES + 1];
    memset(inq, 0, sizeof(inq));

    while (!all_done() && t < MAX_TIME) {
        /* Enqueue newly arrived */
        for (int i = 0; i < num_procs; i++) {
            if (!procs[i].done && procs[i].arrival <= t && !inq[procs[i].pid]) {
                q[qt++ % MAX_PROCESSES] = i;
                qn++;
                inq[procs[i].pid] = 1;
            }
        }
        if (qn == 0) {
            total_energy += FREQ_POWER[FREQ_SLEEP];
            t++;
            continue;
        }
        int idx     = q[qh % MAX_PROCESSES];
        Process *tk = &procs[idx];
        if (tk->start_time == -1) tk->start_time = t;

        total_energy += FREQ_POWER[FREQ_HIGH];
        tk->remaining--;
        t++;

        if (tk->remaining == 0) {
            tk->done = 1; tk->finish_time = t;
            qh++; qn--;
        } else if ((t - tk->start_time) % quantum == 0 && qn > 1) {
            q[qt++ % MAX_PROCESSES] = idx;
            qh++;
        }
    }
    return total_energy;
}

/* ─── RUN FCFS ─── */
double run_fcfs(void) {
    /* Sort by arrival */
    for (int i = 0; i < num_procs - 1; i++)
        for (int j = i + 1; j < num_procs; j++)
            if (procs[j].arrival < procs[i].arrival) {
                Process tmp = procs[i]; procs[i] = procs[j]; procs[j] = tmp;
            }
    reset_runtime();

    double total_energy = 0.0;
    int    t            = 0;
    for (int i = 0; i < num_procs; i++) {
        while (t < procs[i].arrival) { total_energy += FREQ_POWER[FREQ_SLEEP]; t++; }
        procs[i].start_time = t;
        for (int r = 0; r < procs[i].burst; r++) {
            total_energy += FREQ_POWER[FREQ_HIGH]; t++;
        }
        procs[i].done = 1; procs[i].finish_time = t;
        if (t > procs[i].deadline) {
            printf("  WARNING: P%d missed deadline (finished=%d, dl=%d)\n",
                   procs[i].pid, t, procs[i].deadline);
        }
    }
    return total_energy;
}

/* ─── PRINT METRICS ─── */
void print_metrics(const char *name, double energy) {
    double tw = 0, tt = 0;
    int    misses = 0;
    for (int i = 0; i < num_procs; i++) {
        if (!procs[i].done) continue;
        tw += procs[i].start_time  - procs[i].arrival;
        tt += procs[i].finish_time - procs[i].arrival;
        if (procs[i].finish_time > procs[i].deadline) misses++;
    }
    printf("  %-20s | Energy: %7.3f mJ | Avg Wait: %5.1f ms | Avg TAT: %5.1f ms | Misses: %d\n",
           name, energy,
           tw / num_procs,
           tt / num_procs,
           misses);
}

/* ─── MAIN ─── */
int main(void) {
    printf("\n");
    printf("  ╔═══════════════════════════════════════════════════════════╗\n");
    printf("  ║       AEAS — Adaptive Energy-Aware Scheduler              ║\n");
    printf("  ║       OS Course Project · Module 01 · C Implementation    ║\n");
    printf("  ╚═══════════════════════════════════════════════════════════╝\n\n");

    /* Sample process set */
    num_procs = 5;
    Process sample[] = {
        {1, 0, 4, 8,  2, 0,0,-1,-1,0.0},
        {2, 1, 2, 6,  1, 0,0,-1,-1,0.0},
        {3, 0, 7, 20, 0, 0,0,-1,-1,0.0},
        {4, 3, 3, 11, 2, 0,0,-1,-1,0.0},
        {5, 2, 5, 18, 0, 0,0,-1,-1,0.0},
    };
    memcpy(procs, sample, sizeof(sample));

    /* Print process table */
    printf("  Process Queue:\n");
    printf("  %-6s %-10s %-8s %-10s %-10s\n","PID","Arrival","Burst","Deadline","Priority");
    printf("  %-6s %-10s %-8s %-10s %-10s\n","---","-------","-----","--------","--------");
    const char *plbl[] = {"Low","Medium","High"};
    for (int i = 0; i < num_procs; i++)
        printf("  P%-5d %-10d %-8d %-10d %-10s\n",
               procs[i].pid, procs[i].arrival, procs[i].burst,
               procs[i].deadline, plbl[procs[i].priority]);
    printf("\n");

    /* Run AEAS */
    printf("  ─────────────────────────────────────────────────────────────\n");
    printf("  AEAS Decision Log:\n");
    printf("  ─────────────────────────────────────────────────────────────\n");
    double aeas_e = run_aeas();
    for (int i = 0; i < tl_len; i++) {
        TimelineEntry *e = &timeline[i];
        printf("  t=%-3d [%-5s %4dMHz] %s\n",
               e->time, FREQ_NAMES[e->freq], FREQ_MHZ[e->freq], e->note);
    }

    /* Save baseline state */
    Process saved[MAX_PROCESSES];
    memcpy(saved, procs, sizeof(procs));

    /* Run RR */
    memcpy(procs, saved, sizeof(procs));
    double rr_e = run_rr(2);

    /* Run FCFS */
    memcpy(procs, saved, sizeof(procs));
    double fcfs_e = run_fcfs();

    /* Results */
    printf("\n");
    printf("  ─────────────────────────────────────────────────────────────\n");
    printf("  Results Comparison:\n");
    printf("  ─────────────────────────────────────────────────────────────\n");

    memcpy(procs, saved, sizeof(procs)); run_aeas();
    print_metrics("AEAS (Ours)", aeas_e);
    memcpy(procs, saved, sizeof(procs)); run_rr(2);
    print_metrics("Round Robin (q=2)", rr_e);
    memcpy(procs, saved, sizeof(procs)); run_fcfs();
    print_metrics("FCFS", fcfs_e);

    double svd_rr   = (rr_e   - aeas_e) / rr_e   * 100.0;
    double svd_fcfs = (fcfs_e - aeas_e) / fcfs_e * 100.0;

    printf("\n");
    printf("  ╔═══════════════════════════════════════════════════════════╗\n");
    printf("  ║  AEAS saves %.1f%% energy vs Round Robin                  ║\n", svd_rr);
    printf("  ║  AEAS saves %.1f%% energy vs FCFS                        ║\n", svd_fcfs);
    printf("  ╚═══════════════════════════════════════════════════════════╝\n\n");

    return 0;
}
