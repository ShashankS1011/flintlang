# flint: native
# round(x, n) of a value whose type only the end of inference settles: sum([]) is the int 0.
a = round(sum([]), 1)
b = round(sum(sorted([], reverse=True)), 0)
c = 3
c += round(sum(list(reversed([]))), 3)
print(a, b, c, f"{round(a, 1):}|{10}")
print(round(2.5, 0), round(7, -1), round(1.25, 1))
