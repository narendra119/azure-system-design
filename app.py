import os
from fastapi import FastAPI, Response
from pydantic import BaseModel
import psycopg

SHARDS = [
    ("shard0", os.getenv("SHARD0_URL", "postgresql://lunchuser:lunchpass@127.0.0.1:5432/shard0")),
    ("shard1", os.getenv("SHARD1_URL", "postgresql://lunchuser:lunchpass@127.0.0.1:5432/shard1")),
    ("shard2", os.getenv("SHARD2_URL", "postgresql://lunchuser:lunchpass@127.0.0.1:5432/shard2")),
    ("shard3", os.getenv("SHARD3_URL", "postgresql://lunchuser:lunchpass@127.0.0.1:5432/shard3")),
]
# SHARD_MODE=modulo (route every group by group_id % 4)
# SHARD_MODE=split_hot (route hot group 6 by user_id % 4 across all 4 shards)
SHARD_MODE = os.getenv("SHARD_MODE", "modulo")
HOT_GROUP_ID = int(os.getenv("HOT_GROUP_ID", "6"))

app = FastAPI()


class VoteIn(BaseModel):
    user_id: int
    group_id: int
    round_id: int
    restaurant_id: int


def pick_shard(group_id: int, user_id: int) -> tuple[str, str]:
    if SHARD_MODE == "split_hot" and group_id == HOT_GROUP_ID:
        idx = user_id % len(SHARDS)
    else:
        idx = group_id % len(SHARDS)
    return SHARDS[idx]


@app.get("/health")
def health():
    return {
        "status": "ok",
        "shard_mode": SHARD_MODE,
        "hot_group_id": HOT_GROUP_ID,
        "shard_count": len(SHARDS),
    }


@app.post("/votes")
def cast_vote(vote: VoteIn, response: Response):
    shard_name, db_url = pick_shard(vote.group_id, vote.user_id)
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO votes (user_id, group_id, round_id, restaurant_id) VALUES (%s, %s, %s, %s) RETURNING id;",
                (vote.user_id, vote.group_id, vote.round_id, vote.restaurant_id),
            )
            vote_id = cur.fetchone()[0]
    response.headers["X-Shard"] = shard_name
    return {"vote_id": vote_id, "shard": shard_name, "mode": SHARD_MODE}


@app.get("/results/{group_id}/{round_id}")
def get_results(group_id: int, round_id: int, response: Response):
    if SHARD_MODE == "split_hot" and group_id == HOT_GROUP_ID:
        # Scatter-gather across all 4 shards and merge counts in Python
        merged: dict[str, int] = {}
        for _, db_url in SHARDS:
            with psycopg.connect(db_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT r.name, COUNT(*) AS vote_count
                        FROM votes v
                        JOIN restaurants r ON r.id = v.restaurant_id
                        WHERE v.group_id = %s AND v.round_id = %s
                        GROUP BY r.name;
                        """,
                        (group_id, round_id),
                    )
                    for name, cnt in cur.fetchall():
                        merged[name] = merged.get(name, 0) + cnt
        top = sorted(merged.items(), key=lambda x: x[1], reverse=True)[:10]
        response.headers["X-Read-Mode"] = "scatter-gather"
        return {
            "read_mode": "scatter-gather",
            "shards_queried": len(SHARDS),
            "results": [{"restaurant": n, "votes": c} for n, c in top],
        }

    shard_name, db_url = SHARDS[group_id % len(SHARDS)]
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.name, COUNT(*) AS vote_count
                FROM votes v
                JOIN restaurants r ON r.id = v.restaurant_id
                WHERE v.group_id = %s AND v.round_id = %s
                GROUP BY r.name
                ORDER BY vote_count DESC
                LIMIT 10;
                """,
                (group_id, round_id),
            )
            rows = cur.fetchall()
    response.headers["X-Read-Mode"] = "single-shard"
    response.headers["X-Shard"] = shard_name
    return {
        "read_mode": "single-shard",
        "shard": shard_name,
        "results": [{"restaurant": r[0], "votes": r[1]} for r in rows],
    }


@app.get("/shard-stats")
def shard_stats():
    stats = []
    for shard_name, db_url in SHARDS:
        with psycopg.connect(db_url) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM votes;")
                total = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM votes WHERE group_id = %s;", (HOT_GROUP_ID,))
                hot_count = cur.fetchone()[0]
        stats.append({"shard": shard_name, "total_votes": total, "hot_group_votes": hot_count})
    return {"shard_mode": SHARD_MODE, "shards": stats}
