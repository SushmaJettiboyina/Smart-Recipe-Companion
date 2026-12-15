# Updated Streamlit app with email validation and password hashing
from db import init_db, add_user, get_user, add_recipe, rate_recipe, get_ratings_for_recipe
from db import add_favourite, get_favourites_by_user, remove_favourite, get_user
from db import save_recipe_history, get_recipe_history, get_history_cuisines, delete_recipe_history, clear_recipe_history
init_db()  # Initialize tables once
from langchain_groq import ChatGroq
import streamlit as st
import base64
from dotenv import load_dotenv
import os
from fpdf import FPDF
import tempfile
import re
import hashlib
import bcrypt
from ingredient_scanner import render_ingredient_scanner
from cooking_mode import render_cooking_mode

# ------------------ Helper Functions ------------------

def get_average_rating(rating_list):
    if not rating_list:
        return "No ratings yet"
    avg = sum(rating_list) / len(rating_list)
    return f"{avg:.1f} ⭐ ({len(rating_list)} ratings)"

def is_valid_email(email):
    return re.match(r"[^@]+@[^@]+\.[^@]+", email)

def hash_password(password):
    # bcrypt requires bytes, and adds a salt automatically
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
    return hashed.decode()  # Store as string

def check_password(password, hashed):
    if isinstance(hashed, str):
        hashed = hashed.encode('utf-8')  # Convert string to bytes
    return bcrypt.checkpw(password.encode(), hashed)

# ------------------ Load API & Background ------------------
load_dotenv(override=True)
groq_api_key = os.getenv("GROQ_API_KEY")


def get_active_groq_api_key():
    custom_key = st.session_state.get("custom_groq_api_key", "").strip()
    if custom_key:
        return custom_key
    load_dotenv(override=True)
    return (os.getenv("GROQ_API_KEY") or "").strip()
groq_api_key = os.getenv("GROQ_API_KEY")

llm = ChatGroq(
    temperature=0,
    groq_api_key=groq_api_key,
    model_name=os.getenv("GROQ_RECIPE_MODEL", "openai/gpt-oss-120b")
)


