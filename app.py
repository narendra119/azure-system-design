import os
import uuid
from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel
import psycopg
import redis

DB_URL = "postgresql://lunchuser:lunchpass@127.0.0.1:5432/lunchroulette"
SERVER_NAME = os.getenv("SERVER_NAME", "app-1")
USE_REDIS = os.getenv("USE_REDIS", "0") == "1"

app = FastAPI()

# In-memory sessions (breaks when requests bounce between servers)
LOCAL_SESSIONS: dict[str, str] = {}
# Shared Redis sessions (works across every stateless server)
REDIS_CLIENT = redis.Redis(host="127.0.0.1", port=6379, decode_responses=True)


class VoteIn(BaseModel):
    user_id: int
    group_id: int
    round_id: int
    restaurant_id: int


class LoginIn(BaseModel):
    username: str


@app.middleware("http")
async def add_server_header(request, call_next):
    response = await call_next(request)
    response.headers["X-Served-By"] = SERVER_NAME
    return response


@app.get("/health")
def health():
    return {"status": "ok", "server": SERVER_NAME}


@app.post("/login")
def login(body: LoginIn):
    token = str(uuid.uuid4())
    if USE_REDIS:
        REDIS_CLIENT.setex(f"session:{token}", 3600, body.username)
    else:
        LOCAL_SESSIONS[token] = body.username
    return {"token": token, "served_by": SERVER_NAME, "store": "redis" if USE_REDIS else "memory"}


@app.get("/me")
def me(x_session_token: str | None = Header(default=None)):
    if not x_session_token:
        raise HTTPException(status_code=401, detail="Missing X-Session-Token header")
    user = (
        REDIS_CLIENT.get(f"session:{x_session_token}")
        if USE_REDIS
        else LOCAL_SESSIONS.get(x_session_token)
    )
    if not user:
        raise HTTPException(
            status_code=401,
            detail=f"Session not found on {SERVER_NAME} (logged out!)",
        )
    return {"username": user, "served_by": SERVER_NAME, "store": "redis" if USE_REDIS else "memory"}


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
    return {"vote_id": vote_id, "served_by": SERVER_NAME}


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
