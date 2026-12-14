# Updated Streamlit app with email validation and password hashing
from db import init_db, add_user, get_user, add_recipe, rate_recipe, get_ratings_for_recipe
from db import add_favourite, get_favourites_by_user, remove_favourite, get_user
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
load_dotenv()
groq_api_key = os.getenv("GROQ_API_KEY")

llm = ChatGroq(
    temperature=0,
    groq_api_key=groq_api_key,
    model_name="llama3-70b-8192"
)


def add_background_image_local(image_path):
    with open(image_path, "rb") as image_file:
        encoded_string = base64.b64encode(image_file.read()).decode()
    st.markdown(f"""
        <style>
        .stApp {{
            background-image: url("data:image/png;base64,{encoded_string}");
            background-size: cover;
            background-position: center;
            background-attachment: fixed;
            color: black;
        }}
        </style>
    """, unsafe_allow_html=True)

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
    choice = st.radio("Select Option", ["Login", "Register"])
    email = st.text_input("Email")
    password = st.text_input("Password", type="password")
    user_record = get_user(email)

    if choice == "Login":
        if st.button("Login"):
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
        if st.button("Register"):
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
            st.rerun()

# ------------------ Recipe Generation ------------------
def download_recipe_as_pdf(title, content):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.multi_cell(0, 10, title)
    pdf.ln()
    pdf.multi_cell(0, 10, content)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmpfile:
        pdf.output(tmpfile.name)
        return tmpfile.name

def gather_inputs():
    st.title("Smart Recipe Companion🫕👩‍🍳")
    st.markdown("Get a personalized recipe based on your ingredients and preferences!")

    dish_type = st.text_input("Dish Type (e.g. Vegan Pasta)")
    available_ingredients = st.text_area("Available Ingredients (comma-separated)")
    people_count = st.slider("Number of People", 1, 10)
    time_available = st.number_input("Time Available (minutes)", min_value=1)
    dietary = st.multiselect("Dietary Requirements", ["None", "Vegetarian", "Vegan", "Gluten-Free"])
    difficulty = st.radio("Difficulty", ["Beginner", "Intermediate", "Advanced"])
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
    prompt = f"""
    Generate a recipe for {user_input['dish_type']} that serves {user_input['people_count']} people.
    The user has the following ingredients available: {user_input['available_ingredients']}. Only use these ingredients only.
    The recipe should take approximately {user_input['time_available']} minutes to prepare.
    The user has the following dietary requirements: {user_input['dietary_requirements']}.
    The user prefers {user_input['difficulty_level']} difficulty level.
    The user prefers {user_input['nutritional_goals']} nutritional goals.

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
    res = llm.invoke(prompt)
    return res.content

def show_favourites():
    st.title("🫕 Your Favourite Recipes")
    if not st.session_state.favourites:
        st.info("You don't have any favourite recipes yet.")
    else:
        for i, fav in enumerate(st.session_state.favourites):
            st.subheader(f"Recipe {i+1}")
            st.markdown(fav)
            col1, col2 = st.columns([1, 1])

            with col1:
                pdf_path = download_recipe_as_pdf(f"recipe_{i+1}", fav)
                with open(pdf_path, "rb") as f:
                    st.download_button("Download as PDF", f, f"recipe_{i+1}.pdf", mime="application/pdf")

            with col2:
                if st.button(f"Remove Recipe {i+1}", key=f"remove_{i}"):
                    fav = st.session_state.favourites[i]
                    st.session_state.favourites.pop(i)
                    remove_favourite(st.session_state.user_id, fav)
                    st.success(f"Recipe {i+1} removed from favourites.")
                    st.rerun()
            st.markdown("---")

# ------------------ Main ------------------
def main():
    if not st.session_state.get("logged_in", False):
        add_background_image_local("smartrecipe.png")  # 👈 Image shown on login/register screen

        # Only show this title on the login/register screen
        st.markdown("""
            <style>
                .login-container {
                    display: flex;
                    flex-direction: column;
                    align-items: center;
                    justify-content: center;
                    background-color: rgba(255, 255, 255, 0.85);
                    padding: 30px;
                    border-radius: 15px;
                    box-shadow: 0 4px 10px rgba(0, 0, 0, 0.1);
                    margin-top: 30px;
                    text-align: center;
                }
                .login-title {
                    font-size: 2em;
                    font-weight: bold;
                    color: #333;
                    margin-bottom: 10px;
                    white-space: nowrap;
                }
                .login-subtitle {
                    font-size: 1.1em;
                    color: #555;
                }
            </style>
            <div class="login-container">
                <div class="login-title">Log In & Start Cooking Smarter 🧑‍🍳</div>
                <div class="login-subtitle">Quick Recipe. Simple ingredients. Delicious outcomes..</div>
            </div>
        """, unsafe_allow_html=True)

        login()
        return  # Stop rendering anything else if not logged in


    # 🎯 Show this background image ONLY after login
    add_background_image_local("smartrecipe2.jpg")

    # If logged in, show the app menu
    st.sidebar.title("Quick Recipe 🌟")

    # Navigation Menu
    st.sidebar.markdown("### 📂 Navigation")
    page = st.sidebar.radio("Menu", ["Generate Recipe", "Favourites"])
    if st.sidebar.button("Logout"):
        st.session_state.logged_in = False
        st.session_state.user = ""
        st.session_state.favourites = []
        st.rerun()
    if page == "Generate Recipe":
        user_inputs = gather_inputs()

        generate_clicked = st.button("Generate Recipe")

        if generate_clicked:
            with st.spinner("Cooking up your recipe..."):
                recipe = generate_response(user_inputs)
                st.session_state.last_recipe = recipe.strip()  # Save to session

        # ✅ Always display recipe if it exists
        if st.session_state.get("last_recipe", "").strip():
            st.success("Here's your personalized recipe!")
            st.markdown(f"### {user_inputs['dish_type'].title()} 🍽")
            st.markdown(st.session_state.last_recipe)

            # Rating logic (no loop needed)
            recipe = st.session_state.last_recipe
            user_email = st.session_state.get("email", "guest@example.com")
            recipe_title = recipe.split('\n')[0].strip()

            recipe_ratings = get_ratings_for_recipe(recipe_title)  # You’ll update this to use ID later
            st.markdown(f"Average Rating: {get_average_rating(recipe_ratings)}")

            new_rating = st.slider("Rate this recipe", 1, 5, step=1, key=recipe_title)
            if st.button("Submit Rating", key=recipe_title + "_submit"):
                user_record = get_user(user_email)
                if user_record:
                    rate_recipe(user_record[0], recipe_title, new_rating)
                st.success("Thanks for your rating!")

            if st.button("Add to Favourites"):
                recipe_text = recipe.strip()
                favourites = [r.strip() for r in st.session_state.favourites]

                if recipe_text and recipe_text not in favourites:
                    st.session_state.favourites.append(recipe_text)
                    add_favourite(st.session_state.user_id, recipe_text)
                    st.success("Added to favourites!")
                else:
                    st.info("Recipe already in favourites or not generated yet.")
            st.markdown("---")
            st.markdown("Want to download this recipe?")
            pdf_path = download_recipe_as_pdf(user_inputs['dish_type'].title(), recipe)
            with open(pdf_path, "rb") as f:
                st.download_button("Download as PDF", f, f"{user_inputs['dish_type'].lower()}.pdf", mime="application/pdf")

            
    elif page == "Favourites":
        show_favourites()
if __name__ == "__main__":
    main()


