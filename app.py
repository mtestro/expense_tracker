import os
from datetime import date, timedelta
from flask import (
    Flask, render_template, request, redirect, url_for, flash
)
from flask_login import (
    LoginManager, UserMixin, login_user, login_required, logout_user, current_user
)
from werkzeug.security import (
    generate_password_hash, check_password_hash
)
from database import create_tables, get_connection

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "expense-tracker-secret-key")

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


class User(UserMixin):
    def __init__(self, user_id, username):
        self.id = user_id
        self.username = username


@login_manager.user_loader
def load_user(user_id):
    connection = get_connection()
    user = connection.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    connection.close()
    if user:
        return User(user["id"], user["username"])
    return None


def calculate_stats(expenses):
    today = date.today()
    week_ago = (today - timedelta(days=7)).isoformat()
    month_ago = (today - timedelta(days=30)).isoformat()
    year_ago = (today - timedelta(days=365)).isoformat()

    week_items = [e["amount"] for e in expenses if e["created_at"] >= week_ago]
    month_items = [e["amount"] for e in expenses if e["created_at"] >= month_ago]
    year_items = [e["amount"] for e in expenses if e["created_at"] >= year_ago]

    return {
        "week_total": sum(week_items),
        "week_avg": (sum(week_items) / len(week_items)) if week_items else 0,
        "month_total": sum(month_items),
        "month_avg": (sum(month_items) / len(month_items)) if month_items else 0,
        "year_total": sum(year_items),
        "year_avg": (sum(year_items) / len(year_items)) if year_items else 0,
    }


@app.route("/", methods=["GET", "POST"])
@login_required
def home():
    connection = get_connection()

    if request.method == "POST":
        title = request.form["title"].strip()
        amount_raw = request.form["amount"]
        created_at = request.form["created_at"]

        try:
            amount = float(amount_raw)
        except ValueError:
            amount = 0

        if not title or amount <= 0:
            flash("Введите корректное название и сумму больше 0.")
        else:
            connection.execute(
                """
                INSERT INTO expenses (user_id, title, amount, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (current_user.id, title, amount, created_at)
            )
            connection.commit()
            connection.close()
            return redirect(url_for("home"))

    expenses = connection.execute(
        """
        SELECT * FROM expenses
        WHERE user_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (current_user.id,)
    ).fetchall()
    connection.close()

    stats = calculate_stats(expenses)

    return render_template(
        "dashboard.html",
        username=current_user.username,
        expenses=expenses,
        stats=stats,
        today=date.today().isoformat()
    )


@app.route("/delete/<int:expense_id>", methods=["POST"])
@login_required
def delete_expense(expense_id):
    connection = get_connection()
    connection.execute(
        "DELETE FROM expenses WHERE id = ? AND user_id = ?",
        (expense_id, current_user.id)
    )
    connection.commit()
    connection.close()
    return redirect(url_for("home"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]

        if len(username) < 3 or len(username) > 30:
            flash("Логин должен содержать от 3 до 30 символов.")
            return redirect(url_for("register"))

        if len(password) < 6:
            flash("Пароль должен содержать минимум 6 символов.")
            return redirect(url_for("register"))

        connection = get_connection()
        existing_user = connection.execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        ).fetchone()

        if existing_user:
            connection.close()
            flash("Такой пользователь уже существует.")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)
        cursor = connection.execute(
            "INSERT INTO users (username, password) VALUES (?, ?)",
            (username, hashed_password)
        )
        connection.commit()
        user_id = cursor.lastrowid
        connection.close()

        login_user(User(user_id, username))
        return redirect(url_for("home"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]

        connection = get_connection()
        user = connection.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        connection.close()

        if user and check_password_hash(user["password"], password):
            login_user(User(user["id"], user["username"]))
            return redirect(url_for("home"))

        flash("Неверный логин или пароль.")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


if __name__ == "__main__":
    create_tables()
    app.run(port=5050, debug=False)


