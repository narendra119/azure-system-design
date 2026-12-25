import json
import os
from fastapi import FastAPI, Response
from pydantic import BaseModel
import psycopg
import redis

DB_URL = "postgresql://lunchuser:lunchpass@127.0.0.1:5432/lunchroulette"

# Modes: "off" | "no_invalidate" | "invalidate" | "ttl_only"
CACHE_MODE = os.getenv("CACHE_MODE", "off")
CACHE_TTL = int(os.getenv("CACHE_TTL", "60"))

app = FastAPI()
REDIS_CLIENT = redis.Redis(host="127.0.0.1", port=6379, decode_responses=True)


class VoteIn(BaseModel):
    user_id: int
    group_id: int
    round_id: int
    restaurant_id: int


def results_cache_key(group_id: int, round_id: int) -> str:
    return f"results:{group_id}:{round_id}"


@app.get("/health")
def health():
    return {"status": "ok", "cache_mode": CACHE_MODE, "cache_ttl": CACHE_TTL}


@app.get("/cache/stats")
def cache_stats():
    info = REDIS_CLIENT.info("stats")
    hits = info.get("keyspace_hits", 0)
    misses = info.get("keyspace_misses", 0)
    total = hits + misses
    ratio = round((hits / total) * 100, 2) if total else 0.0
    return {
        "cache_mode": CACHE_MODE,
        "cache_ttl": CACHE_TTL,
        "keyspace_hits": hits,
        "keyspace_misses": misses,
        "hit_ratio_pct": ratio,
    }


@app.get("/restaurants")
def list_restaurants():
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, cuisine FROM restaurants ORDER BY id;")
            rows = cur.fetchall()
    return [{"id": r[0], "name": r[1], "cuisine": r[2]} for r in rows]


@app.post("/votes")
def cast_vote(vote: VoteIn):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO votes (user_id, group_id, round_id, restaurant_id) VALUES (%s, %s, %s, %s) RETURNING id;",
                (vote.user_id, vote.group_id, vote.round_id, vote.restaurant_id),
            )
            vote_id = cur.fetchone()[0]

    invalidated = False
    if CACHE_MODE == "invalidate":
        REDIS_CLIENT.delete(results_cache_key(vote.group_id, vote.round_id))
        invalidated = True

    return {"vote_id": vote_id, "cache_invalidated": invalidated}


@app.get("/results/{group_id}/{round_id}")
def get_results(group_id: int, round_id: int, response: Response):
    key = results_cache_key(group_id, round_id)

    if CACHE_MODE != "off":
        cached = REDIS_CLIENT.get(key)
        if cached is not None:
            response.headers["X-Cache"] = "HIT"
            return json.loads(cached)

    with psycopg.connect(DB_URL) as conn:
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

    payload = [{"restaurant": r[0], "votes": r[1]} for r in rows]

    if CACHE_MODE != "off":
        ttl = 5 if CACHE_MODE == "ttl_only" else CACHE_TTL
        REDIS_CLIENT.setex(key, ttl, json.dumps(payload))
        response.headers["X-Cache"] = "MISS"
    else:
        response.headers["X-Cache"] = "BYPASS"

    return payload