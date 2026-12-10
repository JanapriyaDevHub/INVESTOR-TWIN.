import time
import json
import requests
import os
import re
import sqlite3
from functools import wraps
from datetime import datetime, timezone

from flask import (
    Flask, render_template, request, jsonify,
    redirect, url_for, session, g
)
from werkzeug.security import (
    generate_password_hash, check_password_hash
)

from config import Config


app = Flask(__name__)
app.config.from_object(Config)

DATABASE = str(Config.DATABASE)


# --------------------------------
# DATABASE CONNECTION
# --------------------------------

def get_db():
    if "db" not in g:
        os.makedirs(os.path.dirname(DATABASE), exist_ok=True)
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")

    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)

    if db is not None:
        db.close()


def initialize_database():
    os.makedirs(os.path.dirname(DATABASE), exist_ok=True)

    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")

    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS investor_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            experience TEXT DEFAULT 'beginner',
            risk_tolerance TEXT DEFAULT 'moderate',
            investment_horizon TEXT DEFAULT 'medium',
            preferred_sectors TEXT DEFAULT '',
            FOREIGN KEY(user_id) REFERENCES users(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS research_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            company_name TEXT NOT NULL,
            stock_symbol TEXT NOT NULL,
            analysis_status TEXT DEFAULT 'pending',
            report_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS watchlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            stock_symbol TEXT NOT NULL,
            company_name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, stock_symbol),
            FOREIGN KEY(user_id) REFERENCES users(id)
                ON DELETE CASCADE
        );
    """)

    db.commit()
    db.close()

initialize_database()
# --------------------------------
# AUTHENTICATION HELPERS
# --------------------------------

def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({
                    "success": False,
                    "message": "Please log in first."
                }), 401

            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


def validate_email(email):
    return bool(re.fullmatch(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        email
    ))


def current_user():
    return get_db().execute(
        "SELECT id, name, email FROM users WHERE id = ?",
        (session["user_id"],)
    ).fetchone()


# --------------------------------
# GENERAL PAGES
# --------------------------------

@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return render_template("index.html")


@app.route("/signup")
def signup():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return render_template("signup.html")


@app.route("/login")
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@app.route("/profile")
@login_required
def profile():
    return render_template("profile.html")


@app.route("/research")
@login_required
def research():
    return render_template("research.html")


@app.route("/market-court")
@login_required
def market_court():
    return render_template("market_court.html")


@app.route("/evidence-vault")
@login_required
def evidence_vault():
    return render_template("evidence_vault.html")


@app.route("/shadow-signal")
@login_required
def shadow_signal():
    return render_template("shadow_signal.html")


@app.route("/report")
@login_required
def report():
    return render_template("report.html")


@app.route("/what-if")
@login_required
def what_if():
    return render_template("what_if.html")


@app.route("/portfolio")
@login_required
def portfolio():
    return render_template("portfolio.html")


@app.route("/history")
@login_required
def history():
    return render_template("history.html")


@app.route("/settings")
@login_required
def settings():
    return render_template("settings.html")


# --------------------------------
# SIGNUP API
# --------------------------------

@app.route("/api/signup", methods=["POST"])
def api_signup():
    data = request.get_json(silent=True) or {}

    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not name or len(name) > 100:
        return jsonify({
            "success": False,
            "message": "Enter a valid name."
        }), 400

    if not validate_email(email) or len(email) > 254:
        return jsonify({
            "success": False,
            "message": "Enter a valid email address."
        }), 400

    if len(password) < 8 or len(password) > 128:
        return jsonify({
            "success": False,
            "message": "Password must contain 8 to 128 characters."
        }), 400

    db = get_db()

    try:
        password_hash = generate_password_hash(password)

        cursor = db.execute("""
            INSERT INTO users (name, email, password_hash)
            VALUES (?, ?, ?)
        """, (name, email, password_hash))

        user_id = cursor.lastrowid

        db.execute("""
            INSERT INTO investor_profiles (user_id)
            VALUES (?)
        """, (user_id,))

        db.commit()

        session.clear()
        session["user_id"] = user_id

        return jsonify({
            "success": True,
            "message": "Account created successfully.",
            "redirect": url_for("profile")
        }), 201

    except sqlite3.IntegrityError:
        db.rollback()

        return jsonify({
            "success": False,
            "message": "This email is already registered."
        }), 409


# --------------------------------
# LOGIN API
# --------------------------------

@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    user = get_db().execute("""
        SELECT * FROM users WHERE email = ?
    """, (email,)).fetchone()

    if not user or not check_password_hash(
        user["password_hash"], password
    ):
        return jsonify({
            "success": False,
            "message": "Invalid email or password."
        }), 401

    session.clear()
    session["user_id"] = user["id"]

    return jsonify({
        "success": True,
        "message": "Login successful.",
        "redirect": url_for("dashboard")
    })


# --------------------------------
# LOGOUT
# --------------------------------

@app.route("/api/logout", methods=["POST"])
@login_required
def api_logout():
    session.clear()

    return jsonify({
        "success": True,
        "message": "Logged out successfully.",
        "redirect": url_for("home")
    })


# --------------------------------
# CURRENT USER
# --------------------------------

@app.route("/api/me")
@login_required
def api_me():
    user = current_user()

    if not user:
        session.clear()

        return jsonify({
            "success": False,
            "message": "User not found."
        }), 404

    return jsonify({
        "success": True,
        "user": dict(user)
    })


# --------------------------------
# INVESTOR PROFILE
# --------------------------------

@app.route("/api/profile", methods=["GET", "POST"])
@login_required
def api_profile():
    db = get_db()
    user_id = session["user_id"]

    if request.method == "GET":
        profile_data = db.execute("""
            SELECT experience, risk_tolerance,
                   investment_horizon, preferred_sectors
            FROM investor_profiles
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        return jsonify({
            "success": True,
            "profile": dict(profile_data) if profile_data else {}
        })

    data = request.get_json(silent=True) or {}

    experience = data.get("experience", "beginner")
    risk = data.get("risk_tolerance", "moderate")
    horizon = data.get("investment_horizon", "medium")
    sectors = data.get("preferred_sectors", "")

    if experience not in ["beginner", "intermediate", "experienced"]:
        return jsonify({
            "success": False,
            "message": "Invalid experience level."
        }), 400

    if risk not in ["low", "moderate", "high"]:
        return jsonify({
            "success": False,
            "message": "Invalid risk tolerance."
        }), 400

    if horizon not in ["short", "medium", "long"]:
        return jsonify({
            "success": False,
            "message": "Invalid investment horizon."
        }), 400

    if not isinstance(sectors, (str, list)):
        return jsonify({
            "success": False,
            "message": "Invalid preferred sectors."
        }), 400

    if isinstance(sectors, list):
        if len(sectors) > 20 or not all(
            isinstance(item, str) for item in sectors
        ):
            return jsonify({
                "success": False,
                "message": "Invalid preferred sectors."
            }), 400

        sectors = ",".join(
            item.strip()[:50] for item in sectors
        )

    sectors = sectors[:1000]

    db.execute("""
        UPDATE investor_profiles
        SET experience = ?,
            risk_tolerance = ?,
            investment_horizon = ?,
            preferred_sectors = ?
        WHERE user_id = ?
    """, (experience, risk, horizon, sectors, user_id))

    db.commit()

    return jsonify({
        "success": True,
        "message": "Investor profile saved."
    })


