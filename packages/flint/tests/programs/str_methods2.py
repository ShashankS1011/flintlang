# Same output under CPython and Flint: partition, padding, rsplit, split limits, prefix tests and the rest.
# flint: native
words = ["", "a", "=", "a=b=c", "==", "=a", "a=", "hello world", "  lead and trail  ", "x\ty\tz", "Ab\x1cc d",
         "One Two", "one Two", "ONE", "1st Place", "_id9", "9id", "a b\x1f", "line1\nline2\r\nline3\rl4\x0bl5\x0c\x1c\x1d\x1e"]
for s in words:
    print(repr(s), s.partition("="), s.rpartition("="), s.partition("=="), s.rpartition("ab"))
    for w in [-1, 0, 1, 2, 5, 6, 7, 12, 25]:
        print(repr(s.ljust(w)), repr(s.rjust(w, "*")), repr(s.center(w)), repr(s.center(w, "-")), end=" ")
    print()
    print(s.split(), s.rsplit(), s.split(None, 1), s.rsplit(None, 1), s.split(None, 0), s.rsplit(None, 0))
    print(s.split("="), s.rsplit("="), s.split("=", 1), s.rsplit("=", 1), s.rsplit("=", 0), s.split(maxsplit=2))
    print(s.splitlines(), s.splitlines(True), s.strip(), s.lstrip(), s.rstrip(), s.isspace())
    print(s.startswith("a"), s.endswith("="), s.startswith(("x", "=", "a")), s.endswith(("c", "d")),
          s.startswith("", len(s)), s.startswith("", len(s) + 1), s.startswith("=", 1), s.endswith("b", 0, 3),
          s.endswith("", -100, -50), s.startswith("a", -3))
    print(s.removeprefix("a"), s.removesuffix("="), s.removeprefix(""), s.removesuffix(""))
    print(s.replace("=", "+", 1), s.replace("", "|"), s.replace("", "|", 2), s.replace("a", "", 0), s.replace("=", "++"))
    print(repr(s.expandtabs()), repr(s.expandtabs(4)), repr(s.expandtabs(1)), repr(s.expandtabs(0)), s.casefold())
    print(s.istitle(), s.isascii(), s.isidentifier(), s.isprintable(), s.title().istitle())
    if "=" in s:
        print(s.rindex("="), s.rindex("=", 0, len(s)), s.index("="))
print("a,b,,c,".rsplit(",", 2), "  a  b  ".split(None, 1), "  a  b  ".rsplit(None, 1), "".split(None, 0))
print("aXbXc".split("X", -1), "x".center(4, "ab"[0]), "abc".center(4), "abc".center(5), "ab".center(5), "ab".center(4))
print(repr("\x00\x07\r\x7f\x1b[0m"), ["tab\there", "cr\r"])
