from locust import HttpUser, task, between


class Visitor(HttpUser):
    wait_time = between(1, 2)

    @task
    def find_flights(self):
        self.client.get("/", name="home")
        self.client.post("/reserve.php", data={"fromPort": "Paris", "toPort": "London"}, name="find flights")
