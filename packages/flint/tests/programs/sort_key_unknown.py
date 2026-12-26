# sorted(..., key=len) of an empty literal: its items have no type, so CPython runs it (no
# internal error); the result is Python's.
print(sorted([], key=len), sorted([[1, 2], [3]], key=len), max(["ab", "c"], key=len))
