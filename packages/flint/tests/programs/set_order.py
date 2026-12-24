# Same output under CPython and Flint: set iteration order is CPython's, through random adds, removes and algebra.
# flint: native
seed = 2024


def rnd(n):
    global seed
    seed = (seed * 1103515245 + 12345) % 2147483648
    return (seed >> 8) % n


def big(v):
    return v * 1000000007 * 1000003 - 4611686018427387904 if v % 3 == 0 else v * 64


sets = [set(), {1, 2, 3}, set(range(50)), {big(i) for i in range(30)}]
for step in range(3000):
    i = rnd(len(sets))
    j = rnd(len(sets))
    s = sets[i]
    op = rnd(12)
    if op < 4:
        s.add(big(rnd(200)))
    elif op == 4:
        s.discard(big(rnd(200)))
    elif op == 5 and s:
        s.pop()
    elif op == 6:
        sets[i] = s | sets[j]
    elif op == 7:
        sets[i] = s & sets[j]
    elif op == 8:
        sets[i] = s - sets[j]
    elif op == 9:
        sets[i] = s ^ sets[j]
    elif op == 10:
        s -= sets[j]
        s |= {big(rnd(300)) for _ in range(rnd(20))}
    else:
        s ^= set(list(sets[j])[: rnd(10)])
    if step % 250 == 0:
        print(step, [len(x) for x in sets], list(sets[i])[:12])
for x in sets:
    print(len(x), list(x)[:30], sum(v % 1000 for v in x))
tup = {(rnd(5), rnd(5)) for _ in range(20)}
fl = {rnd(1000) / 7.0 for _ in range(30)}
print(list(tup), list(fl)[:10], {-1, -2, 1, 2, 0}, {4611686018427387904 * 2 - 1, 2305843009213693951, -2305843009213693951})
