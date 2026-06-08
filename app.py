from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
import os, json
import pandas as pd

app = Flask(__name__)
app.secret_key = "agro_portal_2026_fixed"

# Шляхи до файлів
USERS_FILE = "ферма.xlsx"
FIELDS_FILE = "fields.json"
PENDING_FILE = "pending_fields.json"


# Функція ініціалізації бази даних
def init_db():
    if not os.path.exists(USERS_FILE):
        df = pd.DataFrame(columns=["Username", "Email", "Password", "Role", "Phone"])
        # Додамо адміна за замовчуванням
        admin = pd.DataFrame([["admin", "admin@farm.com", "admin123", "admin", "000"]],
                             columns=["Username", "Email", "Password", "Role", "Phone"])
        df = pd.concat([df, admin], ignore_index=True)
        df.to_excel(USERS_FILE, index=False)

    if not os.path.exists(FIELDS_FILE):
        with open(FIELDS_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)

    if not os.path.exists(PENDING_FILE):
        with open(PENDING_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)


init_db()


def load_json(filename):
    with open(filename, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_user_phone(username):
    """Отримати номер телефону користувача з Excel"""
    try:
        df = pd.read_excel(USERS_FILE)
        user = df[df["Username"] == username]
        if not user.empty and "Phone" in user.columns:
            return str(user.iloc[0]["Phone"]) if pd.notna(user.iloc[0]["Phone"]) else ""
    except:
        pass
    return ""


# --- МАРШРУТИ ---

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form.get("username")
        p = request.form.get("password")
        df = pd.read_excel(USERS_FILE)
        user = df[(df["Username"] == u) & (df["Password"] == str(p))]
        if not user.empty:
            session["username"] = u
            session["role"] = user.iloc[0]["Role"]
            if session["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            elif session["role"] == "farmer":
                return redirect(url_for("farmer_account", username=u))
            else:
                return redirect(url_for("user_dashboard", username=u))
        flash("Невірний логін або пароль", "error")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        u = request.form.get("username")
        e = request.form.get("email")
        p = request.form.get("password")
        phone = request.form.get("phone", "")
        role = request.form.get("role", "user")

        df = pd.read_excel(USERS_FILE)
        if u in df["Username"].values:
            flash("Користувач вже існує", "error")
        else:
            new_user = pd.DataFrame([[u, e, p, role, phone]],
                                    columns=["Username", "Email", "Password", "Role", "Phone"])
            df = pd.concat([df, new_user], ignore_index=True)
            df.to_excel(USERS_FILE, index=False)
            flash("Реєстрація успішна!", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/farmer_account/<username>")
def farmer_account(username):
    if "username" not in session or session["username"] != username:
        flash("Будь ласка, увійдіть в систему", "error")
        return redirect(url_for("login"))

    phone = get_user_phone(username)
    return render_template("farmer_account.html", username=username, phone=phone)


@app.route("/user_dashboard/<username>")
def user_dashboard(username):
    return render_template("user_dashboard.html", username=username)


@app.route("/admin_dashboard")
def admin_dashboard():
    if "username" not in session or session.get("role") != "admin":
        return redirect(url_for("login"))
    pending = load_json(PENDING_FILE)
    return render_template("admin_dashboard.html", username=session.get("username"), pending_count=len(pending))


@app.route("/admin/review")
def admin_review():
    if "username" not in session or session.get("role") != "admin":
        return redirect(url_for("login"))
    pending = load_json(PENDING_FILE)
    return render_template("admin_panel.html", applications=pending)


@app.route("/admin/map")
def admin_map():
    if "username" not in session or session.get("role") != "admin":
        return redirect(url_for("login"))
    fields = load_json(FIELDS_FILE)
    return render_template("admin_map.html", all_fields=fields)


@app.route("/admin/approve/<int:app_id>", methods=["POST"])
def admin_approve(app_id):
    if "username" not in session or session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 403

    pending = load_json(PENDING_FILE)
    fields = load_json(FIELDS_FILE)

    for app in pending:
        if app.get("id") == app_id:
            farmer = app["farmer"]
            if farmer not in fields:
                fields[farmer] = []

            # Додаємо поле до схвалених
            field_data = {
                "id": app_id,
                "crop": app["crop"],
                "sow_date": app["sow_date"],
                "fertilizer": app["fertilizer"],
                "path": app["path"],
                "area": app["area"],
                "phone": app.get("phone", "")
            }
            fields[farmer].append(field_data)

            # Видаляємо з pending
            pending = [a for a in pending if a.get("id") != app_id]

            save_json(FIELDS_FILE, fields)
            save_json(PENDING_FILE, pending)
            break

    return jsonify({"success": True})


@app.route("/admin/reject/<int:app_id>", methods=["POST"])
def admin_reject(app_id):
    if "username" not in session or session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 403

    pending = load_json(PENDING_FILE)
    pending = [a for a in pending if a.get("id") != app_id]
    save_json(PENDING_FILE, pending)

    return jsonify({"success": True})


@app.route("/admin/delete_field", methods=["POST"])
def admin_delete_field():
    if "username" not in session or session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 403

    data = request.json
    farmer = data.get("farmer")
    field_id = data.get("id")

    print(f"Спроба видалення: фермер={farmer}, ID={field_id}")  # Для логування

    fields = load_json(FIELDS_FILE)

    if farmer in fields and isinstance(fields[farmer], list):
        original_count = len(fields[farmer])
        # Фільтруємо поля, залишаючи всі крім того, що збігається за ID
        fields[farmer] = [f for f in fields[farmer] if str(f.get("id")) != str(field_id)]
        new_count = len(fields[farmer])

        print(f"До видалення: {original_count}, після: {new_count}")  # Для логування

        if original_count > new_count:  # Якщо щось видалилося
            save_json(FIELDS_FILE, fields)
            return jsonify({"success": True, "message": "Поле видалено"})
        else:
            return jsonify({"error": "Поле не знайдено"}), 404

    return jsonify({"error": "Фермера не знайдено"}), 404


@app.route("/submit_application", methods=["POST"])
def submit_application():
    if "username" not in session:
        return jsonify({"error": "Not logged in"}), 401

    data = request.json
    pending = load_json(PENDING_FILE)

    # Генеруємо унікальний ID
    new_id = 1
    if pending:
        new_id = max([a.get("id", 0) for a in pending]) + 1

    data["id"] = new_id
    data["phone"] = data.get("phone", "")

    pending.append(data)
    save_json(PENDING_FILE, pending)

    return jsonify({"success": True})


@app.route("/get_fields/<username>")
def get_fields(username):
    fields = load_json(FIELDS_FILE)
    return jsonify(fields.get(username, []))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(debug=True)