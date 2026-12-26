# flint: native
# Variables that some path reaches before they are assigned, read only where Python finds them bound.
n = 3
for i in range(n):
    if i > 0:
        print(prev)
    prev = i * 2
print(prev)
for i in range(n):
    last = i
print(last)


def pick(k):
    if k > 1:
        r = k * 10
    else:
        r = -1
    if k > 2:
        extra = 1
    if k > 2:
        return r + extra
    return r


def scaled():
    return SCALE * 2


if __name__ == "__main__":
    SCALE = 4
    print(pick(5), pick(0), pick(2), scaled())