# --------------------------------
# WATCHLIST
# --------------------------------

@app.route("/api/watchlist", methods=["GET", "POST"])
@login_required
def api_watchlist():
    db = get_db()
    user_id = session["user_id"]

    if request.method == "GET":
        items = db.execute("""
            SELECT id, stock_symbol, company_name, created_at
            FROM watchlist
            WHERE user_id = ?
            ORDER BY created_at DESC
        """, (user_id,)).fetchall()

        return jsonify({
            "success": True,
            "watchlist": [dict(item) for item in items]
        })

    data = request.get_json(silent=True) or {}

    symbol = str(data.get("stock_symbol", "")).strip().upper()
    company = str(data.get("company_name", "")).strip()

    if not re.fullmatch(r"[A-Z0-9.&-]{1,20}", symbol):
        return jsonify({
            "success": False,
            "message": "Invalid stock symbol."
        }), 400

    if not company or len(company) > 150:
        return jsonify({
            "success": False,
            "message": "Enter a valid company name."
        }), 400

    try:
        db.execute("""
            INSERT INTO watchlist
                (user_id, stock_symbol, company_name)
            VALUES (?, ?, ?)
        """, (user_id, symbol, company))

        db.commit()

        return jsonify({
            "success": True,
            "message": "Stock added to watchlist."
        }), 201

    except sqlite3.IntegrityError:
        return jsonify({
            "success": False,
            "message": "This stock is already in your watchlist."
        }), 409


