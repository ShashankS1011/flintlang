# args: 300000
import sys
from dataclasses import dataclass

MOD = 1000000007


@dataclass
class Report:
    name: str
    value: int

    def show(self):
        return f"{self.name}: {self.value}"


def collatz_best(n):
    best, best_len = 1, 1
    for s in range(2, n):
        x, steps = s, 1
        while x != 1:
            x = x // 2 if x % 2 == 0 else 3 * x + 1
            steps += 1
        if steps > best_len:
            best, best_len = s, steps
    return best, best_len


def word_counts(text):
    counts = {}
    for w in text.lower().split():
        counts[w] = counts.get(w, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]


def poly_hash(xs):
    h = 0
    for x in xs:
        h = (h * 31 + x) % MOD
    return h


def big(n):
    r = 1
    for i in range(1, n):
        r = r * i
    return r % 1000


def main():
    reports = []
    try:
        reports.append(Report("collatz", collatz_best(int(sys.argv[1]))[1]))
    except ValueError:
        reports.append(Report("collatz", -1))
    reports.append(Report("words", word_counts("the cat and the hat and the bat " * 20000)[0][1]))
    reports.append(Report("hash", poly_hash(list(range(2000000)))))
    reports.append(Report("factorial mod 1000 (overflows 64 bits)", big(30)))
    for r in reports:
        print(r.show())


main()
