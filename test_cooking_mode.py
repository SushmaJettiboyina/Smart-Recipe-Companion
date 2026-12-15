import unittest

from cooking_mode import extract_step_durations, parse_recipe_for_cooking


SAMPLE_RECIPE = """**Preparation Time:**
30 minutes

**Difficulty:**
Beginner

**Ingredients:**
- 200 g chicken breast
- 1 cup white rice
- 2 tbsp fresh mint

**Kitchen Tools Needed:**
- Saucepan
- Frying pan

**Instructions:**

1. **Cook the rice**
   - Rinse the rice under cold water.
   - Simmer 12–15 minutes until tender, then rest for 5 minutes.

2. **Cook the chicken**
   - Sear chicken for 6 minutes until golden.

3. **Combine and serve**
   - Toss with mint and serve warm.

**Macros:**
Total Calories: 640 kcal
"""


class CookingModeTests(unittest.TestCase):
    def test_extract_step_durations(self):
        self.assertEqual(
            extract_step_durations("Simmer 12–15 minutes until tender, then rest 5 mins."),
            [
                {"label": "12–15 min", "seconds": 720},
                {"label": "5 min", "seconds": 300},
            ],
        )
        self.assertEqual(
            extract_step_durations("Bake for 1 hour 15 minutes and broil 45 seconds."),
            [
                {"label": "1 hr 15 min", "seconds": 4500},
                {"label": "45 sec", "seconds": 45},
            ],
        )

    def test_parse_recipe_for_cooking_extracts_sections_and_steps(self):
        parsed = parse_recipe_for_cooking(SAMPLE_RECIPE)
        self.assertEqual(parsed["prep_time"], "30 minutes")
        self.assertEqual(parsed["difficulty"], "Beginner")
        self.assertEqual(
            parsed["ingredients"],
            ["200 g chicken breast", "1 cup white rice", "2 tbsp fresh mint"],
        )
        self.assertEqual(parsed["tools"], ["Saucepan", "Frying pan"])
        self.assertEqual(len(parsed["steps"]), 3)
        self.assertEqual(parsed["steps"][0]["title"], "Cook the rice")
        self.assertEqual(
            parsed["steps"][0]["durations"],
            [
                {"label": "12–15 min", "seconds": 720},
                {"label": "5 min", "seconds": 300},
            ],
        )
        self.assertEqual(parsed["steps"][1]["durations"], [{"label": "6 min", "seconds": 360}])
        self.assertEqual(parsed["steps"][2]["durations"], [])
        self.assertNotIn("Total Calories", parsed["steps"][2]["body"])

    def test_parse_unnumbered_bullet_steps_and_step_prefix(self):
        alt_recipe = """Ingredients:
- 2 eggs

Instructions:
Step 1: Whisk eggs for 30 seconds.
Step 2: Cook in pan for 2 minutes.
"""
        parsed = parse_recipe_for_cooking(alt_recipe)
        self.assertEqual(len(parsed["steps"]), 2)
        self.assertEqual(parsed["steps"][0]["number"], 1)
        self.assertEqual(parsed["steps"][0]["durations"], [{"label": "30 sec", "seconds": 30}])
        self.assertEqual(parsed["steps"][1]["durations"], [{"label": "2 min", "seconds": 120}])

    def test_streamlit_cooking_mode_navigation_and_checklists(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file("main.py", default_timeout=15).run()
        at.session_state["logged_in"] = True
        at.session_state["user"] = "chef@example.com"
        at.session_state["user_id"] = 1
        at.session_state["last_recipe"] = SAMPLE_RECIPE
        at.run()
        self.assertFalse(at.exception)

        at.radio(key="recipe_view_mode").set_value("👨‍🍳 Step-by-Step Cooking Mode").run()
        self.assertFalse(at.exception)
        self.assertFalse(at.warning)
        self.assertTrue(any("Step 1 of 3" in s.value for s in at.subheader))

        # Check first ingredient prep box and advance to Step 2 via Mark Done & Next.
        done_btn = [b for b in at.button if "Mark Done" in b.label][0]
        done_btn.click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Step 2 of 3" in s.value for s in at.subheader))

        # Navigate back to Step 1 via Previous.
        prev_btn = [b for b in at.button if "Previous" in b.label][0]
        prev_btn.click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Step 1 of 3" in s.value for s in at.subheader))


if __name__ == "__main__":
    unittest.main()
