# flint: native
# A float format with a precision and no type ("{:.3}"): Python's own rules, not C's %g.
xs = [0.0, -0.0, 1.0, 123.0, 100.0, 1234.5, 0.0001, 0.00001, 2.675, 1e16, 99.99, 9.999, 1.5e-7, 12.0, -3.25,
      float("inf"), 0.5, 1e-4, 123456789.0]
for x in xs:
    print(f"{x:.1}|{x:.2}|{x:.3}|{x:.4}|{x:.0}|{x:10.2}|{x:^12.4}|{x:<8.3}|{x:.3g}")
print("{:.5}".format(3.14159265), "{:+.2}".format(2.5))
