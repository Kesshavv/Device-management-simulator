"""
Device Management Simulator - core module (OS concepts: device allocation,
request queues, buffering, spooling, dedicated / shared / virtual devices).

Time is simulated in discrete ticks. One tick = one unit of device time.
"""
from collections import deque
from dataclasses import dataclass

MAX_BLOCKS = 100          # largest request accepted (data blocks)
MAX_PID_LEN = 20
POLICIES = ("FIFO", "SJF", "PRIORITY")
KINDS = ("dedicated", "shared", "virtual")


class DeviceError(Exception):
    """Base class for every error raised by the simulator."""


class UnknownDeviceError(DeviceError):
    pass


class InvalidRequestError(DeviceError):
    pass


class DuplicateRequestError(DeviceError):
    pass


class NotOwnerError(DeviceError):
    pass


@dataclass
class Request:
    pid: str
    device: str
    blocks: int
    priority: int = 2           # 1 = highest, 5 = lowest
    arrival: int = 0
    seq: int = 0                # tie-breaker, keeps FIFO order stable
    accepted: int = None        # tick the process stopped waiting (allocated / spooled)
    start: int = None           # tick the physical device started the job
    finish: int = None
    written: int = 0            # blocks the process has pushed into the buffer
    consumed: int = 0           # blocks the device has processed
    state: str = "NEW"          # QUEUED, BLOCKED, SPOOLED, ACTIVE, DONE, ABORTED


class Device:
    def __init__(self, name, kind, capacity=1, buffer_size=4, write_rate=2, spool_slots=0):
        if kind not in KINDS:
            raise InvalidRequestError("kind must be one of %s" % (KINDS,))
        if kind == "shared" and capacity < 2:
            raise InvalidRequestError("a shared device needs capacity >= 2")
        if kind != "shared":
            capacity = 1
        if buffer_size < 1 or write_rate < 1:
            raise InvalidRequestError("buffer_size and write_rate must be >= 1")
        if kind == "virtual" and spool_slots < 1:
            raise InvalidRequestError("a virtual device needs spool_slots >= 1")
        self.name, self.kind, self.capacity = name, kind, capacity
        self.buffer_size, self.write_rate, self.spool_slots = buffer_size, write_rate, spool_slots
        self.owners = []          # requests currently using the physical device
        self.queue = []           # waiting requests (process is blocked)
        self.spool = []           # virtual only: jobs saved on disk, waiting to print
        self.buffer = deque()     # one entry (pid) per data block waiting for the device
        # statistics
        self.util_accum = 0.0
        self.ticks = 0
        self.throttled = 0
        self.peak_buffer = 0
        self.peak_queue = 0

    # ---------- helpers ----------
    @staticmethod
    def _pick(items, policy):
        if policy == "FIFO":
            key = lambda r: (r.arrival, r.seq)
        elif policy == "SJF":
            key = lambda r: (r.blocks, r.seq)
        else:
            key = lambda r: (r.priority, r.seq)
        return min(items, key=key)

    def holds(self, pid):
        return any(r.pid == pid for r in self.owners + self.queue + self.spool)

    def status(self):
        if self.kind == "virtual":
            if len(self.spool) >= self.spool_slots:
                return "SPOOL-FULL"
            return "PRINTING" if self.owners else ("SPOOLING" if self.spool else "IDLE")
        if not self.owners:
            return "IDLE"
        if self.kind == "dedicated":
            return "BUSY"
        return "FULL" if len(self.owners) >= self.capacity else "IN-USE"

    # ---------- allocation ----------
    def admit(self, req, now, policy):
        if self.kind == "virtual":
            if len(self.spool) < self.spool_slots:
                req.accepted, req.state = now, "SPOOLED"
                self.spool.append(req)
            else:
                req.state = "BLOCKED"
                self.queue.append(req)
        elif len(self.owners) < self.capacity and not self.queue:
            req.accepted = req.start = now
            req.state = "ACTIVE"
            self.owners.append(req)
        else:
            req.state = "QUEUED"
            self.queue.append(req)
        self.dispatch(now, policy)
        self.peak_queue = max(self.peak_queue, len(self.queue))

    def dispatch(self, now, policy):
        """Hand free capacity to the best waiting request."""
        if self.kind == "virtual":
            while self.queue and len(self.spool) < self.spool_slots:   # unblock processes
                r = self._pick(self.queue, policy)
                self.queue.remove(r)
                r.accepted, r.state = now, "SPOOLED"
                self.spool.append(r)
            if not self.owners and self.spool:                         # printer is free
                r = self._pick(self.spool, policy)
                self.spool.remove(r)
                r.start, r.state = now, "ACTIVE"
                self.owners.append(r)
            while self.queue and len(self.spool) < self.spool_slots:
                r = self._pick(self.queue, policy)
                self.queue.remove(r)
                r.accepted, r.state = now, "SPOOLED"
                self.spool.append(r)
        else:
            while self.queue and len(self.owners) < self.capacity:
                r = self._pick(self.queue, policy)
                self.queue.remove(r)
                r.accepted = r.start = now
                r.state = "ACTIVE"
                self.owners.append(r)

    # ---------- one tick of device time ----------
    def step(self, now, policy, finished):
        # 1. producers (processes) write blocks into the bounded buffer
        for r in self.owners:
            want = min(self.write_rate, r.blocks - r.written)
            room = self.buffer_size - len(self.buffer)
            put = max(0, min(want, room))
            for _ in range(put):
                self.buffer.append(r.pid)
                r.written += 1
            if put < want:
                self.throttled += 1
        self.peak_buffer = max(self.peak_buffer, len(self.buffer))
        # 2. the device consumes up to `capacity` blocks
        self.ticks += 1
        self.util_accum += len(self.owners) / self.capacity
        for _ in range(self.capacity):
            if not self.buffer:
                break
            pid = self.buffer.popleft()
            for r in self.owners:
                if r.pid == pid:
                    r.consumed += 1
                    break
        # 3. completed jobs release the device
        for r in list(self.owners):
            if r.consumed >= r.blocks:
                r.finish, r.state = now + 1, "DONE"
                self.owners.remove(r)
                finished.append(r)
        self.dispatch(now + 1, policy)
        self.peak_queue = max(self.peak_queue, len(self.queue))