@app.route("/api/watchlist/<int:item_id>", methods=["DELETE"])
@login_required
def delete_watchlist_item(item_id):
    db = get_db()

    cursor = db.execute("""
        DELETE FROM watchlist
        WHERE id = ? AND user_id = ?
    """, (item_id, session["user_id"]))

    db.commit()

    if cursor.rowcount == 0:
        return jsonify({
            "success": False,
            "message": "Watchlist item not found."
        }), 404

    return jsonify({
        "success": True,
        "message": "Stock removed from watchlist."
    })


# --------------------------------
# RESEARCH HISTORY
# --------------------------------

@app.route("/api/history", methods=["GET"])
@login_required
def api_history():
    items = get_db().execute("""
        SELECT id, company_name, stock_symbol,
               analysis_status, created_at
        FROM research_history
        WHERE user_id = ?
        ORDER BY created_at DESC
    """, (session["user_id"],)).fetchall()

    return jsonify({
        "success": True,
        "history": [dict(item) for item in items]
    })


@app.route("/api/history", methods=["POST"])
@login_required
def save_research_history():
    data = request.get_json(silent=True) or {}

    company = str(data.get("company_name", "")).strip()
    symbol = str(data.get("stock_symbol", "")).strip().upper()

    if not company or len(company) > 150:
        return jsonify({
            "success": False,
            "message": "Invalid company name."
        }), 400

    if not re.fullmatch(r"[A-Z0-9.&-]{1,20}", symbol):
        return jsonify({
            "success": False,
            "message": "Invalid stock symbol."
        }), 400

    db = get_db()

    cursor = db.execute("""
        INSERT INTO research_history
            (user_id, company_name, stock_symbol)
        VALUES (?, ?, ?)
    """, (session["user_id"], company, symbol))

    db.commit()

    return jsonify({
        "success": True,
        "research_id": cursor.lastrowid,
        "message": "Research session created."
    }), 201


# --------------------------------
# GEMINI AI - MARKET COURT ANALYSIS
# --------------------------------

