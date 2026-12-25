import os
import time
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel
import psycopg

PRIMARY_DB_URL = os.getenv(
    "PRIMARY_DB_URL",
    "postgresql://lunchuser:lunchpass@127.0.0.1:5432/lunchroulette",
)
REPLICA_DB_URL = os.getenv(
    "REPLICA_DB_URL",
    "postgresql://lunchuser:lunchpass@127.0.0.1:5433/lunchroulette",
)
# Set RYW=1 to enable read-your-writes (pin recent writers to primary for RYW_SECONDS)
RYW_ENABLED = os.getenv("RYW", "0") == "1"
RYW_SECONDS = float(os.getenv("RYW_SECONDS", "5"))

app = FastAPI()
# Tracks the last write timestamp per user_id for read-your-writes routing
LAST_WRITE_BY_USER: dict[int, float] = {}


class VoteIn(BaseModel):
    user_id: int
    group_id: int
    round_id: int
    restaurant_id: int


def pick_read_db(user_id: int | None) -> tuple[str, str]:
    if RYW_ENABLED and user_id is not None:
        last_ts = LAST_WRITE_BY_USER.get(user_id)
        if last_ts is not None and (time.time() - last_ts) < RYW_SECONDS:
            return PRIMARY_DB_URL, "primary-ryw"
    return REPLICA_DB_URL, "replica"


@app.get("/health")
def health():
    return {
        "status": "ok",
        "primary": PRIMARY_DB_URL.split("@")[-1],
        "replica": REPLICA_DB_URL.split("@")[-1],
        "ryw_enabled": RYW_ENABLED,
    }


@app.post("/votes")
def cast_vote(vote: VoteIn, response: Response):
    with psycopg.connect(PRIMARY_DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO votes (user_id, group_id, round_id, restaurant_id) VALUES (%s, %s, %s, %s) RETURNING id;",
                (vote.user_id, vote.group_id, vote.round_id, vote.restaurant_id),
            )
            vote_id = cur.fetchone()[0]
    LAST_WRITE_BY_USER[vote.user_id] = time.time()
    response.headers["X-DB-Role"] = "primary"
    return {"vote_id": vote_id, "written_to": "primary"}


@app.get("/votes/{vote_id}")
def get_vote(vote_id: int, response: Response, user_id: int | None = None):
    db_url, role = pick_read_db(user_id)
    response.headers["X-DB-Role"] = role
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, user_id, group_id, round_id, restaurant_id FROM votes WHERE id = %s;",
                (vote_id,),
            )
            row = cur.fetchone()
    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"Vote {vote_id} not found on {role} (replication lag!)",
        )
    return {
        "vote_id": row[0],
        "user_id": row[1],
        "group_id": row[2],
        "round_id": row[3],
        "restaurant_id": row[4],
        "read_from": role,
    }


@app.get("/results/{group_id}/{round_id}")
def get_results(group_id: int, round_id: int, response: Response, user_id: int | None = None):
    db_url, role = pick_read_db(user_id)
    response.headers["X-DB-Role"] = role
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
    return {"read_from": role, "results": [{"restaurant": r[0], "votes": r[1]} for r in rows]}
