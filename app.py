from fastapi import FastAPI
from pydantic import BaseModel
import psycopg

DB_URL = "postgresql://lunchuser:lunchpass@127.0.0.1:5432/lunchroulette"
app = FastAPI()

class VoteIn(BaseModel):
    user_id: int
    group_id: int
    round_id: int
    restaurant_id: int

@app.get("/health")
def health():
    return {"status": "ok"}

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
    return {"vote_id": vote_id}

@app.get("/results/{group_id}/{round_id}")
def get_results(group_id: int, round_id: int):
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
    return [{"restaurant": r[0], "votes": r[1]} for r in rows]
