import unittest
from fastapi.testclient import TestClient
from web.app import app


class TestDashboard(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_index_page(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Nocturne Control Center", response.text)
        self.assertIn("Katib Memory Registry", response.text)
        self.assertIn("Muezzin Context Engine", response.text)
        self.assertIn("Nocturne Core Manifold", response.text)

    def test_metrics_endpoint(self) -> None:
        response = self.client.get("/api/metrics")
        self.assertEqual(response.status_code, 200)
        self.assertIn("radial-progress", response.text)
        self.assertIn("Status:", response.text)
        self.assertIn("Sigma Step:", response.text)

    def test_toggle_shield_endpoint(self) -> None:
        # Toggle shield on
        response_toggle = self.client.post("/api/toggle-shield")
        self.assertEqual(response_toggle.status_code, 200)
        self.assertIn('hx-post="/api/toggle-shield"', response_toggle.text)
        self.assertIn("checked", response_toggle.text)

        # Verify toggle took effect in metrics endpoint (should force the warning banner)
        response_metrics = self.client.get("/api/metrics")
        self.assertIn("🚨 SHIELD PROTOCOL FORCED 🚨", response_metrics.text)

        # Toggle shield off again to restore default state
        response_toggle_off = self.client.post("/api/toggle-shield")
        self.assertEqual(response_toggle_off.status_code, 200)
        self.assertNotIn("checked", response_toggle_off.text)
        
        response_metrics_off = self.client.get("/api/metrics")
        self.assertNotIn("🚨 SHIELD PROTOCOL FORCED 🚨", response_metrics_off.text)


if __name__ == "__main__":
    unittest.main()
