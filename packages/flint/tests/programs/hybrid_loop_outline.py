# Same output under CPython and Flint. The try block keeps main in Python, while the hot
# integer loop inside main is outlined and runs natively.
def main():
    total = 0
    try:
        n = 200000
    except ValueError:
        n = 0
    for i in range(n):
        total += i * i
    print(total)


main()
