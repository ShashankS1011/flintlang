# flint: native
# Same output under CPython and Flint: arguments are evaluated left to right, as Python does.
import heapq

log = []


def note(x):
    log.append(x)
    return x


def sep(x):
    log.append(len(x))
    return x


def three(a, b, c):
    return a * 100 + b * 10 + c


def bump():
    log.append(len(log))
    return len(log)


print(three(note(1), note(2), note(3)), log)
print(note(4), note(5), sep=sep("-"))
h = [5, 1, 3]
heapq.heapify(h)
print(heapq.heappop(h), heapq.heappop(h), heapq.heappop(h))
print(bump(), bump(), three(bump(), bump(), bump()))
print(log)
