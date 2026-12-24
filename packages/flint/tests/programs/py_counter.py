# Same output under CPython and Flint: a Counter over values from a Python library (runs in CPython).
import re
import sys
from collections import Counter as C

c = C(re.findall(rb"[a-z]+", b"the cat and the hat and the bat"))
for w, k in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:3]:
    print(w.decode(), k)
