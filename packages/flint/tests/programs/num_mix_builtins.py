# flint: native
# Library calls, formatting, unpacking and comparisons on numbers that mix ints and floats.
import heapq
import bisect
import math
from collections import deque, defaultdict
h = []
heapq.heappush(h, 3)
heapq.heappush(h, 1.5)
heapq.heappush(h, 2)
print(h, heapq.heappop(h), h)
xs = [1, 2.5, 4]
print(bisect.bisect_left(xs, 2), bisect.bisect_right(xs, 4.0))
bisect.insort(xs, 3)
print(xs)
q = deque()
q.append(1)
q.append(2.5)
print(q, q.popleft())
dd = defaultdict(int)
dd["a"] += 1
dd["b"] += 0.5
print(dd["a"], dd["b"])
s = {3, 1.5, 2, 7.0}
print(s)
print("%d %s %.1f %5s" % (xs[1], xs[1], xs[0], xs[0]))
v = 0
v = v + 2.5
print(f"{v:>8.3f}|{v:e}|{xs[0]:d}|{xs[0]:x}")
print(sum(x * 2 for x in xs), sum(x for x in [1, 2]), max(x for x in xs), min(xs, key=lambda t: -t))
a, b = 1, 2.5
a, b = b, a
print(a, b)
def pair(n):
    if n > 0:
        return (n, 1)
    return (0.5, 2)
print(pair(3), pair(0))
m = 4
m = m / 2
print(math.floor(m), math.ceil(m), math.sqrt(m), int(m), float(m), str(m), bool(m))
lst = [0] * 3
for i in range(3):
    lst[i] += i * 0.5
print(lst, [x for x in lst if x], {x: x * 2 for x in lst}, any(lst), all(lst))
pp = [1, 2.0]
print(pp == [1, 2], pp[0] == 1.0, pp > [1, 1], list(map(int, pp)), list(map(str, pp)), list(map(float, pp)))
print(round(2.5), round(pp[1]), round(pp[1], 1), pow(pp[0], 2), pow(pp[1], -1), divmod(pp[1], 0.75))
print(sorted([3, 1.5, 2], key=abs), sorted([(1, "b"), (1.0, "a")]), list(reversed(pp)))
