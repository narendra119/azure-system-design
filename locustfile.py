import random
from locust import HttpUser, task, between

class LunchUser(HttpUser):
    wait_time = between(0.1, 0.5)

    @task(5)
    def view_results(self):
        g = random.randint(1, 1000)
        self.client.get(f"/results/{g}/{g}", name="/results/{group}/{round}")

    @task(2)
    def list_restaurants(self):
        self.client.get("/restaurants")

    @task(1)
    def cast_vote(self):
        g = random.randint(1, 1000)
        self.client.post("/votes", json={
            "user_id": random.randint(1, 100000),
            "group_id": g,
            "round_id": g,
            "restaurant_id": random.randint(1, 50),
        })
