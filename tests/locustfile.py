"""Locust performance and load test script for CivicPulse AI."""

from locust import HttpUser, between, task


class CivicPulseCitizenUser(HttpUser):
    wait_time = between(0.5, 2.0)

    @task(3)
    def health_check(self) -> None:
        self.client.get("/api/v1/health")

    @task(2)
    def list_departments_and_categories(self) -> None:
        self.client.get("/api/v1/departments")
        self.client.get("/api/v1/categories")

    @task(1)
    def gis_lookup(self) -> None:
        self.client.get("/api/v1/gis/lookup?lat=16.52&lon=80.62")
