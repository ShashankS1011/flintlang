# flint: native
# enumerate() and zip() turned into lists, sorted or reversed, not just looped over.
print(list(enumerate("ab")), list(enumerate([5, 6], 1)), list(zip([1, 2, 3], "xy")))
pairs = sorted(zip([3, 1, 2], ["c", "a", "b"]))
print(pairs, list(reversed(list(enumerate([7, 8])))))
print(sorted(enumerate([2.5, 1.0, 3.25]), key=lambda p: p[1]))
