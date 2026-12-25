import random
from locust import HttpUser, task, between


class ResultsPoller(HttpUser):
    wait_time = between(0.05, 0.2)

    @task(20)
    def poll_hot_results(self):
        # 10 active lunch groups being polled constantly by watchers
        g = random.randint(1, 10)
        self.client.get(f"/results/{g}/{g}", name="/results/{hot_group}")

    @task(1)
    def cast_vote(self):
        g = random.randint(1, 10)
        self.client.post("/votes", json={
            "user_id": random.randint(1, 100000),
            "group_id": g,
            "round_id": g,
            "restaurant_id": random.randint(1, 50),
        })
