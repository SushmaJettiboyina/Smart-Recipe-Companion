import sqlite3

DB_NAME = "users.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    
    # Users table
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE,
        password TEXT
    )''')

    # Ratings table
    c.execute('''CREATE TABLE IF NOT EXISTS ratings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        recipe_title TEXT,
        rating INTEGER,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )''')

    # Favourites table
    c.execute('''CREATE TABLE IF NOT EXISTS favourites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        recipe_text TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )''')

    conn.commit()
    conn.close()

def add_user(email, password):
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("INSERT INTO users (email, password) VALUES (?, ?)", (email, password))
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        return False

def get_user(email):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE email = ?", (email,))
    user = c.fetchone()
    conn.close()
    return user

def get_all_users():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT email FROM users")
    users = [row[0] for row in c.fetchall()]
    conn.close()
    return users

def add_recipe(recipe_text):  # optional if you're storing recipes separately
    pass

def rate_recipe(user_id, recipe_title, rating):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("INSERT INTO ratings (user_id, recipe_title, rating) VALUES (?, ?, ?)",
              (user_id, recipe_title, rating))
    conn.commit()
    conn.close()

def get_ratings_for_recipe(recipe_title):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT rating FROM ratings WHERE recipe_title = ?", (recipe_title,))
    ratings = [row[0] for row in c.fetchall()]
    conn.close()
    return ratings

# ------------------ Favourites ------------------
def add_favourite(user_id, recipe_text):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("INSERT INTO favourites (user_id, recipe_text) VALUES (?, ?)", (user_id, recipe_text))
    conn.commit()
    conn.close()

def get_favourites_by_user(user_id):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT recipe_text FROM favourites WHERE user_id = ?", (user_id,))
    favs = [row[0] for row in c.fetchall()]
    conn.close()
    return favs

def remove_favourite(user_id, recipe_text):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM favourites WHERE user_id = ? AND recipe_text = ?", (user_id, recipe_text))
    conn.commit()
    conn.close()