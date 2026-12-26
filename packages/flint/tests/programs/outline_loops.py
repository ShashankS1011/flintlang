# Same output under CPython and Flint: main() cannot compile (try/except), so its loops are outlined;
# the ones that can move run natively, the others stay in CPython, and every answer is Python's.
import sys


def main():
    data = sys.stdin.read().split()
    try:
        n = int(data[0])
    except ValueError:
        n = 10
    xs = [int(v) for v in data[1:]]
    total = 0
    count = 0
    k = 0
    for i in range(n):              # outlined: total, count, k bound before, i not read after
        x = (i * i + k) % 7
        if x == 3:
            continue
        total += x
        count += 1
        if count > 10 ** 9:
            break
    else:
        count += 100
    while k < n:                     # outlined
        k += 3
    print(total, count, k)
    big = 1
    for j in range(80):              # outlined, overflows 64 bits: falls back to CPython, same answer
        big = big * 3 + j
    print(big)
    for j in range(len(xs)):         # mutates a list from outside the loop: stays in CPython
        xs[j] = xs[j] * 2
    print(xs)
    for q in range(n):               # q is read after the loop and unbound if it never ran: stays in Python
        pass
    print(q)
    empty = 0
    for e in range(0):               # runs zero times
        empty += 1
    print(empty)
    acc = 0.0
    m = 0
    while m < len(xs):
        acc += xs[m] / 3
        m += 1
    print(acc, m)


main()