class DeviceManager:
    def __init__(self, devices, policy="FIFO"):
        self.devices = {d.name.lower(): d for d in devices}
        self.time = 0
        self.finished = []
        self.aborted = []
        self._seq = 0
        self.policy = "FIFO"
        self.set_policy(policy)

    # ---------- validation ----------
    def _device(self, name):
        if not isinstance(name, str) or name.strip().lower() not in self.devices:
            raise UnknownDeviceError("unknown device: %r (available: %s)" %
                                     (name, ", ".join(d.name for d in self.devices.values())))
        return self.devices[name.strip().lower()]

    def set_policy(self, policy):
        p = str(policy).strip().upper()
        if p not in POLICIES:
            raise InvalidRequestError("policy must be one of %s" % (POLICIES,))
        self.policy = p

    # ---------- public operations ----------
    def request(self, pid, device, blocks, priority=2):
        dev = self._device(device)
        if not isinstance(pid, str) or not pid or len(pid) > MAX_PID_LEN or " " in pid:
            raise InvalidRequestError("pid must be a non-empty word of at most %d characters" % MAX_PID_LEN)
        if isinstance(blocks, bool) or not isinstance(blocks, int) or not 1 <= blocks <= MAX_BLOCKS:
            raise InvalidRequestError("blocks must be an integer from 1 to %d" % MAX_BLOCKS)
        if isinstance(priority, bool) or not isinstance(priority, int) or not 1 <= priority <= 5:
            raise InvalidRequestError("priority must be an integer from 1 (highest) to 5")
        if dev.holds(pid):
            raise DuplicateRequestError("%s already has a request on %s" % (pid, dev.name))
        self._seq += 1
        req = Request(pid, dev.name, blocks, priority, self.time, self._seq)
        dev.admit(req, self.time, self.policy)
        return req

    def release(self, pid, device):
        """Release a device early (job aborted) or withdraw a waiting request."""
        dev = self._device(device)
        for r in dev.owners:
            if r.pid == pid:
                dev.owners.remove(r)
                dev.buffer = deque(p for p in dev.buffer if p != pid)
                r.state, r.finish = "ABORTED", self.time
                self.aborted.append(r)
                dev.dispatch(self.time, self.policy)
                return "%s released %s" % (pid, dev.name)
        for lst in (dev.queue, dev.spool):
            for r in lst:
                if r.pid == pid:
                    lst.remove(r)
                    r.state, r.finish = "ABORTED", self.time
                    self.aborted.append(r)
                    dev.dispatch(self.time, self.policy)
                    return "%s withdrawn from %s" % (pid, dev.name)
        raise NotOwnerError("%s has no request on %s" % (pid, dev.name))

    def tick(self, n=1):
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 10000:
            raise InvalidRequestError("tick count must be an integer from 1 to 10000")
        for _ in range(n):
            for dev in self.devices.values():
                dev.step(self.time, self.policy, self.finished)
            self.time += 1

    def idle(self):
        return all(not d.owners and not d.queue and not d.spool for d in self.devices.values())

    # ---------- reporting ----------
    def status_table(self):
        head = "%-8s %-9s %-10s %-10s %-26s %s" % ("Device", "Kind", "Status", "Owner(s)", "Queue", "Buffer")
        lines = ["Time = %d   Policy = %s" % (self.time, self.policy), head, "-" * len(head)]
        for d in self.devices.values():
            owners = ",".join(r.pid for r in d.owners) or "-"
            waiting = ",".join(r.pid for r in d.queue) or "-"
            if d.kind == "virtual":
                queue = "spool[%s] wait[%s]" % (",".join(r.pid for r in d.spool) or "-", waiting)
            else:
                queue = waiting
            fill = "#" * len(d.buffer) + "." * (d.buffer_size - len(d.buffer))
            lines.append("%-8s %-9s %-10s %-10s %-26s [%s] %d/%d" %
                         (d.name, d.kind, d.status(), owners, queue, fill, len(d.buffer), d.buffer_size))
        return "\n".join(lines)

    def metrics(self):
        done = self.finished
        n = len(done)
        avg = lambda xs: (sum(xs) / len(xs)) if xs else 0.0
        out = {
            "jobs_done": n,
            "jobs_aborted": len(self.aborted),
            "sim_time": self.time,
            "avg_device_wait": avg([r.start - r.arrival for r in done]),
            "avg_process_block": avg([r.accepted - r.arrival for r in done]),
            "avg_turnaround": avg([r.finish - r.arrival for r in done]),
            "max_turnaround": max([r.finish - r.arrival for r in done], default=0),
            "throughput": (n / self.time) if self.time else 0.0,
            "devices": {},
        }
        for d in self.devices.values():
            out["devices"][d.name] = {
                "utilization": (d.util_accum / d.ticks) if d.ticks else 0.0,
                "peak_queue": d.peak_queue,
                "peak_buffer": d.peak_buffer,
                "producer_throttled_ticks": d.throttled,
            }
        return out
