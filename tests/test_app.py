import os
import sys

# Указываем Python папку expense_tracker (на уровень выше папки tests)
PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

import tempfile
import unittest
from datetime import date, timedelta

import database
from app import app, calculate_stats


class ExpenseTrackerTestCase(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp()
        database.DB_NAME = self.db_path
        database.create_tables()

        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()

    def tearDown(self):
        os.close(self.db_fd)
        os.unlink(self.db_path)

    def register_and_login(self, username="testuser", password="password123"):
        return self.client.post(
            "/register",
            data={"username": username, "password": password},
            follow_redirects=True,
        )

    def test_01_redirect_anonymous_user(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_02_register_and_logout(self):
        response = self.register_and_login("student", "123456")
        self.assertEqual(response.status_code, 200)
        self.assertIn("student", response.get_data(as_text=True))

        logout_resp = self.client.post("/logout", follow_redirects=True)
        self.assertEqual(logout_resp.status_code, 200)
        self.assertIn("Вход в аккаунт", logout_resp.get_data(as_text=True))

    def test_03_add_and_delete_expense(self):
        self.register_and_login()
        today_str = date.today().isoformat()

        response = self.client.post(
            "/",
            data={"title": "Такси", "amount": "500", "created_at": today_str},
            follow_redirects=True,
        )
        html = response.get_data(as_text=True)
        self.assertIn("Такси", html)
        self.assertIn("500", html)

        conn = database.get_connection()
        expense = conn.execute("SELECT id FROM expenses WHERE title = ?", ("Такси",)).fetchone()
        conn.close()
        self.assertIsNotNone(expense)

        del_resp = self.client.post(f"/delete/{expense['id']}", follow_redirects=True)
        self.assertIn("Расходов пока нет", del_resp.get_data(as_text=True))

    def test_04_analytics_calculations(self):
        today = date.today()
        mock_expenses = [
            {"amount": 1000, "created_at": today.isoformat()},
            {"amount": 2000, "created_at": (today - timedelta(days=3)).isoformat()},
            {"amount": 6000, "created_at": (today - timedelta(days=15)).isoformat()},
            {"amount": 11000, "created_at": (today - timedelta(days=100)).isoformat()},
        ]

        stats = calculate_stats(mock_expenses)

        self.assertEqual(stats["week_total"], 3000)
        self.assertEqual(stats["week_avg"], 1500)
        self.assertEqual(stats["month_total"], 9000)
        self.assertEqual(stats["month_avg"], 3000)
        self.assertEqual(stats["year_total"], 20000)
        self.assertEqual(stats["year_avg"], 5000)

    def test_05_user_data_isolation(self):
        today_str = date.today().isoformat()

        self.register_and_login("user1", "pass123")
        self.client.post("/", data={"title": "Секретная покупка", "amount": "9999", "created_at": today_str})
        self.client.post("/logout")

        self.register_and_login("user2", "pass123")
        response = self.client.get("/")
        self.assertNotIn("Секретная покупка", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
