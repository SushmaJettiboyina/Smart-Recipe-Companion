from datetime import datetime
import sqlite3

DB_NAME = "users.db"


def init_db(db_name=DB_NAME):
    conn = sqlite3.connect(db_name)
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

    # Recipe History table
    c.execute('''CREATE TABLE IF NOT EXISTS recipe_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        title TEXT,
        cuisine TEXT,
        prep_time_minutes INTEGER,
        difficulty TEXT,
        dietary TEXT,
        nutrition_goal TEXT,
        ingredients TEXT,
        recipe_text TEXT,
        created_at TEXT,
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
    c.execute(
        "INSERT INTO ratings (user_id, recipe_title, rating) VALUES (?, ?, ?)",
        (user_id, recipe_title, rating),
    )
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


# ------------------ Recipe History & Search ------------------
def save_recipe_history(
    user_id,
    title,
    cuisine,
    prep_time_minutes,
    difficulty,
    dietary,
    nutrition_goal,
    ingredients,
    recipe_text,
    created_at=None,
    db_name=DB_NAME,
):
    if not recipe_text or not str(recipe_text).strip():
        return None
    timestamp = created_at or datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = sqlite3.connect(db_name)
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO recipe_history (
            user_id, title, cuisine, prep_time_minutes, difficulty,
            dietary, nutrition_goal, ingredients, recipe_text, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            (title or "Personalized Recipe").strip(),
            (cuisine or "General").strip(),
            int(prep_time_minutes or 0),
            (difficulty or "").strip(),
            (dietary or "None").strip(),
            (nutrition_goal or "No Preference").strip(),
            (ingredients or "").strip(),
            recipe_text.strip(),
            timestamp,
        ),
    )
    row_id = c.lastrowid
    conn.commit()
    conn.close()
    return row_id


def get_recipe_history(
    user_id,
    search_query="",
    cuisine="All",
    difficulty="All",
    max_time=None,
    db_name=DB_NAME,
):
    conn = sqlite3.connect(db_name)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    query = """
        SELECT id, user_id, title, cuisine, prep_time_minutes, difficulty,
               dietary, nutrition_goal, ingredients, recipe_text, created_at
        FROM recipe_history
        WHERE user_id = ?
    """
    params = [user_id]

    if cuisine and cuisine != "All":
        query += " AND LOWER(cuisine) = LOWER(?)"
        params.append(cuisine.strip())

    if difficulty and difficulty != "All":
        query += " AND LOWER(difficulty) = LOWER(?)"
        params.append(difficulty.strip())

    if max_time is not None and int(max_time) > 0:
        query += " AND prep_time_minutes <= ?"
        params.append(int(max_time))

    if search_query and search_query.strip():
        escaped = (
            search_query.strip()
            .lower()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        pattern = f"%{escaped}%"
        query += """
            AND (
                LOWER(title) LIKE ? ESCAPE '\\'
                OR LOWER(cuisine) LIKE ? ESCAPE '\\'
                OR LOWER(ingredients) LIKE ? ESCAPE '\\'
                OR LOWER(dietary) LIKE ? ESCAPE '\\'
                OR LOWER(recipe_text) LIKE ? ESCAPE '\\'
            )
        """
        params.extend([pattern, pattern, pattern, pattern, pattern])

    query += " ORDER BY id DESC"
    c.execute(query, params)
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return rows


def get_history_cuisines(user_id, db_name=DB_NAME):
    conn = sqlite3.connect(db_name)
    c = conn.cursor()
    c.execute(
        "SELECT DISTINCT cuisine FROM recipe_history WHERE user_id = ? AND cuisine != '' ORDER BY cuisine ASC",
        (user_id,),
    )
    cuisines = [row[0] for row in c.fetchall()]
    conn.close()
    return cuisines


def delete_recipe_history(user_id, history_id, db_name=DB_NAME):
    conn = sqlite3.connect(db_name)
    c = conn.cursor()
    c.execute("DELETE FROM recipe_history WHERE user_id = ? AND id = ?", (user_id, history_id))
    conn.commit()
    conn.close()


def clear_recipe_history(user_id, db_name=DB_NAME):
    conn = sqlite3.connect(db_name)
    c = conn.cursor()
    c.execute("DELETE FROM recipe_history WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
