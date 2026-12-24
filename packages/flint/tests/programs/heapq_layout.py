# Same output under CPython and Flint: heapq's list layout and pop order, step for step.
# flint: native
import heapq

seed = 99
h = []
log = []
for i in range(400):
    seed = (seed * 1103515245 + 12345) % 2147483648
    op = seed % 5
    if op < 3 or not h:
        heapq.heappush(h, (seed % 17, i % 3))
    elif op == 3:
        log.append(heapq.heappop(h))
    else:
        log.append(heapq.heappushpop(h, (seed % 23, 1)))
    if i % 50 == 0:
        print(h[:12])
print(log[:30], len(h))
xs = [9, 1, 8, 2, 7, 3, 6, 4, 5, 0, 5, 5]
heapq.heapify(xs)
print(xs, heapq.heapreplace(xs, 10), xs, heapq.heappushpop(xs, -1), heapq.heappushpop(xs, 7), xs)
