# Same output under CPython and Flint: non-ASCII literals keep the program in CPython (hybrid mode).
# args: héllo wörld
import sys

s = "é" * 3 + "ß"
print(len(s), s.upper(), s[1], ord(s[0]), chr(233), chr(0x1F600), f"{s}!", "naïve".title(), sys.argv[1:])


def count(words):
    n = 0
    for w in words:
        n += len(w)
    return n


print(count(sys.argv[1:]), count(["abc", "dé"]))
