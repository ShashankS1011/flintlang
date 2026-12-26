# flint: native
# %s and %r in %-formatting: str() or repr() of the value, right-aligned in a width unless %-.
s = "ab"
n = 42
x = 2.5
xs = [1, 2]
print("%r|%5r|%-6r|%.2r" % (s, s, s, s))
print("%s|%5s|%-5s|%.1s|%5.1s" % (s, s, s, s, s))
print("%s %5s %-5s %r %r" % (n, n, n, x, xs))
print("%s and %r" % (True, "q"))
