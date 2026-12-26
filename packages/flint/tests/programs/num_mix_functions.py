# flint: native
# Parameters, returns and reductions that see both ints and floats.
def half(v):
    if v % 2 == 0:
        return v // 2
    return v / 2


def scale(v, f=1):
    return v * f


def acc(vals):
    t = 0
    for v in vals:
        t += v
    return t


print(half(4), half(5), half(8.0))
print(scale(3), scale(3, 0.5), scale(2.5), scale(True, 3))
print(acc([1, 2, 3]), acc([0.5, 1.5]), acc([]))
print(sum([1, 2.5, 3]), sum([0.1] * 10 + [1]), sum([1, 2], 0.0), sum([1.5], 1))
print(min(3, 2.0, 2), max(1, 1.0), max([1.0, 1]), min([2.0, 2, 1, 1.0]))
nums = [3, 1.5, 2, 0.5, 2.0, 1]
print(sorted(nums), sorted(nums, reverse=True), sorted(nums, key=lambda v: -v))
print(sorted([1.0, 1, 0, 0.0, -0.0]), sorted([1.0, 1, True], reverse=True))
best = 0
for v in nums:
    if v > best:
        best = v
print(best)
r = round(2.675, 2)
q = 10
q = round(q, -1)
print(r, q, round(7, -1), abs(-3), abs(-3.5))
