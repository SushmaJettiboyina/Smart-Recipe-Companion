import os
import tempfile
import unittest

import db
from main import infer_recipe_title_and_cuisine


class RecipeHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_users.db")
        db.init_db(db_name=self.db_path)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_save_and_filter_recipe_history(self):
        id1 = db.save_recipe_history(
            user_id=1,
            title="Chicken Biryani",
            cuisine="Indian",
            prep_time_minutes=45,
            difficulty="Intermediate",
            dietary="None",
            nutrition_goal="High Protein",
            ingredients="chicken, rice, garam masala",
            recipe_text="1. Cook rice. 2. Simmer spiced chicken.",
            created_at="2026-12-15 10:00",
            db_name=self.db_path,
        )
        id2 = db.save_recipe_history(
            user_id=1,
            title="Basil Pasta",
            cuisine="Italian",
            prep_time_minutes=15,
            difficulty="Beginner",
            dietary="Vegetarian",
            nutrition_goal="Balanced Diet",
            ingredients="pasta, tomato, basil",
            recipe_text="1. Boil pasta. 2. Toss with 100% fresh basil.",
            created_at="2026-12-15 11:00",
            db_name=self.db_path,
        )
        # Another user's record should remain isolated.
        db.save_recipe_history(
            user_id=2,
            title="Beef Tacos",
            cuisine="Mexican",
            prep_time_minutes=20,
            difficulty="Beginner",
            dietary="None",
            nutrition_goal="No Preference",
            ingredients="beef, tortilla",
            recipe_text="1. Fill tortilla.",
            db_name=self.db_path,
        )

        self.assertEqual(db.get_history_cuisines(1, db_name=self.db_path), ["Indian", "Italian"])

        all_u1 = db.get_recipe_history(1, db_name=self.db_path)
        self.assertEqual([r["id"] for r in all_u1], [id2, id1])  # newest first

        # Search by keyword & special '%' character
        pasta_only = db.get_recipe_history(1, search_query="100%", db_name=self.db_path)
        self.assertEqual([r["title"] for r in pasta_only], ["Basil Pasta"])

        # Filter by cuisine, difficulty, max_time
        quick = db.get_recipe_history(1, max_time=20, db_name=self.db_path)
        self.assertEqual([r["title"] for r in quick], ["Basil Pasta"])

        indian = db.get_recipe_history(1, cuisine="Indian", difficulty="Intermediate", db_name=self.db_path)
        self.assertEqual([r["title"] for r in indian], ["Chicken Biryani"])

        # Delete single & clear all
        db.delete_recipe_history(1, id1, db_name=self.db_path)
        self.assertEqual([r["id"] for r in db.get_recipe_history(1, db_name=self.db_path)], [id2])

        db.clear_recipe_history(1, db_name=self.db_path)
        self.assertEqual(db.get_recipe_history(1, db_name=self.db_path), [])
        self.assertEqual(len(db.get_recipe_history(2, db_name=self.db_path)), 1)

    def test_infer_recipe_title_and_cuisine(self):
        title, cuisine = infer_recipe_title_and_cuisine("", "chicken, rice, garam masala", "")
        self.assertEqual(title, "Chicken & Rice Recipe")
        self.assertEqual(cuisine, "Indian")

        title2, cuisine2 = infer_recipe_title_and_cuisine("pesto pasta", "basil, parmesan", "")
        self.assertEqual(title2, "Pesto Pasta")
        self.assertEqual(cuisine2, "Italian")

    def test_streamlit_recipe_history_page_search_and_filter(self):
        from streamlit.testing.v1 import AppTest

        # Save into default DB initialized by main.py for user_id=9999, then clean up.
        db.init_db()
        rec_id = db.save_recipe_history(
            user_id=9999,
            title="Test Garlic Noodles",
            cuisine="Asian",
            prep_time_minutes=20,
            difficulty="Beginner",
            dietary="Vegan",
            nutrition_goal="Balanced Diet",
            ingredients="noodles, garlic, soy sauce",
            recipe_text="1. Boil noodles for 5 minutes.\n2. Stir-fry with garlic.",
        )
        try:
            at = AppTest.from_file("main.py", default_timeout=15).run()
            at.session_state["logged_in"] = True
            at.session_state["user"] = "historytest@example.com"
            at.session_state["user_id"] = 9999
            at.run()

            at.sidebar.radio(key="nav_page").set_value("Recipe History").run()
            self.assertFalse(at.exception)
            self.assertFalse(at.warning)
            self.assertTrue(any("Test Garlic Noodles" in s.value for s in at.subheader))

            at.text_input(key="history_search").set_value("nonexistent_dish_xyz").run()
            self.assertFalse(at.exception)
            self.assertFalse(any("Test Garlic Noodles" in s.value for s in at.subheader))
        finally:
            db.clear_recipe_history(9999)


if __name__ == "__main__":
    unittest.main()
