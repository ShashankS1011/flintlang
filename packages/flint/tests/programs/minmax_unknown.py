# flint: native
# min() and max() of several values, one of which only the end of inference settles (sum([]) is 0).
n = 5
n += 0.5
print(min(sum([][:3]), abs(round(n, 2))), max(sum([]), n), min(2.5, sum([])), max(sum([]), sum([])))
