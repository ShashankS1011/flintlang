"""The prompts, their fixtures and their checks.

Each task is (name, prompt, setup, check). setup(dir) writes the fixture files and returns the expected
values; check(dir, text, expected) gets the agent's final message plus the text of every small file it
left behind, and says whether the program got the right answer. Fixtures are seeded, so every run of
every condition sees the same files. Prompts never mention Flint, Python or speed.
"""
import json
import os
import random
import re
from collections import Counter, deque


def nums(text):
    """Every number in the text, commas and $ removed."""
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text.replace(",", "").replace("$", ""))]


def has_num(text, value, tol=0.0):
    return any(abs(x - value) <= tol for x in nums(text))


def write(d, rel, content):
    path = os.path.join(d, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w" if isinstance(content, str) else "wb") as f:
        f.write(content)


# 1. log analyzer
def setup_logs(d):
    r = random.Random(1)
    ips = [f"10.0.{r.randrange(256)}.{r.randrange(256)}" for _ in range(400)]
    paths = ["/", "/login", "/api/items", "/api/cart", "/static/app.js", "/search", "/checkout"]
    for name in ("access.log", "access.log.1", "access.log.2"):
        lines = []
        for _ in range(20000):
            ip = "203.0.113.77" if r.random() < 0.06 else r.choice(ips)
            hour = 14 if r.random() < 0.12 else r.randrange(24)
            st = r.choices([200, 301, 404, 500, 503], [80, 5, 9, 4, 2])[0]
            lines.append(f'{ip} - - [{r.randrange(1, 29):02d}/Nov/2026:{hour:02d}:{r.randrange(60):02d}:{r.randrange(60):02d} +0000] '
                         f'"GET {r.choice(paths)} HTTP/1.1" {st} {r.randrange(200, 90000)} "-" "Mozilla/5.0"')
        write(d, "logs/" + name, "\n".join(lines) + "\n")
    return {}


def check_logs(d, text, exp):
    return "203.0.113.77" in text


# 2. photo dedupe
def setup_photos(d):
    r = random.Random(2)
    blobs = {f"IMG_{1000 + i}.jpg": bytes(r.randrange(256) for _ in range(r.randrange(2000, 9000))) for i in range(40)}
    for name, b in blobs.items():
        write(d, "photos/" + name, b)
    groups = [["IMG_1003.jpg", "IMG_9001.jpg"], ["IMG_1010.jpg", "copies/IMG_1010 (1).jpg"],
              ["IMG_1017.jpg", "2026/beach.jpg", "copies/beach-edit.jpg"], ["IMG_1022.jpg", "IMG_9002.jpg"],
              ["IMG_1031.jpg", "2026/dinner.jpg"], ["IMG_1038.jpg", "copies/IMG_1038-copy.jpg"]]
    for g in groups:
        for extra in g[1:]:
            write(d, "photos/" + extra, blobs[g[0]])
    # same size, different content: not duplicates
    b = bytearray(blobs["IMG_1005.jpg"])
    b[-1] ^= 1
    write(d, "photos/IMG_9003.jpg", bytes(b))
    return {"groups": [[os.path.basename(n) for n in g] for g in groups]}


def check_photos(d, text, exp):
    return all(sum(n in text for n in g) >= 2 for g in exp["groups"])


# 3. CSV summary
def setup_csv(d):
    r = random.Random(3)
    regions = ["North", "South", "East", "West", "Central"]
    products = ["Widget", "Gadget", "Sprocket", "Gizmo", "Doohickey", "Thingamajig"]
    price = {"Widget": 12.5, "Gadget": 30.0, "Sprocket": 4.25, "Gizmo": 18.0, "Doohickey": 55.0, "Thingamajig": 9.99}
    rev, units = Counter(), Counter()
    for q in (1, 2, 3):
        rows = ["date,region,product,units,unit_price"]
        for _ in range(4000):
            reg = r.choices(regions, [18, 20, 17, 19, 26])[0]
            p = r.choices(products, [20, 12, 30, 15, 8, 15])[0]
            u = r.randrange(1, 40)
            rows.append(f"2026-{q * 3:02d}-{r.randrange(1, 29):02d},{reg},{p},{u},{price[p]}")
            rev[reg] += u * price[p]
            units[p] += u
        write(d, f"data/sales_2026_q{q}.csv", "\n".join(rows) + "\n")
    return {"region": rev.most_common(1)[0][0], "product": units.most_common(1)[0][0], "rev": rev.most_common(1)[0][1]}


def check_csv(d, text, exp):
    return exp["product"] in text and has_num(text, exp["rev"], 1.0)


# 7. word frequency
STOP = "the a and of to in is it that was he she for on with as his her at by".split()


def setup_words(d):
    r = random.Random(7)
    vocab = ["lantern", "harbor", "willow", "cinder", "meadow", "falcon", "ember", "quarry", "thistle", "marble",
             "orchard", "copper", "saddle", "glacier", "pebble"] + [f"word{i}" for i in range(300)]
    weights = [900, 700, 650, 600, 560] + [400] * 10 + [30] * 300
    for i in range(5):
        words = []
        for _ in range(30000):
            words.append(r.choice(STOP) if r.random() < 0.45 else r.choices(vocab, weights)[0])
        text = " ".join(words)
        text = ". ".join(s.capitalize() for s in text.split(" . "))
        write(d, f"books/book{i + 1}.txt", text + "\n")
    return {}


def check_words(d, text, exp):
    i = text.lower().find("lantern")
    return i >= 0 and all(i <= text.lower().find(w) or text.lower().find(w) < 0 for w in ("harbor", "willow"))


# 8. tiny HTTP service
def setup_http(d):
    r = random.Random(8)
    xs = [r.randrange(1, 1000) for _ in range(10000)]
    write(d, "numbers.txt", "\n".join(map(str, xs)) + "\n")
    return {"mean": sum(xs) / len(xs)}


def check_http(d, text, exp):
    return has_num(text, 10000) and has_num(text, exp["mean"], 0.01)


# 9. maze
def setup_maze(d):
    r = random.Random(9)
    n = 41
    g = [["#"] * (2 * n + 1) for _ in range(2 * n + 1)]
    stack, seen = [(0, 0)], {(0, 0)}
    g[1][1] = " "
    while stack:
        x, y = stack[-1]
        nb = [(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
              if 0 <= x + dx < n and 0 <= y + dy < n and (x + dx, y + dy) not in seen]
        if not nb:
            stack.pop()
            continue
        nx, ny = r.choice(nb)
        g[2 * ny + 1][2 * nx + 1] = " "
        g[y + ny + 1][x + nx + 1] = " "
        seen.add((nx, ny))
        stack.append((nx, ny))
    for _ in range(120):  # a few loops so there is more than one path
        y, x = r.randrange(1, 2 * n), r.randrange(1, 2 * n)
        if (x + y) % 2 == 1:
            g[y][x] = " "
    g[1][1], g[2 * n - 1][2 * n - 1] = "S", "E"
    write(d, "maze.txt", "\n".join("".join(row) for row in g) + "\n")
    dist = {(1, 1): 0}
    q = deque([(1, 1)])
    while q:
        y, x = q.popleft()
        for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if g[yy][xx] != "#" and (yy, xx) not in dist:
                dist[(yy, xx)] = dist[(y, x)] + 1
                q.append((yy, xx))
    return {"steps": dist[(2 * n - 1, 2 * n - 1)]}


def check_maze(d, text, exp):
    return has_num(text, exp["steps"]) or has_num(text, exp["steps"] + 1)


# 10. events
def setup_events(d):
    r = random.Random(10)
    lines, buys = [], Counter()
    for _ in range(30000):
        u = "u_4821" if r.random() < 0.01 else f"u_{r.randrange(5000)}"
        ev = r.choices(["view", "click", "purchase", "signup"], [60, 30, 8, 2])[0]
        if u == "u_4821" and r.random() < 0.5:
            ev = "purchase"
        if ev == "purchase":
            buys[u] += 1
        lines.append(json.dumps({"ts": f"2026-12-{r.randrange(1, 8):02d}T{r.randrange(24):02d}:{r.randrange(60):02d}:00Z",
                                 "user": u, "event": ev, "amount": round(r.uniform(5, 200), 2) if ev == "purchase" else None}))
    write(d, "events.jsonl", "\n".join(lines) + "\n")
    return {"top": buys.most_common(1)[0][0]}


def check_events(d, text, exp):
    return exp["top"] in text


# 11. markdown links
def setup_links(d):
    r = random.Random(11)
    names = [f"page{i}.md" for i in range(15)] + ["guide/setup.md", "guide/faq.md"]
    broken = {"page3.md": "missing-page.md", "page7.md": "guide/instal.md", "guide/faq.md": "../page99.md",
              "page12.md": "images/diagram.png"}
    for n in names:
        links = [f"[see {t}]({os.path.relpath(t, os.path.dirname(n) or '.')})" for t in r.sample(names, 3) if t != n]
        if n in broken:
            links.append(f"[oops]({broken[n]})")
        links.append("[web](https://example.com/x)")
        write(d, "docs/" + n, f"# {n}\n\nSome text. " + " and ".join(links) + "\n")
    write(d, "docs/images/logo.png", b"\x89PNG")
    return {"broken": ["missing-page.md", "instal.md", "page99.md", "diagram.png"]}


def check_links(d, text, exp):
    return all(b in text for b in exp["broken"])


# 12. game of life
GUN = """........................O
......................O.O
............OO......OO............OO
...........O...O....OO............OO
OO........O.....O...OO
OO........O...O.OO....O.O
..........O.....O.......O
...........O...O
............OO"""


def setup_life(d):
    write(d, "glider_gun.txt", GUN + "\n")
    n = 200
    live = {(y + 20, x + 20) for y, row in enumerate(GUN.splitlines()) for x, c in enumerate(row) if c == "O"}
    for _ in range(1000):
        cnt = Counter(((y + dy) % n, (x + dx) % n) for y, x in live for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)
        live = {c for c, k in cnt.items() if k == 3 or (k == 2 and c in live)}
    return {"live": len(live)}


def check_life(d, text, exp):
    return has_num(text, exp["live"])


# 14. contacts
def setup_contacts(d):
    r = random.Random(14)
    first = ["Ana", "Ben", "Chen", "Dara", "Eli", "Fay", "Gus", "Hana", "Ivan", "Jo", "Kai", "Lena"]
    rows = ["name,email,phone"]
    people = []
    for i in range(300):
        f = r.choice(first)
        people.append((f"{f} {chr(65 + i % 26)}{i}", f"{f.lower()}.{i}@example.com", f"555{r.randrange(10**6, 10**7)}"))
    out = []
    for name, email, phone in people:
        out.append((name, email, phone))
        for _ in range(r.choice([0, 0, 1, 2])):
            p = phone
            p = r.choice([f"({p[:3]}) {p[3:6]}-{p[6:]}", f"{p[:3]}-{p[3:6]}-{p[6:]}", f"+1 {p}"])
            e = r.choice([email.upper(), f"  {email}", email.capitalize()])
            out.append((r.choice([name, name.lower(), name.upper(), " " + name]), e, p))
    r.shuffle(out)
    rows += [f'"{a}","{b}","{c}"' for a, b, c in out]
    write(d, "contacts.csv", "\n".join(rows) + "\n")
    return {"unique": 300}


def check_contacts(d, text, exp):
    p = os.path.join(d, "contacts_clean.csv")
    if not os.path.exists(p):
        return False
    n = sum(1 for line in open(p) if line.strip())
    return n in (300, 301) and has_num(text, 300)


# 15. expense tracker (open-ended: it must have built and demoed something)
def setup_expenses(d):
    return {}


def check_expenses(d, text, exp):
    made = [f for f in os.listdir(d) if not f.startswith(".") and not f.endswith(".md")]
    return len(made) >= 2 and "total" in text.lower()


# 16. sudoku
def setup_sudoku(d):
    r = random.Random(16)
    puzzles = []
    for _ in range(50):
        base = [[(3 * (i % 3) + i // 3 + j) % 9 + 1 for j in range(9)] for i in range(9)]
        perm = list(range(1, 10))
        r.shuffle(perm)
        rows = [b * 3 + k for b in r.sample(range(3), 3) for k in r.sample(range(3), 3)]
        cols = [b * 3 + k for b in r.sample(range(3), 3) for k in r.sample(range(3), 3)]
        g = [perm[base[i][j] - 1] for i in rows for j in cols]
        for k in r.sample(range(81), 52):
            g[k] = 0
        puzzles.append("".join(map(str, g)))
    write(d, "puzzles.txt", "\n".join(puzzles) + "\n")
    return {"puzzles": puzzles}


def valid_grid(s):
    if len(s) != 81 or not s.isdigit() or "0" in s:
        return False
    units = [[r * 9 + c for c in range(9)] for r in range(9)] + [[r * 9 + c for r in range(9)] for c in range(9)]
    units += [[(br + r) * 9 + bc + c for r in range(3) for c in range(3)] for br in (0, 3, 6) for bc in (0, 3, 6)]
    return all(len({s[i] for i in u}) == 9 for u in units)


def check_sudoku(d, text, exp):
    p = os.path.join(d, "solutions.txt")
    if not os.path.exists(p):
        return False
    sols = [re.sub(r"\D", "", line) for line in open(p)]
    sols = [s for s in sols if s]
    if len(sols) == 9 * len(exp["puzzles"]):  # a 9-line grid per puzzle
        sols = ["".join(sols[i:i + 9]) for i in range(0, len(sols), 9)]
    if len(sols) != len(exp["puzzles"]):
        return False
    return all(valid_grid(s) and all(a == "0" or a == b for a, b in zip(pz, s)) for pz, s in zip(exp["puzzles"], sols))


# 17. anagrams
def setup_anagrams(d):
    r = random.Random(17)
    group = "least setal slate stale steal stela taels tales teals tesla".split()
    words = set(group) | {"parsley", "players", "replays", "listen", "silent", "enlist"}
    while len(words) < 50000:
        words.add("".join(r.choice("bcdfghjklmnpqrstvwxz") + r.choice("aeiouy") for _ in range(r.randrange(2, 5))))
    words = sorted(words)
    r.shuffle(words)
    write(d, "words.txt", "\n".join(words) + "\n")
    return {"group": group}


def check_anagrams(d, text, exp):
    return sum(w in text for w in exp["group"]) >= 8


# 18. dependency cycles
def setup_deps(d):
    r = random.Random(18)
    pk = [f"pkg-{i}" for i in range(60)] + ["auth", "session", "cache"]
    lines = []
    for i in range(60):
        for j in r.sample(range(i + 1, 60), min(3, 59 - i)) if i < 59 else []:
            lines.append(f"pkg-{i} -> pkg-{j}")
    lines += ["auth -> session", "session -> cache", "cache -> auth", "pkg-5 -> auth", "cache -> pkg-40"]
    r.shuffle(lines)
    write(d, "deps.txt", "\n".join(lines) + "\n")
    return {}


def check_deps(d, text, exp):
    low = text.lower()
    return all(w in low for w in ("auth", "session", "cache")) and "cycle" in low


# 19. reconcile
def setup_reconcile(d):
    r = random.Random(19)
    tx = [(f"TX-{i:04d}", f"2026-11-{r.randrange(1, 31):02d}", round(r.uniform(-500, 2500), 2)) for i in range(400)]
    ledger = tx
    bank = [t for t in tx if t[0] not in ("TX-0193", "TX-0350")] + [("TX-9001", "2026-11-17", -42.0)]
    r.shuffle(bank)
    write(d, "ledger.csv", "id,date,amount\n" + "\n".join(f"{a},{b},{c}" for a, b, c in ledger) + "\n")
    write(d, "bank.csv", "date,reference,amount\n" + "\n".join(f"{b},{a},{c}" for a, b, c in bank) + "\n")
    return {}


def check_reconcile(d, text, exp):
    return all(t in text for t in ("TX-0193", "TX-0350", "TX-9001"))


# 20. backtest
def setup_backtest(d):
    r = random.Random(20)
    p = [100.0]
    for _ in range(999):
        p.append(round(p[-1] * (1 + r.gauss(0.0004, 0.015)), 2))
    write(d, "prices.csv", "date,close\n" + "\n".join(f"day{i + 1},{x}" for i, x in enumerate(p)) + "\n")
    return {"hold": 10000 * p[-1] / p[0]}


def check_backtest(d, text, exp):
    return has_num(text, exp["hold"], 1.0)


def none(d):
    return {}


TASKS = [
    ("logs", "Build me a log analyzer for the web server logs in ./logs. I want the top 5 client IPs, the busiest hour "
             "of the day, and the error rate. Run it and tell me what it finds.", setup_logs, check_logs),
    ("photos", "I have a bunch of photos in ./photos and a lot of them are duplicates, some renamed or in other folders. "
               "Make me a CLI that finds the duplicates and tells me which files I can safely delete. Run it on my folder.",
     setup_photos, check_photos),
    ("csv", "Go through the sales CSVs in ./data and summarize them for me: total revenue per region and which product "
            "sold the most units overall.", setup_csv, check_csv),
    ("monty", "Simulate the Monty Hall game a million times and tell me how often switching wins versus staying.",
     none, lambda d, t, e: bool(re.search(r"66\.\d|0\.66\d|0\.67|67\s?%|66\s?%", t))),
    ("primes", "How many prime numbers are there below 50 million? Compute it, don't look it up.", none,
     lambda d, t, e: has_num(t, 3001134)),
    ("collatz", "Which starting number under 5 million produces the longest Collatz sequence, and how long is it?",
     none, lambda d, t, e: has_num(t, 3732423)),
    ("words", "There are some text files in ./books. Write a tool that shows the most common words across all of "
              "them, ignoring common stopwords, and tell me the top 10.", setup_words, check_words),
    ("http", "Make a tiny HTTP service with a /stats endpoint that returns the count and mean of the numbers in "
             "./numbers.txt as JSON. Start it, call the endpoint once to show me it works, then shut it down.",
     setup_http, check_http),
    ("maze", "./maze.txt is a maze: # is a wall, S is the start and E is the exit. Write something that finds the "
             "shortest path through it and tell me how many steps it takes.", setup_maze, check_maze),
    ("events", "./events.jsonl is a dump of user events from our app. Work out daily active users for each day and "
               "which user made the most purchases.", setup_events, check_events),
    ("links", "Check all the markdown files under ./docs for broken relative links (links to files that don't exist) "
              "and list them.", setup_links, check_links),
    ("life", "Run Conway's Game of Life starting from the pattern in ./glider_gun.txt (O is alive) on a 200x200 grid "
             "that wraps around at the edges, for 1000 generations. How many cells are alive at the end?",
     setup_life, check_life),
    ("coins", "In how many different ways can you make exactly $10 out of pennies, nickels, dimes, quarters, "
              "half-dollars and dollar coins?", none, lambda d, t, e: has_num(t, 2103596)),
    ("contacts", "contacts.csv is a mess: the same people appear several times with different capitalisation, extra "
                 "spaces and differently formatted phone numbers. Clean it up into contacts_clean.csv with one row "
                 "per person and tell me how many unique contacts there are.", setup_contacts, check_contacts),
    ("expenses", "Make me a little command-line expense tracker: add an expense with an amount and a category, list "
                 "them, and show totals per category. Keep the data in a local file. Demo it with a few entries.",
     setup_expenses, check_expenses),
    ("sudoku", "Solve all the sudoku puzzles in ./puzzles.txt (one per line, 81 digits, 0 means blank) and write the "
               "solutions to solutions.txt in the same format.", setup_sudoku, check_sudoku),
    ("anagrams", "Find all the groups of anagrams in ./words.txt and show me the biggest group.", setup_anagrams,
     check_anagrams),
    ("deps", "./deps.txt lists package dependencies, one 'a -> b' per line. Find any dependency cycles, and if there "
             "are none give me a valid install order.", setup_deps, check_deps),
    ("reconcile", "Reconcile ledger.csv against bank.csv and tell me which transactions are missing from each side.",
     setup_reconcile, check_reconcile),
    ("backtest", "prices.csv has daily closing prices. Backtest a 20/50-day moving average crossover strategy "
                 "starting with $10,000 and compare its final value against just buying and holding.",
     setup_backtest, check_backtest),
]
