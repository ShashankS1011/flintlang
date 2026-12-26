# len() of a value whose type nothing settles (it comes from looping over an empty literal) is
# left to CPython instead of failing to compile; the rest of the program is unaffected.
print([len(w) for w in []], sorted([len(w) for w in []] + [3, 1]))
total = 0
for w in ["ab", "c"]:
    total += len(w)
print(total)
