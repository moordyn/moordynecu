"""GF01 transport lifecycle model. Offline only; no device IO."""
from dataclasses import dataclass
from enum import Enum, auto

class State(Enum):
    PASSIVE = auto()
    READY = auto()
    PENDING = auto()
    FAULT = auto()

@dataclass
class Counters:
    accepted: int = 0
    starts: int = 0
    completions: int = 0
    arbitration_lost: int = 0
    rejected: int = 0
    rx_reads: int = 0
    rx_enqueued: int = 0
    overflow: int = 0
    faults: int = 0

class Model:
    """A contract to test, not a hardware driver or proof of bus delivery."""
    def __init__(self, capacity=8):
        if capacity < 1:
            raise ValueError("capacity")
        self.capacity = capacity
        self.c = Counters()
        self.epoch = 0
        self.reset()

    def reset(self):
        self.epoch += 1
        self.state = State.PASSIVE
        self.pending = None
        self.expected = 0
        self.rx = []

    def arm_simulation(self):
        if self.state is not State.PASSIVE:
            raise RuntimeError("not passive")
        self.state = State.READY

    def submit(self, epoch, seq):
        if (self.state is not State.READY or epoch != self.epoch
                or seq != self.expected):
            self.c.rejected += 1
            return False
        self.pending = (epoch, seq)
        self.expected = (seq + 1) & 0xffffffff
        self.c.accepted += 1
        self.c.starts += 1
        self.state = State.PENDING
        return True

    def fail(self):
        self.c.faults += 1
        self.pending = None
        self.state = State.FAULT

    def arbitration_event(self):
        if self.state is State.PENDING:
            self.c.arbitration_lost += 1
        else:
            self.fail()

    def complete(self, token, *, definite):
        if (self.state is not State.PENDING or token != self.pending
                or not definite):
            self.fail()
            return False
        self.c.completions += 1
        self.pending = None
        self.state = State.READY
        return True

    def receive(self, frame):
        self.c.rx_reads += 1
        if len(self.rx) >= self.capacity:
            self.c.overflow += 1
            self.fail()
            return False
        self.rx.append(bytes(frame))
        self.c.rx_enqueued += 1
        return True

def selftest():
    m = Model()
    assert not m.submit(m.epoch, 0)
    m.arm_simulation()
    for seq in range(100_000):
        token = (m.epoch, seq)
        assert m.submit(*token)
        assert not m.submit(*token)
        if seq % 7 == 0:
            m.arbitration_event()
        assert m.complete(token, definite=True)
        assert not m.submit(*token)
    assert m.c.starts == m.c.accepted == m.c.completions == 100_000
    assert m.c.arbitration_lost == 14286
    print("PASS: 100000 synthetic transactions; no extra logical starts")
    m.expected = 0xffffffff
    for seq in (0xffffffff, 0):
        token = (m.epoch, seq)
        assert m.submit(*token)
        assert m.complete(token, definite=True)
    assert m.expected == 1
    print("PASS: 32-bit sequence rollover")
    old = m.epoch
    assert m.submit(old, 1)
    assert not m.complete((old, 1), definite=False)
    assert not m.submit(old, 2)
    m.reset()
    assert m.state is State.PASSIVE
    m.arm_simulation()
    assert not m.submit(old, 0)
    assert m.submit(m.epoch, 0)
    assert not m.complete((old, 1), definite=True)
    assert m.state is State.FAULT
    print("PASS: uncertain completion and stale-session rejection")
    m.reset()
    for i in range(m.capacity):
        assert m.receive(bytes([i]))
    assert not m.receive(b"overflow")
    assert m.c.rx_reads == m.capacity + 1
    assert m.c.rx_enqueued == m.capacity
    assert m.c.overflow == 1 and m.state is State.FAULT
    assert not m.submit(m.epoch, 0)
    print("PASS: bounded receive queue and overflow fault")
    print("MODEL ONLY: hardware, packet parser and physical bus untested")

if __name__ == "__main__":
    selftest()
