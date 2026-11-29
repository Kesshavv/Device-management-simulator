"""Device Management Simulator - command line interface.

Usage:
    python main.py            interactive shell
    python main.py --demo     run the built-in demonstration and print metrics
"""
import sys
from device_manager import DeviceError
from simulation import make_devices, generate_workload, simulate
from device_manager import DeviceManager

HELP = """Commands
  devices                              show the device table
  request <pid> <device> <blocks> [priority 1-5]
  release <pid> <device>               release / withdraw a request
  tick [n]                             advance simulated time (default 1)
  run                                  advance until every device is idle
  policy <FIFO|SJF|PRIORITY>           queue selection policy
  stats                                performance metrics
  demo                                 load the demo scenario
  help | quit"""


def print_metrics(m):
    print("Jobs completed        : %d (aborted %d)" % (m["jobs_done"], m["jobs_aborted"]))
    print("Simulated time        : %d ticks" % m["sim_time"])
    print("Avg wait for device   : %.2f ticks" % m["avg_device_wait"])
    print("Avg process blocked   : %.2f ticks" % m["avg_process_block"])
    print("Avg turnaround        : %.2f ticks (max %d)" % (m["avg_turnaround"], m["max_turnaround"]))
    print("Throughput            : %.3f jobs/tick" % m["throughput"])
    print("%-8s %-12s %-10s %-11s %s" % ("Device", "Utilization", "PeakQueue", "PeakBuffer", "Throttled"))
    for name, d in m["devices"].items():
        print("%-8s %-12s %-10d %-11d %d" % (name, "%.1f%%" % (100 * d["utilization"]), d["peak_queue"],
                                            d["peak_buffer"], d["producer_throttled_ticks"]))


def demo():
    mgr = DeviceManager(make_devices("virtual"), "FIFO")
    script = [("A1", "Scanner", 4, 2), ("A2", "Scanner", 3, 1), ("A3", "Scanner", 2, 3),
              ("B1", "Printer", 5, 2), ("B2", "Printer", 3, 2),
              ("D1", "Disk", 6, 2), ("D2", "Disk", 4, 2), ("D3", "Disk", 5, 2), ("D4", "Disk", 3, 1)]
    for pid, dev, blocks, pr in script:
        mgr.request(pid, dev, blocks, pr)
    print(mgr.status_table())
    mgr.tick(3)
    print("\nafter 3 ticks\n" + mgr.status_table())
    mgr.tick(3)
    print("\nafter 6 ticks\n" + mgr.status_table())
    while not mgr.idle():
        mgr.tick()
    print("\nall jobs finished at tick %d\n" % mgr.time)
    print_metrics(mgr.metrics())


def shell():
    mgr = DeviceManager(make_devices("virtual"))
    print("Device Management Simulator  -  type 'help' for commands")
    print(mgr.status_table())
    while True:
        try:
            line = input("DMS> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        cmd, *a = line.split()
        cmd = cmd.lower()
        try:
            if cmd in ("quit", "exit"):
                break
            elif cmd == "help":
                print(HELP)
            elif cmd == "devices":
                print(mgr.status_table())
            elif cmd == "request":
                if len(a) not in (3, 4):
                    raise DeviceError("usage: request <pid> <device> <blocks> [priority]")
                r = mgr.request(a[0], a[1], int(a[2]), int(a[3]) if len(a) == 4 else 2)
                print("%s -> %s : %s" % (r.pid, r.device, r.state))
            elif cmd == "release":
                if len(a) != 2:
                    raise DeviceError("usage: release <pid> <device>")
                print(mgr.release(a[0], a[1]))
            elif cmd == "tick":
                mgr.tick(int(a[0]) if a else 1)
                print(mgr.status_table())
            elif cmd == "run":
                n = 0
                while not mgr.idle() and n < 10000:
                    mgr.tick(); n += 1
                print(mgr.status_table())
            elif cmd == "policy":
                mgr.set_policy(a[0] if a else "")
                print("policy = " + mgr.policy)
            elif cmd == "stats":
                print_metrics(mgr.metrics())
            elif cmd == "demo":
                mgr, _ = simulate(generate_workload(), mgr.policy)
                print_metrics(mgr.metrics())
            else:
                print("unknown command - type 'help'")
        except ValueError:
            print("error: numbers expected for blocks / priority / tick count")
        except DeviceError as e:
            print("error: %s" % e)


if __name__ == "__main__":
    demo() if "--demo" in sys.argv else shell()
