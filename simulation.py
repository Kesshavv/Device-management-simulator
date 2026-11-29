"""Workload generator and simulation driver used by the CLI, benchmarks and graphs."""
import random
from device_manager import Device, DeviceManager


def make_devices(printer_mode="virtual", buffer_scale=1, spool_slots=6):
    printer = (Device("Printer", "virtual", buffer_size=4 * buffer_scale, spool_slots=spool_slots)
               if printer_mode == "virtual" else Device("Printer", "dedicated", buffer_size=4 * buffer_scale))
    return [printer,
            Device("Scanner", "dedicated", buffer_size=2 * buffer_scale),
            Device("Disk", "shared", capacity=3, buffer_size=6 * buffer_scale),
            Device("Network", "shared", capacity=2, buffer_size=4 * buffer_scale)]


def generate_workload(n=24, seed=42, last_arrival=20, devices=None):
    """Synthetic, reproducible workload: list of (arrival, pid, device, blocks, priority)."""
    rnd = random.Random(seed)
    devices = devices or ["Printer", "Scanner", "Disk", "Network"]
    weights = [0.35, 0.15, 0.30, 0.20][:len(devices)]
    jobs = []
    for i in range(n):
        jobs.append((rnd.randint(0, last_arrival), "P%02d" % (i + 1),
                     rnd.choices(devices, weights)[0], rnd.randint(2, 9), rnd.randint(1, 3)))
    jobs.sort(key=lambda j: (j[0], j[1]))
    return jobs


def simulate(workload, policy="FIFO", printer_mode="virtual", buffer_scale=1, spool_slots=6, record=True):
    mgr = DeviceManager(make_devices(printer_mode, buffer_scale, spool_slots), policy)
    timeline = []                       # per tick: {device: (queue_len, buffer_len, owners)}
    i = 0
    while i < len(workload) or not mgr.idle():
        while i < len(workload) and workload[i][0] <= mgr.time:
            _, pid, dev, blocks, pr = workload[i]
            mgr.request(pid, dev, blocks, pr)
            i += 1
        if record:
            timeline.append({d.name: (len(d.queue) + len(d.spool), len(d.buffer), len(d.owners))
                             for d in mgr.devices.values()})
        mgr.tick()
        if mgr.time > 5000:
            raise RuntimeError("simulation did not finish")
    return mgr, timeline
