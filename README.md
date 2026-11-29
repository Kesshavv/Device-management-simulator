# Device Management Simulator (Operating Systems Capstone, Project 17)

A Python simulation of how an operating system manages I/O devices:
device allocation and release, request queues, buffering, spooling, and
dedicated / shared / virtual devices.

**Team**
| Name | Roll No. | Role |
|---|---|---|
| Keshav Kumar(Leader) | 2401010185 | OS / Core Implementation |
| Anubhav Rodhiya | 2401010164 | Interface & Visualization |
| Vishal Takkar | 2401010200 | Testing & Performance |

## Devices simulated
| Device | Kind | Behaviour |
|---|---|---|
| Printer | virtual (spooled) | jobs are saved in a spool (6 slots); the process continues, a "daemon" prints them one by one |
| Scanner | dedicated | one owner at a time, others wait in the request queue |
| Disk | shared | up to 3 processes at once, others queue |
| Network | shared | up to 2 processes at once, others queue |

Each device keeps: **Device, Status, Owner(s), Queue, Buffer**.

## Files
| File | Purpose |
|---|---|
| `device_manager.py` | core: Device, Request, DeviceManager (allocation, release, queues, buffer, spool, metrics, errors) |
| `simulation.py` | workload generator and simulation driver |
| `main.py` | interactive shell and `--demo` |
| `benchmark.py` | experiments + graphs (saved in `graphs/`) |
| `tests/test_device_manager.py` | 40 tests: normal, boundary, invalid input |
| `evidence/` | captured outputs of the demo, tests, benchmark and a CLI session |

## How to run
```
pip install -r requirements.txt     # only needed for benchmark.py graphs
python main.py                      # interactive shell, type "help"
python main.py --demo               # built-in demo with metrics
python benchmark.py                 # experiments and graphs
python -m unittest discover -s tests -v
```

## Shell commands
```
devices | request <pid> <device> <blocks> [priority 1-5] | release <pid> <device>
tick [n] | run | policy <FIFO|SJF|PRIORITY> | stats | demo | help | quit
```

## Model (how time works)
* One tick = one unit of device time. A request has `blocks` of data.
* A process writes up to 2 blocks per tick into the device's bounded buffer;
  the device consumes 1 block per tick (shared devices: one per user slot).
* If the buffer is full the process is throttled (counted in the metrics).
* When a device is released the queue policy chooses the next request:
  FIFO (arrival), SJF (fewest blocks), PRIORITY (1 = highest).

## Limitations
See the project report: simulated time only, no real hardware, no interrupts or DMA,
PRIORITY has no aging (low priority can starve), synthetic workload.
