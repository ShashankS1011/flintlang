# Same output under CPython and Flint: sys.stdin.buffer gives bytes (printed b'..', indexed as ints),
# text reads use universal newlines, and bytes methods use bytes' own whitespace and line rules.
# flint: native
import sys

data = sys.stdin.buffer.read()
print(len(data), data[:12], data[0], data[-1], data.count(b"\r"), b"\r\n" in data)
words = data.split()
print(words[:4], [int(w) for w in words if w.isdigit()], sum(int(w) for w in words if w.isdigit()))
print(data.splitlines()[:3], data.split(b"\n")[1], data.strip()[-5:], b"-".join(words[:3]))
print(words[0].decode(), words[0].upper(), words[1] + b"!", words[1] * 2, list(words[1]), words[2][1:])
print(b"a\x1cb".split(), "a\x1cb".split(), b"x\x0by".splitlines(), "x\x0by".splitlines(), b" \x1c ".strip())
print(b"abc" == "abc", b"abc" != "abc", b"abc" < b"abd", sorted([b"b", b"a"]), {b"k": 1}, str(b"q'"), repr(b'"'))
counts = {}
for c in data[:20]:
    counts[c] = counts.get(c, 0) + 1
print(sorted(counts.items())[:4], "x".encode(), b"\x00\xff\t")
with open("t.bin", "wb") as g:
    g.write(b"one\r\ntwo\rthree\n\xfe")
with open("t.bin", "rb") as g:
    raw = g.read()
print(raw, len(raw))
with open("t.txt", "w") as f:
    f.write("l1\r\nl2\rl3\n")
with open("t.txt") as f:
    print(repr(f.read()))
with open("t.txt") as f:
    print([line for line in f])
print(sorted(b"cab"), max(b"az"), list(reversed(b"ab")), set(b"aa"), sum(b"ab"))