def apply_app_theme(is_auth=False):
    bg_path = "smartrecipe_dark_bg.jpg"
    if os.path.exists(bg_path):
        with open(bg_path, "rb") as image_file:
            encoded_bg = base64.b64encode(image_file.read()).decode()
        bg_css = (
            f'background-image: linear-gradient(rgba(18, 15, 13, 0.22), rgba(18, 15, 13, 0.22)), '
            f'url("data:image/jpeg;base64,{encoded_bg}");\n'
            f'            background-size: cover;\n'
            f'            background-position: center;'
        )
    else:
        bg_css = "background: linear-gradient(135deg, #1E1C1A 0%, #2B2420 100%);"


    card_max_width = "480px" if is_auth else "960px"
    card_margin = "3rem auto 2rem auto" if is_auth else "1rem auto 2.5rem auto"
    card_padding = "2.1rem 2.2rem 1.8rem 2.2rem" if is_auth else "2rem 2.4rem"
    st.markdown(f"""
        <style>
        .stApp {{
            {bg_css}


            background-attachment: fixed;
            color: #1F2421;
        }}
        header[data-testid="stHeader"] {{
            background: transparent;
            color: #F6EFE8;
        }}
        .main .block-container {{
            max-width: {card_max_width};
            margin: {card_margin};
            padding: {card_padding};
            background: rgba(255, 253, 250, 0.96);
            backdrop-filter: blur(12px);
            -webkit-backdrop-filter: blur(12px);
            border-radius: 22px;
            box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
            border: 1px solid rgba(255, 255, 255, 0.8);
        }}
        section[data-testid="stSidebar"] > div {{
            background: rgba(250, 246, 240, 0.96);
            border-right: 1px solid #EAE0D5;
        }}
        h1, h2, h3 {{
            color: #1E2420;
            letter-spacing: -0.01em;
        }}
        .stButton > button[kind="primary"] {{
            background-color: #D94E3B;
            color: #FFFFFF;
            border: none;
            border-radius: 10px;
            font-weight: 600;
            padding: 0.55rem 1.1rem;
            box-shadow: 0 4px 12px rgba(217, 78, 59, 0.25);
            transition: all 0.15s ease;
        }}
        .stButton > button[kind="primary"]:hover {{
            background-color: #BF3E2C;
            box-shadow: 0 6px 16px rgba(191, 62, 44, 0.32);
        }}
        .stButton > button[kind="secondary"], .stDownloadButton > button {{
            background-color: #FFFFFF;
            color: #2B2D2F;
            border: 1px solid #DDD3C8;
            border-radius: 10px;
            font-weight: 500;
        }}
        .stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover {{
            border-color: #D94E3B;
            color: #D94E3B;
            background-color: #FFF8F5;
        }}
        .main [data-testid="stVerticalBlockBorderWrapper"] {{
            background: rgba(255, 255, 255, 0.72);
            border-radius: 14px;
            border-color: #E8DFD5;
        }}
        .stExpander {{
            background: rgba(255, 255, 255, 0.75);
            border-radius: 14px;
            border: 1px solid #E5DBD0;
        }}
        .stImage img {{
            border-radius: 12px;
            max-height: 220px;
            object-fit: cover;
        }}
        @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700&family=Playfair+Display:wght@700&display=swap');
        html, body, [class*="css"] {{
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        }}
        @keyframes fadeSlideUp {{
            from {{ opacity: 0; transform: translateY(10px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}
        .main .block-container {{
            animation: fadeSlideUp 0.35s ease-out;
        }}
        .sidebar-brand {{
            background: linear-gradient(135deg, #D94E3B 0%, #EE7A48 100%);
            color: #FFFFFF;
            padding: 1.05rem 1.1rem;
            border-radius: 16px;
            margin-bottom: 0.85rem;
            box-shadow: 0 8px 22px rgba(217, 78, 59, 0.28);
        }}
        .sidebar-brand-title {{
            font-size: 1.35rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            margin: 0;
            line-height: 1.2;
        }}
        .sidebar-brand-sub {{
            font-size: 0.78rem;
            opacity: 0.92;
            margin-top: 0.25rem;
        }}
        .sidebar-user-pill {{
            background: #FFFFFF;
            border: 1px solid #EAE0D5;
            border-radius: 10px;
            padding: 0.45rem 0.7rem;
            font-size: 0.8rem;
            color: #4A4E54;
            margin-bottom: 0.75rem;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        section[data-testid="stSidebar"] [role="radiogroup"] {{
            gap: 0.35rem;
        }}
        section[data-testid="stSidebar"] [role="radiogroup"] label {{
            background: transparent;
            border-radius: 10px;
            padding: 0.5rem 0.75rem;
            border-left: 3px solid transparent;
            transition: all 0.16s ease;
            margin: 0;
        }}
        section[data-testid="stSidebar"] [role="radiogroup"] label:hover {{
            background: rgba(217, 78, 59, 0.08);
            transform: translateX(3px);
        }}
        section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {{
            background: linear-gradient(90deg, rgba(217, 78, 59, 0.14) 0%, rgba(238, 122, 72, 0.06) 100%);
            border-left: 3px solid #D94E3B;
            font-weight: 600;
        }}
        .hero-banner {{
            background: linear-gradient(135deg, #FFF5EE 0%, #FFFDF9 55%, #F2F7F1 100%);
            border: 1px solid #EEDFD3;
            border-radius: 18px;
            padding: 1.25rem 1.5rem;
            margin-bottom: 1.2rem;
            position: relative;
            overflow: hidden;
        }}
        .hero-banner::after {{
            content: "";
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 4px;
            background: linear-gradient(90deg, #D94E3B 0%, #F28C52 55%, #5C8D64 100%);
        }}
        .hero-badge {{
            display: inline-block;
            background: rgba(217, 78, 59, 0.12);
            color: #B83A28;
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            padding: 0.25rem 0.65rem;
            border-radius: 999px;
            margin-bottom: 0.45rem;
        }}
        .hero-title {{
            font-family: 'Playfair Display', Georgia, serif;
            font-size: 2rem;
            font-weight: 700;
            color: #1D221F;
            margin: 0 0 0.3rem 0;
            line-height: 1.2;
        }}
        .hero-sub {{
            font-size: 0.96rem;
            color: #5A626A;
            margin: 0;
        }}
        .workflow-chips {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            margin-top: 0.8rem;
        }}
        .workflow-chip {{
            background: #FFFFFF;
            border: 1px solid #E9DDD2;
            border-radius: 999px;
            padding: 0.24rem 0.7rem;
            font-size: 0.78rem;
            font-weight: 500;
            color: #3D4247;
        }}
        .stTextInput input, .stTextArea textarea, .stNumberInput input {{
            background-color: #FAF7F4 !important;
            border: 1.5px solid #E7DCD0 !important;
            border-radius: 11px !important;
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }}
        .stTextInput input:focus, .stTextArea textarea:focus, .stNumberInput input:focus {{
            border-color: #D94E3B !important;
            box-shadow: 0 0 0 3px rgba(217, 78, 59, 0.14) !important;
            background-color: #FFFFFF !important;
        }}
        [data-baseweb="select"] > div {{
            background-color: #FAF7F4 !important;
            border: 1.5px solid #E7DCD0 !important;
            border-radius: 11px !important;
        }}
        [data-testid="stFileUploaderDropzone"] {{
            background: #FFF9F5 !important;
            border: 1.5px dashed #DFAF9E !important;
            border-radius: 14px !important;
        }}
        [data-testid="stFileUploaderDropzone"]:hover {{
            border-color: #D94E3B !important;
            background: #FFF3EC !important;
        }}
        .stButton > button[kind="primary"] {{
            background: linear-gradient(135deg, #D94E3B 0%, #E96B47 100%) !important;
            border-radius: 12px !important;
            transition: transform 0.15s ease, box-shadow 0.15s ease !important;
        }}
        .stButton > button[kind="primary"]:hover {{
            transform: translateY(-1px);
            box-shadow: 0 8px 20px rgba(217, 78, 59, 0.34) !important;
        }}
        .stProgress > div > div > div > div {{
            background: linear-gradient(90deg, #D94E3B, #F28C52) !important;
        }}
        .main [data-testid="stVerticalBlockBorderWrapper"] {{
            box-shadow: 0 4px 16px rgba(35, 25, 15, 0.04);
            transition: box-shadow 0.2s ease;
        }}
        .main [data-testid="stVerticalBlockBorderWrapper"]:hover {{
            box-shadow: 0 8px 24px rgba(35, 25, 15, 0.08);
        }}
        </style>
    """, unsafe_allow_html=True)

