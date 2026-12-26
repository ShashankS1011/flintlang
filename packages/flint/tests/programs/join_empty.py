# flint: native
# Joining an empty list: its elements can only be strs (or bytes), so it compiles.
print(repr(", ".join([])), "".join([]) == "", "-".join([w for w in "a b".split() if len(w) > 1]))
parts = []
print("|".join(parts) + "!")
parts.append("x")
print("|".join(parts))
print(b"".join([]), b",".join([b"a", b"b"]))
