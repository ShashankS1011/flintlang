# flint: native
# Sign flags in format specs: "+" and " " before non-negative numbers; -0.0 keeps its minus.
nan = float("nan")
print(f"{-0.0:+.1f}|{0.0: .1f}|{5: d}|{-5: d}|{nan:+}|{nan: }|{3.5: }|{-0.0:+}|{7:+x}|{7: >4}|{2.5:+e}|")