@app.route("/api/analyze", methods=["POST"])
@login_required
def api_analyze():

    if not app.config.get("GEMINI_API_KEY"):
        return jsonify({
            "success": False,
            "message": "Gemini API key is not configured."
        }), 500

    data = request.get_json(silent=True) or {}

    try:
        research_id = int(data.get("research_id", 0))
    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "message": "Invalid research ID."
        }), 400

    if research_id <= 0:
        return jsonify({
            "success": False,
            "message": "Research ID is required."
        }), 400

    db = get_db()
    user_id = session["user_id"]

    research = db.execute("""
        SELECT id, company_name, stock_symbol
        FROM research_history
        WHERE id = ? AND user_id = ?
    """, (research_id, user_id)).fetchone()

    if not research:
        return jsonify({
            "success": False,
            "message": "Research session not found."
        }), 404

    profile = db.execute("""
        SELECT experience, risk_tolerance,
               investment_horizon, preferred_sectors
        FROM investor_profiles
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    company = research["company_name"]
    symbol = research["stock_symbol"]

    profile_info = dict(profile) if profile else {}

    prompt = f"""
You are the AI research panel of INVESTOR TWIN.

Company: {company}
Stock Symbol: {symbol}

Investor profile:
{json.dumps(profile_info)}

Create a structured educational research discussion with
four independent roles:

1. BULL AGENT:
Present potential positive factors and possible growth drivers.

2. BEAR AGENT:
Present risks, uncertainties and possible negative factors.

3. EVIDENCE AGENT:
Identify what information must be verified.
Never invent statistics, financial figures, news, sources or citations.

4. JUDGE AGENT:
Compare both arguments and provide a balanced conclusion.

IMPORTANT RULES:
- Do not claim to have accessed live stock prices or live news.
- Clearly distinguish verified facts, general knowledge and assumptions.
- If information is unavailable, say "Not verified".
- Do not invent probabilities or price targets.
- Do not recommend buying or selling.
- This is educational research, not financial advice.
- Mention that independent source verification is required.

Return clear, detailed sections using these exact headings:
BULL AGENT
BEAR AGENT
EVIDENCE AGENT
JUDGE AGENT
FINAL VERDICT
LIMITATIONS
"""

    
    try:
        api_url = (
            "https://generativelanguage.googleapis.com/"
            "v1beta/interactions"
        )

        for attempt in range(3):
            response = requests.post(
                api_url,
                headers={
                    "x-goog-api-key": app.config["GEMINI_API_KEY"],
                    "Content-Type": "application/json"
                },
                json={
                    "model": "gemini-3.8-flash",
                    "input": prompt,
                    "store": False
                },
                timeout=90
            )

            if response.status_code not in (429, 500, 502, 503, 504):
                break

            if attempt < 2:
                time.sleep(2 ** (attempt + 1))
                if not response.ok:
                    app.logger.error(
                        "Gemini API error: HTTP %s", response.status_code
                    )
                    app.logger.error("Gemini details: %s", response.text[:1000])
                    return jsonify({
                        "success": False,
                        "message": "Gemini could not complete the analysis."
                        }), 502

        result = response.json()

        analysis_text = "\n\n".join(
            part.get("text", "")
            for step in result.get("steps", [])
            if step.get("type") == "model_output"
            for part in step.get("content", [])
            if part.get("type") == "text"
        ).strip()

        if not analysis_text:
            return jsonify({
                "success": False,
                "message": "Gemini returned an empty analysis."
            }), 502

        report = {
            "company_name": company,
            "stock_symbol": symbol,
            "analysis_text": analysis_text,
            "model": "gemini-3.8-flash",
            "live_data_connected": False
        }

        db.execute("""
            UPDATE research_history
            SET analysis_status = ?,
                report_json = ?
            WHERE id = ? AND user_id = ?
        """, (
            "completed",
            json.dumps(report),
            research_id,
            user_id
        ))

        db.commit()

        return jsonify({
            "success": True,
            "research_id": research_id,
            "report": report
        })

    except requests.RequestException:
        app.logger.exception("Gemini connection failed")

        return jsonify({
            "success": False,
            "message": "Could not connect to Gemini. Please try again."
        }), 502

# --------------------------------
# HEALTH CHECK
# --------------------------------

@app.route("/health")
def health():
    return jsonify({
        "success": True,
        "project": "INVESTOR TWIN",
        "message": "Backend is running."
    })


# --------------------------------
# ERROR HANDLERS
# --------------------------------

@app.errorhandler(404)
def not_found(error):
    if request.path.startswith("/api/"):
        return jsonify({
            "success": False,
            "message": "API endpoint not found."
        }), 404

    return "Page not found.", 404


@app.errorhandler(413)
def file_too_large(error):
    return jsonify({
        "success": False,
        "message": "Uploaded content is too large."
    }), 413


@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        "success": False,
        "message": "An internal server error occurred."
    }), 500


# --------------------------------
# START APPLICATION
# --------------------------------

if __name__ == "__main__":
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "Set SECRET_KEY in your .env file before starting."
        )

    initialize_database()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
