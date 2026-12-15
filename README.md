# Smart Recipe Companion (Quick Recipe)

An AI-powered recipe assistant built with **Streamlit**, **Groq**, and **SQLite** that identifies ingredients from food photos, generates personalized recipes, guides you step by step with built-in timers, and keeps your cooking history searchable.

## Features

- **User Authentication (`main.py`, `db.py`):** Email validation and `bcrypt` password hashing stored in SQLite.
- **AI Ingredient Scanner (`ingredient_scanner.py`):** Upload one or multiple food, pantry, or fridge images (`PNG`, `JPG`, `JPEG`, `WEBP`) to detect ingredients with categories, estimated quantities, confidence levels, and dish suggestions using Groq Vision (`qwen/qwen3.8-27b`).
- **Personalized Recipe Generator (`main.py`):** Customize dish type, available ingredients, servings, time, dietary requirements, difficulty, and nutrition goals (`openai/gpt-oss-120b`), with ratings, favourites, and PDF export.
- **Interactive Step-by-Step Cooking Mode + Timers (`cooking_mode.py`):** Guided step view with a progress bar, step-jump controls, checkable ingredient prep checklist, tools summary, and live countdown timers auto-populated from step durations.
- **Recipe History & Search (`db.py`, `main.py`):** Automatically saves every generated recipe with inferred cuisine, prep time, difficulty, and dietary tags, with keyword search and filtering.

## Project Structure

- `main.py` — Streamlit UI, authentication, recipe generation, PDF export, history, and favourites pages
- `db.py` — SQLite schema and CRUD/search helpers (`users`, `ratings`, `favourites`, `recipe_history`)
- `ingredient_scanner.py` — Image preprocessing (`Pillow`), Groq Vision scanning, and scanner UI
- `cooking_mode.py` — Recipe step/duration parser, interactive step view, and HTML/JS countdown timer
- `requirements.txt` — Python dependencies
- `test_ingredient_scanner.py`, `test_cooking_mode.py`, `test_recipe_history.py` — Unit and Streamlit `AppTest` suites

## Setup & Running Locally

1. **Create and activate a virtual environment** (recommended):
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure your Groq API key** in a `.env` file in the project root:
   ```env
   GROQ_API_KEY=gsk_your_groq_api_key_here
   ```
   Optional model overrides:
   ```env
   GROQ_VISION_MODEL=qwen/qwen3.8-27b
   GROQ_RECIPE_MODEL=openai/gpt-oss-120b
   ```

4. **Launch the app:**
   ```powershell
   streamlit run main.py
   ```

## Running Tests

```powershell
python -m unittest -v test_ingredient_scanner.py test_cooking_mode.py test_recipe_history.py
```
