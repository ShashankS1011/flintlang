# flint: native
# Digit grouping in format specs: "," and "_" every 3 digits, "_" every 4 in hex, octal and binary.
n = 12442
x = 1234567.5
print(f"{n:_}|{n:,}|{-1234567:_}|{x:_.2f}|{x:,.1f}|{x:_}|{255:_x}|{12345678:_b}|{4096:_o}|{n:>12_}")
print("{:_}".format(10 ** 9), f"{0:_}", f"{999:_}", f"{1000:_d}")
