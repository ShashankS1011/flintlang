# Same output under CPython and Flint. The loop appends to a list created in Python, so the
# outlined loop must stay in Python where the appends are visible after the loop.
def main():
    xs = [0]
    try:
        n = 1000
    except ValueError:
        n = 0
    for i in range(n):
        xs.append(i)
    print(len(xs), xs[-1], sum(xs))


main()
