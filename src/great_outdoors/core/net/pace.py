import math
import random
import threading
import time


class Pacer:
    def __init__(
        self,
        spread=0.35,
        read_chance=1 / 12,
        read=(2.0, 5.0),
        break_every=(25, 60),
        break_seconds=(60, 240),
        rng=None,
        sleep=time.sleep,
    ):
        self.spread, self.read_chance, self.read = spread, read_chance, read
        self.break_every, self.break_seconds = break_every, break_seconds
        self.rng, self.sleep = rng or random.Random(), sleep
        self.until_break = self.rng.randint(*break_every)

    def gap(self, delay):
        lo, hi = delay
        if hi <= 0:
            return 0.0
        self.until_break -= 1
        if self.until_break <= 0:
            self.until_break = self.rng.randint(*self.break_every)
            return self.rng.uniform(*self.break_seconds)
        median = (lo + hi) / 2
        seconds = max(median * math.exp(self.rng.gauss(0, self.spread)), lo * 0.6)
        if self.rng.random() < self.read_chance:
            seconds *= self.rng.uniform(*self.read)
        return seconds

    def wait(self, delay):
        seconds = self.gap(delay)
        left = time_left()
        if left is not None and seconds >= left:
            return None
        if seconds:
            self.sleep(seconds)
        return seconds


class OutOfTime(BaseException):
    pass


_local = threading.local()


def set_deadline(at):
    _local.deadline = at


def time_left():
    at = getattr(_local, "deadline", None)
    return None if at is None else at - time.time()


def wait(delay):
    if getattr(_local, "pacer", None) is None:
        _local.pacer = Pacer()
    return _local.pacer.wait(delay)
