CREATE TABLE IF NOT EXISTS restaurants (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  cuisine TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS groups (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rounds (
  id SERIAL PRIMARY KEY,
  group_id INT NOT NULL REFERENCES groups(id),
  status TEXT NOT NULL DEFAULT 'open'
);
CREATE TABLE IF NOT EXISTS votes (
  id BIGSERIAL PRIMARY KEY,
  user_id INT NOT NULL,
  group_id INT NOT NULL,
  round_id INT NOT NULL,
  restaurant_id INT NOT NULL REFERENCES restaurants(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO restaurants (name, cuisine)
SELECT 'Restaurant ' || i, (ARRAY['South Indian','North Indian','Chinese','Italian','Cafe'])[1 + (i % 5)]
FROM generate_series(1, 50) AS s(i);

INSERT INTO groups (name)
SELECT 'Group ' || i FROM generate_series(1, 1000) AS s(i);

INSERT INTO rounds (group_id, status)
SELECT i, 'open' FROM generate_series(1, 1000) AS s(i);

INSERT INTO votes (user_id, group_id, round_id, restaurant_id)
SELECT
  1 + (random() * 100000)::int,
  1 + (i % 1000),
  1 + (i % 1000),
  1 + (random() * 49)::int
FROM generate_series(1, 1000000) AS s(i);
