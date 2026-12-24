# Same output under CPython and Flint: non-ASCII text on stdin (the native build reruns in CPython).
# flint: native
import sys

text = sys.stdin.read()
words = text.split()
print(len(text), len(words), [len(w) for w in words], words[1].upper(), sorted(words)[0])
counts = {}
for ch in text:
    counts[ch] = counts.get(ch, 0) + 1
print(sorted(counts.items())[-3:], text[3:9], text.find("caf"), chr(65))
