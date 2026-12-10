import os, sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, g, flash
from werkzeug.security import generate_password_hash, check_password_hash
import stripe
from analysis import analyze

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-change-me")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB uploads
DB = os.environ.get("DB_PATH", "app.db")
FREE_LIMIT = 3  # analyses per month on the free plan

stripe.api_key = os.environ.get("STRIPE_SECRET_KEY")
PRICE_ID = os.environ.get("STRIPE_PRICE_ID")
WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET")


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()


def init_db():
    with sqlite3.connect(DB) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE,
            pw TEXT, plan TEXT DEFAULT 'free');
        CREATE TABLE IF NOT EXISTS analyses(id INTEGER PRIMARY KEY, user_id INTEGER, created TEXT);
        """)


def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    return db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def used_this_month(uid):
    month = datetime.utcnow().strftime("%Y-%m")
    return db().execute("SELECT COUNT(*) FROM analyses WHERE user_id=? AND created LIKE ?",
                        (uid, month + "%")).fetchone()[0]


@app.route("/")
def index():
    return render_template("index.html", user=current_user())


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email, pw = request.form["email"].strip().lower(), request.form["password"]
        if len(pw) < 8:
            flash("Password must be at least 8 characters.")
        else:
            try:
                db().execute("INSERT INTO users(email,pw) VALUES(?,?)", (email, generate_password_hash(pw)))
                db().commit()
                session["uid"] = db().execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()["id"]
                return redirect(url_for("dashboard"))
            except sqlite3.IntegrityError:
                flash("That email is already registered.")
    return render_template("auth.html", title="Sign up", user=None)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE email=?", (request.form["email"].strip().lower(),)).fetchone()
        if u and check_password_hash(u["pw"], request.form["password"]):
            session["uid"] = u["id"]
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.")
    return render_template("auth.html", title="Log in", user=None)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    used = used_this_month(user["id"])
    paid = user["plan"] == "pro"
    if request.method == "POST":
        if not paid and used >= FREE_LIMIT:
            flash("Free limit reached. Upgrade to Pro for unlimited analyses.")
            return redirect(url_for("pricing"))
        try:
            fs = float(request.form["fs"])
            metrics, plot, col = analyze(request.files["file"], fs)
        except Exception as e:
            flash(f"Could not analyze file: {e}")
            return redirect(url_for("dashboard"))
        db().execute("INSERT INTO analyses(user_id, created) VALUES(?,?)",
                     (user["id"], datetime.utcnow().isoformat()))
        db().commit()
        return render_template("result.html", user=user, metrics=metrics, plot=plot, col=col)
    return render_template("dashboard.html", user=user, used=used, limit=FREE_LIMIT, paid=paid)


@app.route("/pricing")
def pricing():
    return render_template("pricing.html", user=current_user(), stripe_ready=bool(stripe.api_key and PRICE_ID))


@app.route("/checkout", methods=["POST"])
def checkout():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    s = stripe.checkout.Session.create(
        mode="subscription",
        line_items=[{"price": PRICE_ID, "quantity": 1}],
        client_reference_id=str(user["id"]),
        customer_email=user["email"],
        success_url=url_for("dashboard", _external=True),
        cancel_url=url_for("pricing", _external=True),
    )
    return redirect(s.url, code=303)


@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        event = stripe.Webhook.construct_event(request.data, request.headers.get("Stripe-Signature"), WEBHOOK_SECRET)
    except Exception:
        return "bad signature", 400
    if event["type"] == "checkout.session.completed":
        uid = event["data"]["object"].get("client_reference_id")
        if uid:
            db().execute("UPDATE users SET plan='pro' WHERE id=?", (uid,))
            db().commit()
    return "", 200


@app.route("/disclaimer")
def disclaimer():
    return render_template("disclaimer.html", user=current_user())


init_db()
if __name__ == "__main__":
    app.run(port=5001, debug=False)