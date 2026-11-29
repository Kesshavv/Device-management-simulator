"""Performance experiments. Prints tables and saves graphs to ./graphs and CSV to ./evidence."""
import csv, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from simulation import generate_workload, simulate

HERE = os.path.dirname(os.path.abspath(__file__))
G = os.path.join(HERE, "graphs")
os.makedirs(G, exist_ok=True)
WL = generate_workload()                       # 24 jobs, seed 42


def exp_policies():
    rows = []
    for p in ("FIFO", "SJF", "PRIORITY"):
        m, _ = simulate(WL, p); x = m.metrics()
        rows.append((p, x["avg_device_wait"], x["avg_turnaround"], x["max_turnaround"], x["throughput"], x["sim_time"]))
    return rows


def printer_workload(n=12, seed=7):
    import random
    r = random.Random(seed)
    return sorted([(r.randint(0, 6), "J%02d" % i, "Printer", r.randint(4, 8), 2) for i in range(n)])


def exp_spool():
    wl = printer_workload(); out = []
    for mode in ("dedicated", "virtual"):
        m, _ = simulate(wl, "FIFO", printer_mode=mode); x = m.metrics()
        out.append((mode, x["avg_process_block"], x["avg_device_wait"], x["avg_turnaround"], x["sim_time"]))
    return out


def exp_buffer():
    out = []
    for scale in (1, 2, 4):
        m, _ = simulate(WL, "FIFO", buffer_scale=scale); x = m.metrics()
        th = sum(d["producer_throttled_ticks"] for d in x["devices"].values())
        out.append((scale, th, x["avg_turnaround"], x["sim_time"]))
    return out


def bar(ax, labels, vals, title, ylabel, color):
    b = ax.bar(labels, vals, color=color)
    ax.set_title(title); ax.set_ylabel(ylabel)
    for r, v in zip(b, vals):
        ax.text(r.get_x() + r.get_width() / 2, v, "%.2f" % v, ha="center", va="bottom", fontsize=9)


def graphs():
    pol, spool, buf = exp_policies(), exp_spool(), exp_buffer()
    # 1 policy comparison
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
    bar(ax[0], [r[0] for r in pol], [r[1] for r in pol], "Average wait for device", "ticks", "#4472c4")
    bar(ax[1], [r[0] for r in pol], [r[2] for r in pol], "Average turnaround", "ticks", "#ed7d31")
    fig.tight_layout(); fig.savefig(os.path.join(G, "policy_comparison.png"), dpi=150); plt.close(fig)
    # 2 spooling
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
    bar(ax[0], ["Dedicated\nprinter", "Spooled\n(virtual) printer"], [spool[0][1], spool[1][1]],
        "Average time a process is blocked", "ticks", ["#c0504d", "#70ad47"])
    bar(ax[1], ["Dedicated\nprinter", "Spooled\n(virtual) printer"], [spool[0][3], spool[1][3]],
        "Average turnaround", "ticks", ["#c0504d", "#70ad47"])
    fig.tight_layout(); fig.savefig(os.path.join(G, "spooling_effect.png"), dpi=150); plt.close(fig)
    # 3 buffer size
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    bar(ax, ["x%d" % r[0] for r in buf], [r[1] for r in buf], "Producer throttled ticks vs buffer size", "throttled ticks", "#7f6084")
    ax.set_xlabel("buffer size multiplier"); fig.tight_layout(); fig.savefig(os.path.join(G, "buffer_size.png"), dpi=150); plt.close(fig)
    # 4 utilization + queue length + timeline (default run)
    m, tl = simulate(WL, "FIFO"); x = m.metrics()
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    names = list(x["devices"])
    bar(ax, names, [100 * x["devices"][n]["utilization"] for n in names], "Device utilization", "percent", "#4bacc6")
    fig.tight_layout(); fig.savefig(os.path.join(G, "utilization.png"), dpi=150); plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 3.6))
    for n in names:
        ax.plot([t[n][0] for t in tl], label=n)
    ax.set_title("Waiting requests per device over time (FIFO)"); ax.set_xlabel("tick"); ax.set_ylabel("requests waiting")
    ax.legend(); fig.tight_layout(); fig.savefig(os.path.join(G, "queue_length.png"), dpi=150); plt.close(fig)
    # 5 allocation timeline (Gantt style)
    fig, ax = plt.subplots(figsize=(9, 3.8))
    ypos = {n: i for i, n in enumerate(names)}
    cols = plt.cm.tab20.colors
    lane = {}
    for r in sorted(m.finished, key=lambda r: r.start):
        k = r.device; lane.setdefault(k, [])
        row = 0
        while any(not (r.start >= e or r.finish <= s) for s, e, rw in lane[k] if rw == row):
            row += 1
        lane[k].append((r.start, r.finish, row))
        ax.barh(ypos[k] + row * 0.22 - 0.2, r.finish - r.start, left=r.start, height=0.2,
                color=cols[int(r.pid[1:]) % 20], edgecolor="black", linewidth=0.4)
        ax.text(r.start + 0.1, ypos[k] + row * 0.22 - 0.2, r.pid, fontsize=6, va="center")
    ax.set_yticks(list(ypos.values())); ax.set_yticklabels(names); ax.set_xlabel("tick")
    ax.set_title("Device allocation timeline (shared devices show overlapping jobs)")
    fig.tight_layout(); fig.savefig(os.path.join(G, "allocation_timeline.png"), dpi=150); plt.close(fig)
    return pol, spool, buf, x


def main():
    pol, spool, buf, x = graphs()
    print("EXPERIMENT 1 - queue policy (24 jobs, seed 42)")
    print("%-9s %-10s %-12s %-9s %-11s %s" % ("Policy", "AvgWait", "AvgTurnarnd", "MaxTurn", "Throughput", "SimTime"))
    for r in pol:
        print("%-9s %-10.2f %-12.2f %-9d %-11.3f %d" % r)
    print("\nEXPERIMENT 2 - printer as dedicated vs virtual/spooled (12 print jobs, seed 7)")
    print("%-10s %-14s %-12s %-12s %s" % ("Printer", "AvgProcBlock", "AvgDevWait", "AvgTurnarnd", "SimTime"))
    for r in spool:
        print("%-10s %-14.2f %-12.2f %-12.2f %d" % r)
    print("\nEXPERIMENT 3 - buffer size (24 jobs, FIFO)")
    print("%-12s %-18s %-12s %s" % ("BufferScale", "ThrottledTicks", "AvgTurnarnd", "SimTime"))
    for r in buf:
        print("x%-11d %-18d %-12.2f %d" % r)
    print("\nDEVICE UTILIZATION (24 jobs, FIFO)")
    for n, d in x["devices"].items():
        print("%-8s util %.1f%%  peak queue %d  peak buffer %d  throttled %d" %
              (n, 100 * d["utilization"], d["peak_queue"], d["peak_buffer"], d["producer_throttled_ticks"]))
    with open(os.path.join(HERE, "evidence", "results.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["policy", "avg_wait", "avg_turnaround", "max_turnaround", "throughput", "sim_time"])
        w.writerows(pol)


if __name__ == "__main__":
    main()
