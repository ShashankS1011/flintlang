# Same output under CPython and Flint: str methods with start/end, and the case-changing methods.
# flint: native
words = ["", "a", "abc", "abcabc", "hello World", "  x y  ", "AbC dEf-gh 9i"]
subs = ["", "a", "bc", "abc", "zz", " "]
bounds = [-10, -3, -1, 0, 1, 2, 3, 5, 20]
for s in words:
    for sub in subs:
        print(s.find(sub), s.rfind(sub), s.count(sub))
        for a in bounds:
            print(s.find(sub, a), s.rfind(sub, a), s.count(sub, a), end=" ")
            for b in bounds:
                print(s.find(sub, a, b), s.rfind(sub, a, b), s.count(sub, a, b), end=" ")
            print()
    print(s.title(), s.capitalize(), s.swapcase(), s.isnumeric(), s.isdecimal())
print("hello".index("l", 3), "x1y22".isnumeric(), "123".isdecimal())
