import sqlite3
from datetime import datetime
from config import DB_PATH

def conn():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def init_db():
    c = conn()
    cur = c.cursor()

    # users: tg_id primary key, username, name, balance
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        tg_id INTEGER PRIMARY KEY,
        username TEXT,
        name TEXT,
        balance INTEGER DEFAULT 0,
        joined_at TEXT
    )""")

    # movies: id, code (unique), title, description, duration, price, date_added
    cur.execute("""
    CREATE TABLE IF NOT EXISTS movies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE,
        title TEXT,
        description TEXT,
        duration TEXT,
        price INTEGER DEFAULT 0,
        date_added TEXT
    )""")

    # payments: id, user_id, amount, screenshot_file_id, status (pending/approved/rejected), created_at
    cur.execute("""
    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount INTEGER,
        screenshot TEXT,
        status TEXT DEFAULT 'pending',
        created_at TEXT
    )""")

    # purchases: id, user_id, movie_id, price, created_at
    cur.execute("""
    CREATE TABLE IF NOT EXISTS purchases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        movie_id INTEGER,
        price INTEGER,
        created_at TEXT
    )""")

    # settings: key/value (for channel/group)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )""")

    c.commit()
    c.close()

# user helpers
def add_user(tg_id, username, name):
    c = conn()
    cur = c.cursor()
    cur.execute("INSERT OR IGNORE INTO users (tg_id, username, name, joined_at) VALUES (?, ?, ?, ?)",
                (tg_id, username, name, datetime.now().isoformat()))
    c.commit()
    c.close()

def get_user(tg_id):
    c = conn()
    cur = c.cursor()
    cur.execute("SELECT tg_id, username, name, balance FROM users WHERE tg_id=?", (tg_id,))
    r = cur.fetchone()
    c.close()
    return r

def update_balance(tg_id, amount):
    c = conn()
    cur = c.cursor()
    cur.execute("UPDATE users SET balance = balance + ? WHERE tg_id=?", (amount, tg_id))
    c.commit()
    c.close()

# movies
def add_movie(code, title, description, duration, price):
    c = conn()
    cur = c.cursor()
    cur.execute("INSERT OR REPLACE INTO movies (code, title, description, duration, price, date_added) VALUES (?, ?, ?, ?, ?, ?)",
                (code, title, description, duration, price, datetime.now().isoformat()))
    c.commit()
    c.close()

def get_movie_by_code(code):
    c = conn()
    cur = c.cursor()
    cur.execute("SELECT id, code, title, description, duration, price, date_added FROM movies WHERE code=?", (code,))
    r = cur.fetchone()
    c.close()
    return r

def list_movies():
    c = conn()
    cur = c.cursor()
    cur.execute("SELECT id, code, title, price FROM movies ORDER BY id DESC")
    r = cur.fetchall()
    c.close()
    return r

# payments
def create_payment(user_id, amount, screenshot_file_id):
    c = conn()
    cur = c.cursor()
    cur.execute("INSERT INTO payments (user_id, amount, screenshot, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
                (user_id, amount, screenshot_file_id, datetime.now().isoformat()))
    pid = cur.lastrowid
    c.commit()
    c.close()
    return pid

def list_pending_payments():
    c = conn()
    cur = c.cursor()
    cur.execute("SELECT id, user_id, amount, screenshot, created_at FROM payments WHERE status='pending'")
    r = cur.fetchall()
    c.close()
    return r

def set_payment_status(payment_id, status):
    c = conn()
    cur = c.cursor()
    cur.execute("UPDATE payments SET status=? WHERE id=?", (status, payment_id))
    c.commit()
    c.close()

def get_payment(payment_id):
    c = conn()
    cur = c.cursor()
    cur.execute("SELECT id, user_id, amount, screenshot, status FROM payments WHERE id=?", (payment_id,))
    r = cur.fetchone()
    c.close()
    return r

# purchases
def record_purchase(user_id, movie_id, price):
    c = conn()
    cur = c.cursor()
    cur.execute("INSERT INTO purchases (user_id, movie_id, price, created_at) VALUES (?, ?, ?, ?)",
                (user_id, movie_id, price, datetime.now().isoformat()))
    c.commit()
    c.close()

# settings
def set_setting(key, value):
    c = conn()
    cur = c.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    c.commit()
    c.close()

def get_setting(key):
    c = conn()
    cur = c.cursor()
    cur.execute("SELECT value FROM settings WHERE key=?", (key,))
    r = cur.fetchone()
    c.close()
    return r[0] if r else None

# stats
def users_count():
    c = conn()
    cur = c.cursor()
    cur.execute("SELECT COUNT(*) FROM users")
    r = cur.fetchone()[0]
    c.close()
    return r

def movies_count():
    c = conn()
    cur = c.cursor()
    cur.execute("SELECT COUNT(*) FROM movies")
    r = cur.fetchone()[0]
    c.close()
    return r
