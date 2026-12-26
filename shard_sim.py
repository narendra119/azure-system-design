import bisect
import hashlib

NUM_KEYS = 100_000
VNODES = 100


def h(value: str) -> int:
    return int(hashlib.md5(value.encode()).hexdigest(), 16)


def modulo_owner(key: str, n: int) -> str:
    return f"shard{h(key) % n}"


class ConsistentHashRing:
    def __init__(self, shards: list[str], vnodes: int = VNODES):
        self.ring: list[tuple[int, str]] = []
        for s in shards:
            for v in range(vnodes):
                self.ring.append((h(f"{s}#v{v}"), s))
        self.ring.sort()
        self.positions = [pos for pos, _ in self.ring]

    def owner(self, key: str) -> str:
        pos = h(key)
        idx = bisect.bisect_right(self.positions, pos)
        if idx == len(self.ring):
            idx = 0
        return self.ring[idx][1]


keys = [f"group:{i}" for i in range(NUM_KEYS)]
shards_4 = [f"shard{i}" for i in range(4)]
shards_5 = [f"shard{i}" for i in range(5)]

# 1. Modulo hashing: 4 -> 5 shards
mod_moved = sum(1 for k in keys if modulo_owner(k, 4) != modulo_owner(k, 5))

# 2. Consistent hashing with virtual nodes: 4 -> 5 shards
ring_4 = ConsistentHashRing(shards_4)
ring_5 = ConsistentHashRing(shards_5)
ch_moved = sum(1 for k in keys if ring_4.owner(k) != ring_5.owner(k))

print(f"Keys tested: {NUM_KEYS:,} (scaling from 4 shards -> 5 shards)")
print(f"Modulo hashing moved:     {mod_moved:>6,} keys ({mod_moved / NUM_KEYS * 100:.1f}%)")
print(f"Consistent hashing moved: {ch_moved:>6,} keys ({ch_moved / NUM_KEYS * 100:.1f}%)")
