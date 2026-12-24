from js import export

# A swirling particle field: every frame, each particle is pulled toward the
# centre, spun around the y axis and kicked by a cheap noise term.
N = 20000
pos = [0.0] * (N * 3)
vel = [0.0] * (N * 3)
seed = 12345


def rnd() -> float:
    global seed
    seed = (seed * 1103515245 + 12345) % 2147483648
    return seed / 2147483648.0


for i in range(N):
    pos[3 * i] = rnd() * 20.0 - 10.0
    pos[3 * i + 1] = rnd() * 4.0 - 2.0
    pos[3 * i + 2] = rnd() * 20.0 - 10.0


@export
def step(dt: float, t: float) -> list[float]:
    for i in range(N):
        j = 3 * i
        x = pos[j]
        y = pos[j + 1]
        z = pos[j + 2]
        r2 = x * x + y * y + z * z + 0.5
        inv = 1.0 / (r2 ** 0.5)
        ax = -x * inv * 2.0 - z * 1.6 * inv
        ay = -y * 3.0 + (((i * 7919) % 97) / 97.0 - 0.5) * 0.4 * (1.0 + 0.5 * (t % 3.0))
        az = -z * inv * 2.0 + x * 1.6 * inv
        vel[j] = vel[j] * 0.995 + ax * dt
        vel[j + 1] = vel[j + 1] * 0.98 + ay * dt
        vel[j + 2] = vel[j + 2] * 0.995 + az * dt
        pos[j] = x + vel[j] * dt
        pos[j + 1] = y + vel[j + 1] * dt
        pos[j + 2] = z + vel[j + 2] * dt
    return pos


@export
def count() -> int:
    return N