def render_page_hero(badge, title, subtitle, chips=None):
    chips_html = ""
    if chips:
        items = "".join(f'<span class="workflow-chip">{c}</span>' for c in chips)
        chips_html = f'<div class="workflow-chips">{items}</div>'
    st.markdown(
        f"""
        <div class="hero-banner">
            <div class="hero-badge">{badge}</div>
            <h1 class="hero-title">{title}</h1>
            <p class="hero-sub">{subtitle}</p>
            {chips_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ------------------ Session State ------------------
if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "favourites" not in st.session_state:
    st.session_state.favourites = []
if "last_recipe" not in st.session_state:
    st.session_state.last_recipe = ""
if "page" not in st.session_state:
    st.session_state.page = "auth"  # initial screen is login/register
if "nav_page" not in st.session_state:
    st.session_state.nav_page = "Generate Recipe"
if "pending_nav_page" not in st.session_state:
    st.session_state.pending_nav_page = None
if "available_ingredients_input" not in st.session_state:
    st.session_state.available_ingredients_input = ""
if "pending_available_ingredients" not in st.session_state:
    st.session_state.pending_available_ingredients = None
if "dish_type_input" not in st.session_state:
    st.session_state.dish_type_input = ""
if "pending_dish_type" not in st.session_state:
    st.session_state.pending_dish_type = None
if "scanner_results" not in st.session_state:
    st.session_state.scanner_results = None


def apply_scanned_ingredients(
    ingredients_csv: str, suggested_dish: str = "", redirect_to_generator: bool = False
) -> None:
    st.session_state.pending_available_ingredients = ingredients_csv
    if suggested_dish:
        st.session_state.pending_dish_type = suggested_dish
    if redirect_to_generator:
        st.session_state.pending_nav_page = "Generate Recipe"
    st.rerun()

# ------------------ Authentication ------------------
import re  # Ensure this is at the top of your file

def is_valid_password(password):
    """Return a list of unmet password rules."""
    errors = []
    if len(password) < 8:
        errors.append("• At least 8 characters long")
    if not re.search(r"[A-Z]", password):
        errors.append("• At least one uppercase letter")
    if not re.search(r"[a-z]", password):
        errors.append("• At least one lowercase letter")
    if not re.search(r"[0-9]", password):
        errors.append("• At least one number")
    return errors


def login():
    choice = st.radio("Select Option", ["Login", "Register"], horizontal=True)
    email = st.text_input("Email", placeholder="you@example.com")
    password = st.text_input("Password", type="password", placeholder="Enter your password")
    user_record = get_user(email)

    if choice == "Login":
        if st.button("Login", type="primary", use_container_width=True):
            if user_record and check_password(password, user_record[2]):
                st.session_state.logged_in = True
                st.session_state.email = email
                st.session_state.user = email
                user_id = user_record[0] if user_record else None
                if user_id:
                    st.session_state.user_id = user_id
                    st.session_state.favourites = get_favourites_by_user(user_id)
                st.success("Logged in successfully.")
                st.rerun()
            else:
                st.error("Invalid email or password.")
    else:  # Register
        if st.button("Register", type="primary", use_container_width=True):
            if get_user(email):
                st.error("Email already registered.")
            else:
                password_errors = is_valid_password(password)
                if password_errors:
                    st.error("Password must meet the following requirements:\n" + "\n".join(password_errors))
                elif not is_valid_email(email):
                    st.error("Please enter a valid email address.")
                else:
                    if add_user(email, hash_password(password)):
                        st.success("Registered successfully. Please login now.")
                    else:
                        st.error("Email already registered.")

    if st.session_state.get("logged_in", False):
        st.write(f"Welcome, {st.session_state.user}!")
        if st.button("Logout"):
            st.session_state.logged_in = False
            st.session_state.user = ""
            st.session_state.favourites = []
            st.session_state.scanner_results = None
            st.rerun()

# ------------------ Recipe Generation ------------------
def _sanitize_pdf_text(text):
    """Replace common Unicode punctuation with ASCII equivalents and strip unsupported glyphs."""
    replacements = {
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2026": "...",
        "\u2248": "~",
        "\u00d7": "x",
        "\u00a0": " ",
        "\u202f": " ",
        "\u00bd": "1/2",
        "\u00bc": "1/4",
        "\u00be": "3/4",
        "\u2153": "1/3",
        "\u2154": "2/3",
    }
    cleaned = str(text or "")
    for src, dst in replacements.items():
        cleaned = cleaned.replace(src, dst)
    return cleaned.encode("latin-1", "ignore").decode("latin-1")
def download_recipe_as_pdf(title, content):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.multi_cell(0, 10, _sanitize_pdf_text(title).strip() or "Recipe")
    pdf.ln()
    pdf.multi_cell(0, 10, _sanitize_pdf_text(content))

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmpfile:
        pdf.output(tmpfile.name)
        return tmpfile.name

def gather_inputs():
    render_page_hero(
        badge="✨ AI Recipe Studio",
        title="Create Your Perfect Recipe",
        subtitle="Get a personalized recipe tailored to your ingredients, time, and nutrition goals.",
        chips=["📷 Scan Food Image", "✨ Generate Custom Recipe", "⏱️ Step-by-Step Timers"],
    )


    with st.expander("📷 AI Ingredient Scanner — Upload a food image to auto-fill ingredients", expanded=False):
        render_ingredient_scanner(
            api_key=get_active_groq_api_key(),
            key_prefix="scanner_inline",
            compact=True,
            on_use_ingredients=lambda csv, dish: apply_scanned_ingredients(
                csv, dish, redirect_to_generator=False
            ),
        )

    dish_type = st.text_input("Dish Type", key="dish_type_input", placeholder="e.g., Chicken Biryani, Vegan Pasta")
    available_ingredients = st.text_area(
        "Available Ingredients (comma-separated)",
        key="available_ingredients_input",
        placeholder="e.g., tomato, garlic, basil, olive oil (or use the AI Ingredient Scanner above)",
        height=95,
    )
    col_people, col_time = st.columns(2)
    with col_people:
        people_count = st.slider("Number of People", 1, 10, value=2)
    with col_time:
        time_available = st.number_input("Time Available (minutes)", min_value=1, value=30)

    col_diet, col_diff, col_nutr = st.columns([1.2, 1, 1])
    with col_diet:
        dietary = st.multiselect("Dietary Requirements", ["None", "Vegetarian", "Vegan", "Gluten-Free"])
    with col_diff:
        difficulty = st.radio("Difficulty", ["Beginner", "Intermediate", "Advanced"])
    with col_nutr:
        nutrition = st.radio("Nutrition Goal", ["No Preference", "High Protein", "Low Carb", "Balanced Diet"])

    return {
        "dish_type": dish_type,
        "available_ingredients": available_ingredients,
        "people_count": people_count,
        "time_available": time_available,
        "dietary_requirements": ", ".join(dietary),
        "difficulty_level": difficulty,
        "nutritional_goals": nutrition
    }

def generate_response(user_input):
    dish_type = (user_input.get("dish_type") or "").strip() or "a creative dish using the available ingredients"
    available_ingredients = (user_input.get("available_ingredients") or "").strip() or "common kitchen staples"
    dietary = (user_input.get("dietary_requirements") or "").strip() or "None"
    prompt = f"""
    Generate a complete recipe for {dish_type} that serves {user_input['people_count']} people.
    The user has the following ingredients available: {available_ingredients}. Prioritize using these ingredients only.
    The recipe should take approximately {user_input['time_available']} minutes to prepare.
    The user has the following dietary requirements: {dietary}.
    The user prefers {user_input['difficulty_level']} difficulty level.
    The user prefers {user_input['nutritional_goals']} nutritional goals.
    Always output the complete recipe directly in the requested format without asking follow-up questions.

    The recipe should be structured as follows:

    Preparation Time:
    <Time in minutes>

    Difficulty:
    <Beginner/Intermediate/Advanced>

    Ingredients:
    <List of ingredients with quantities>

    Kitchen Tools Needed:
    <List of tools, e.g., pot, frying pan, etc.>

    Instructions:
    <Step-by-step preparation instructions>

    Macros:
    Total Calories: <calories>
    Carbs: <g>
    Proteins: <g>
    Fats: <g>
    """
    active_key = get_active_groq_api_key()
    active_llm = (
        ChatGroq(
            temperature=0,
            groq_api_key=active_key,
            model_name=os.getenv("GROQ_RECIPE_MODEL", "openai/gpt-oss-120b"),
        )
        if active_key and active_key != groq_api_key
        else llm
    )
    res = active_llm.invoke(prompt)
    return res.content

def show_favourites():
    render_page_hero(
        badge="❤️ Saved Collection",
        title="Your Saved Delights ❤️",
        subtitle="Revisit your favourite recipes, cook step-by-step, or export as PDF anytime.",
    )
    if not st.session_state.favourites:
        st.info("You don't have any favourite recipes yet.")
    else:
        for i, fav in enumerate(st.session_state.favourites):
            with st.container(border=True):
                st.subheader(f"Saved Recipe {i+1}")
                fav_mode = st.radio(
                    "View",
                    ["📖 Full Recipe", "👨‍🍳 Step-by-Step Cooking Mode"],
                    horizontal=True,
                    key=f"fav_view_{i}",
                    label_visibility="collapsed",
                )
                if fav_mode == "👨‍🍳 Step-by-Step Cooking Mode":
                    render_cooking_mode(fav, recipe_title=f"Saved Recipe {i+1}", key_prefix=f"fav_cook_{i}")
                else:
                    st.markdown(fav)
                col1, col2 = st.columns([1, 1])

                with col1:
                    pdf_path = download_recipe_as_pdf(f"recipe_{i+1}", fav)
                    with open(pdf_path, "rb") as f:
                        st.download_button("📄 Download as PDF", f, f"recipe_{i+1}.pdf", mime="application/pdf", use_container_width=True)

                with col2:
                    if st.button(f"🗑️ Remove Recipe {i+1}", key=f"remove_{i}", use_container_width=True):
                        fav = st.session_state.favourites[i]
                        st.session_state.favourites.pop(i)
                        remove_favourite(st.session_state.user_id, fav)
                        st.success(f"Recipe {i+1} removed from favourites.")
                        st.rerun()

def infer_recipe_title_and_cuisine(dish_type, ingredients, recipe_text=""):
    """Infer a readable recipe title and cuisine tag for recipe history."""
    cleaned_dish = (dish_type or "").strip()
    if cleaned_dish:
        title = cleaned_dish.title()
    else:
        ing_parts = [p.strip().title() for p in (ingredients or "").split(",") if p.strip()]
        if len(ing_parts) >= 2:
            title = f"{ing_parts[0]} & {ing_parts[1]} Recipe"
        elif ing_parts:
            title = f"{ing_parts[0]} Recipe"
        else:
            title = "Personalized Recipe"

    haystack = f"{cleaned_dish} {ingredients} {recipe_text}".lower()
    cuisine_keywords = {
        "Indian": ["biryani", "pulihora", "masala", "curry", "paneer", "dal", "tamarind", "garam masala", "turmeric", "tandoori", "chutney", "naan", "dosa"],
        "Italian": ["pasta", "spaghetti", "penne", "risotto", "pizza", "pesto", "lasagna", "mozzarella", "parmesan", "marinara", "basil", "gnocchi"],
        "Mexican": ["taco", "burrito", "quesadilla", "enchilada", "salsa", "guacamole", "jalapeno", "cilantro", "tortilla", "fajita"],
        "Asian": ["stir-fry", "stir fry", "ramen", "noodle", "teriyaki", "soy sauce", "sesame", "ginger", "tofu", "fried rice", "dumpling", "thai"],
        "Mediterranean": ["hummus", "falafel", "tzatziki", "feta", "olive", "pita", "chickpea", "couscous", "greek"],
        "American": ["burger", "sandwich", "bbq", "pancake", "mac and cheese", "omelette", "steak", "grilled cheese"],
    }
    cuisine = "General"
    best_score = 0
    for name, keywords in cuisine_keywords.items():
        score = sum(1 for kw in keywords if kw in haystack)
        if score > best_score:
            best_score = score
            cuisine = name
    return title, cuisine


# ------------------ Main ------------------
def show_recipe_history():
    render_page_hero(
        badge="📜 Recipe Archive",
        title="Your Culinary Journey",
        subtitle="Search, filter, and cook any recipe you previously generated.",
    )

    user_id = st.session_state.get("user_id")
    if not user_id:
        st.info("Please log in to view your recipe history.")
        return

    cuisines = get_history_cuisines(user_id)
    with st.container(border=True):
        search_query = st.text_input(
            "🔍 Search recipes, ingredients, or keywords",
            placeholder="e.g., biryani, chicken, tomato, pasta",
            key="history_search",
        )
        col_c, col_d, col_t = st.columns(3)
        with col_c:
            cuisine_filter = st.selectbox(
                "Cuisine",
                ["All"] + cuisines,
                key="history_cuisine",
            )
        with col_d:
            difficulty_filter = st.selectbox(
                "Difficulty",
                ["All", "Beginner", "Intermediate", "Advanced"],
                key="history_difficulty",
            )
        with col_t:
            max_time_choice = st.selectbox(
                "Max Prep Time",
                ["Any", "≤ 15 min", "≤ 30 min", "≤ 45 min", "≤ 60 min"],
                key="history_max_time",
            )

    max_time_map = {"Any": None, "≤ 15 min": 15, "≤ 30 min": 30, "≤ 45 min": 45, "≤ 60 min": 60}
    records = get_recipe_history(
        user_id=user_id,
        search_query=search_query,
        cuisine=cuisine_filter,
        difficulty=difficulty_filter,
        max_time=max_time_map[max_time_choice],
    )

    col_count, col_clear = st.columns([3, 1])
    with col_count:
        st.caption(f"Showing {len(records)} saved recipe(s)")
    with col_clear:
        if records and st.button("🗑️ Clear History", key="clear_all_history", use_container_width=True):
            clear_recipe_history(user_id)
            st.success("Recipe history cleared.")
            st.rerun()

    if not records:
        st.info("No matching recipes in history yet. Generate a recipe to automatically save it here!")
        return

    for item in records:
        with st.container(border=True):
            col_title, col_date = st.columns([3, 1])
            with col_title:
                st.subheader(f"{item['title']} 🍽")
            with col_date:
                st.caption(f"📅 {item['created_at']}")

            tags = [
                f"🌍 **Cuisine:** {item['cuisine'] or 'General'}",
                f"⏱️ **Time:** {item['prep_time_minutes']} min",
                f"📊 **Difficulty:** {item['difficulty'] or 'N/A'}",
            ]
            if item.get("dietary") and item["dietary"] != "None":
                tags.append(f"🥗 **Diet:** {item['dietary']}")
            st.markdown("  ·  ".join(tags))

            if item.get("ingredients"):
                st.caption(f"Ingredients used: {item['ingredients']}")

            with st.expander("📖 Open Recipe & Cooking Mode", expanded=False):
                hist_mode = st.radio(
                    "View",
                    ["📖 Full Recipe", "👨‍🍳 Step-by-Step Cooking Mode"],
                    horizontal=True,
                    key=f"hist_view_{item['id']}",
                    label_visibility="collapsed",
                )
                if hist_mode == "👨‍🍳 Step-by-Step Cooking Mode":
                    render_cooking_mode(
                        item["recipe_text"],
                        recipe_title=item["title"],
                        key_prefix=f"hist_cook_{item['id']}",
                    )
                else:
                    st.markdown(item["recipe_text"])

                col_fav, col_pdf, col_del = st.columns(3)
                with col_fav:
                    if st.button("❤️ Add to Favourites", key=f"hist_fav_{item['id']}", use_container_width=True):
                        recipe_text = item["recipe_text"].strip()
                        favourites = [r.strip() for r in st.session_state.favourites]
                        if recipe_text and recipe_text not in favourites:
                            st.session_state.favourites.append(recipe_text)
                            add_favourite(user_id, recipe_text)
                            st.success("Added to favourites!")
                        else:
                            st.info("Already in favourites.")
                with col_pdf:
                    pdf_path = download_recipe_as_pdf(item["title"], item["recipe_text"])
                    pdf_slug = re.sub(r"[^a-z0-9_-]+", "_", item["title"].lower()).strip("_") or "recipe"
                    with open(pdf_path, "rb") as f:
                        st.download_button(
                            "📄 Download PDF",
                            f,
                            f"{pdf_slug}.pdf",
                            mime="application/pdf",
                            key=f"hist_pdf_{item['id']}",
                            use_container_width=True,
                        )
                with col_del:
                    if st.button("🗑️ Delete", key=f"hist_del_{item['id']}", use_container_width=True):
                        delete_recipe_history(user_id, item["id"])
                        st.rerun()


def main():
    try:
        st.set_page_config(
            page_title="Smart Recipe Companion",
            page_icon="🫕",
            layout="wide",
            initial_sidebar_state="expanded",
        )
    except Exception:
        pass
    if not st.session_state.get("logged_in", False):
        apply_app_theme(is_auth=True)
        st.markdown("""
            <div style="text-align: center; margin-bottom: 1.2rem;">
                <div style="display: inline-block; background: linear-gradient(135deg, #D94E3B 0%, #EE7A48 100%); color: #FFFFFF; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; padding: 0.28rem 0.85rem; border-radius: 999px; margin-bottom: 0.7rem; box-shadow: 0 4px 12px rgba(217, 78, 59, 0.28);">
                    FlavourHub · AI Kitchen
                </div>
                <div style="font-family: 'Playfair Display', Georgia, serif; font-size: 1.7rem; font-weight: 700; color: #1E2420; margin-bottom: 0.35rem; line-height: 1.25;">
                    Your Personal AI Kitchen 👩‍🍳
                </div>
                <div style="font-size: 1rem; color: #5A626A;">
                    Scan ingredients · Generate recipes · Cook step-by-step
                </div>
            </div>
        """, unsafe_allow_html=True)
        login()
        return  # Stop rendering anything else if not logged in


    # Apply any pending widget/navigation updates before instantiating widgets
    if st.session_state.get("pending_nav_page"):
        st.session_state.nav_page = st.session_state.pending_nav_page
        st.session_state.pending_nav_page = None
    if st.session_state.get("pending_available_ingredients") is not None:
        st.session_state.available_ingredients_input = st.session_state.pending_available_ingredients
        st.session_state.pending_available_ingredients = None
    if st.session_state.get("pending_dish_type"):
        st.session_state.dish_type_input = st.session_state.pending_dish_type
        st.session_state.pending_dish_type = None

    # 🎯 Show this background image ONLY after login
    apply_app_theme(is_auth=False)

    # If logged in, show the app menu
    user_label = st.session_state.get("user") or "Chef"
    st.sidebar.markdown(
        f"""
        <div class="sidebar-brand">
            <div class="sidebar-brand-title">FlavourHub 🫕</div>
            <div class="sidebar-brand-sub">Your Personal AI Kitchen</div>
        </div>
        <div class="sidebar-user-pill">👩‍🍳 {user_label}</div>
        """,
        unsafe_allow_html=True,
    )

    # Navigation Menu
    st.sidebar.markdown("---")
    page = st.sidebar.radio("Navigation", ["Generate Recipe", "AI Ingredient Scanner", "Recipe History", "Favourites"], key="nav_page")
    st.sidebar.markdown("---")
    if st.sidebar.button("Logout", use_container_width=True):
        st.session_state.logged_in = False
        st.session_state.user = ""
        st.session_state.favourites = []
        st.session_state.scanner_results = None
        st.rerun()
    if page == "Generate Recipe":
        user_inputs = gather_inputs()

        generate_clicked = st.button("✨ Generate Recipe", type="primary", use_container_width=True)

        if generate_clicked:
            if not user_inputs["dish_type"].strip() and not user_inputs["available_ingredients"].strip():
                st.warning(
                    "Please enter a Dish Type or Available Ingredients (or scan a food image and click 'Apply Scanned Ingredients') before generating a recipe."
                )
            else:
                with st.spinner("Cooking up your recipe..."):
                    try:
                        recipe = generate_response(user_inputs)
                        st.session_state.last_recipe = recipe.strip()  # Save to session
                        if st.session_state.get("user_id"):
                            hist_title, hist_cuisine = infer_recipe_title_and_cuisine(
                                user_inputs["dish_type"],
                                user_inputs["available_ingredients"],
                                st.session_state.last_recipe,
                            )
                            save_recipe_history(
                                user_id=st.session_state.user_id,
                                title=hist_title,
                                cuisine=hist_cuisine,
                                prep_time_minutes=user_inputs["time_available"],
                                difficulty=user_inputs["difficulty_level"],
                                dietary=user_inputs["dietary_requirements"],
                                nutrition_goal=user_inputs["nutritional_goals"],
                                ingredients=user_inputs["available_ingredients"],
                                recipe_text=st.session_state.last_recipe,
                            )
                    except Exception as exc:
                        st.error(f"Could not generate recipe: {exc}")

        # ✅ Always display recipe if it exists
        if st.session_state.get("last_recipe", "").strip():
            display_title = user_inputs["dish_type"].strip().title() or "Personalized Recipe"
            with st.container(border=True):
                st.success("Here's your personalized recipe!")
                st.markdown(f"### {display_title} 🍽")
                view_mode = st.radio(
                    "Recipe View",
                    ["📖 Full Recipe", "👨‍🍳 Step-by-Step Cooking Mode"],
                    horizontal=True,
                    key="recipe_view_mode",
                    label_visibility="collapsed",
                )
                if view_mode == "👨‍🍳 Step-by-Step Cooking Mode":
                    render_cooking_mode(
                        st.session_state.last_recipe,
                        recipe_title=display_title,
                        key_prefix="gen_cook",
                    )
                else:
                    st.markdown(st.session_state.last_recipe)

            recipe = st.session_state.last_recipe
            user_email = st.session_state.get("email", "guest@example.com")
            recipe_title = recipe.split('\n')[0].strip()

            with st.container(border=True):
                col_rate, col_actions = st.columns([1.3, 1])
                with col_rate:
                    recipe_ratings = get_ratings_for_recipe(recipe_title)
                    st.markdown(f"**Average Rating:** {get_average_rating(recipe_ratings)}")
                    new_rating = st.slider("Rate this recipe", 1, 5, step=1, key=recipe_title)
                    if st.button("⭐ Submit Rating", key=recipe_title + "_submit", use_container_width=True):
                        user_record = get_user(user_email)
                        if user_record:
                            rate_recipe(user_record[0], recipe_title, new_rating)
                        st.success("Thanks for your rating!")
                with col_actions:
                    st.markdown("**Save & Export**")
                    if st.button("❤️ Add to Favourites", use_container_width=True):
                        recipe_text = recipe.strip()
                        favourites = [r.strip() for r in st.session_state.favourites]
                        if recipe_text and recipe_text not in favourites:
                            st.session_state.favourites.append(recipe_text)
                            add_favourite(st.session_state.user_id, recipe_text)
                            st.success("Added to favourites!")
                        else:
                            st.info("Recipe already in favourites or not generated yet.")

                    pdf_path = download_recipe_as_pdf(display_title, recipe)
                    with open(pdf_path, "rb") as f:
                        pdf_slug = re.sub(r"[^a-z0-9_-]+", "_", (user_inputs["dish_type"].strip().lower() or "recipe")).strip("_") or "recipe"
                        st.download_button("📄 Download as PDF", f, f"{pdf_slug}.pdf", mime="application/pdf", use_container_width=True)
            
    elif page == "AI Ingredient Scanner":
        render_ingredient_scanner(
            api_key=get_active_groq_api_key(),
            key_prefix="scanner_page",
            compact=False,
            on_use_ingredients=lambda csv, dish: apply_scanned_ingredients(
                csv, dish, redirect_to_generator=True
            ),
        )
    elif page == "Recipe History":
        show_recipe_history()
    elif page == "Favourites":
        show_favourites()
if __name__ == "__main__":
    main()


