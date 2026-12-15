import base64
import io
import json
import unittest
from types import SimpleNamespace

from PIL import Image

from ingredient_scanner import (
    encode_image_to_data_url,
    identify_ingredients_from_images,
    merge_ingredient_lists,
    parse_scanner_response,
)


def _make_test_image_bytes(mode="RGB", size=(100, 80), fmt="PNG"):
    img = Image.new(mode, size, color=(220, 60, 40, 128) if "A" in mode else (220, 60, 40))
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


class _FakeCompletions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.responses.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class _FakeGroqClient:
    def __init__(self, responses):
        self.chat = SimpleNamespace(completions=_FakeCompletions(responses))


class IngredientScannerTests(unittest.TestCase):
    def test_encode_image_resizes_and_handles_rgba(self):
        large_rgba = _make_test_image_bytes(mode="RGBA", size=(2048, 1024), fmt="PNG")
        data_url = encode_image_to_data_url(large_rgba, max_dimension=512)
        self.assertTrue(data_url.startswith("data:image/jpeg;base64,"))

        decoded = base64.b64decode(data_url.split(",", 1)[1])
        with Image.open(io.BytesIO(decoded)) as out_img:
            self.assertEqual(out_img.format, "JPEG")
            self.assertEqual(out_img.mode, "RGB")
            self.assertLessEqual(max(out_img.size), 512)

    def test_encode_image_rejects_invalid_bytes(self):
        with self.assertRaises(ValueError):
            encode_image_to_data_url(b"not-an-image")
        with self.assertRaises(ValueError):
            encode_image_to_data_url(b"")

    def test_parse_scanner_response_handles_fenced_json_and_dedupes(self):
        raw = """Here are the items found:
```json
{
  "ingredients": [
    {"name": "Tomato", "category": "Produce", "estimated_quantity": "3 whole", "confidence": "high"},
    {"name": "tomato", "category": "Produce", "estimated_quantity": "", "confidence": "low"},
    {"name": "Mozzarella", "category": "Dairy", "estimated_quantity": "200g", "confidence": "medium"}
  ],
  "dish_suggestions": ["Caprese Salad", "Margherita Flatbread"],
  "notes": ""
}
```
"""
        parsed = parse_scanner_response(raw)
        self.assertEqual(len(parsed["ingredients"]), 2)
        self.assertEqual(parsed["ingredients"][0]["name"], "Tomato")
        self.assertEqual(parsed["ingredients"][1]["name"], "Mozzarella")
        self.assertEqual(parsed["dish_suggestions"], ["Caprese Salad", "Margherita Flatbread"])
        self.assertEqual(parsed["notes"], "")

    def test_parse_scanner_response_fallback_lines(self):
        raw = "- Spinach\n- Garlic\n- Olive Oil"
        parsed = parse_scanner_response(raw)
        names = [item["name"] for item in parsed["ingredients"]]
        self.assertEqual(names, ["Spinach", "Garlic", "Olive Oil"])

    def test_identify_ingredients_batches_over_five_images_and_merges(self):
        img_bytes = _make_test_image_bytes(mode="RGB", size=(200, 200), fmt="JPEG")
        images = [(f"img_{i}.jpg", img_bytes) for i in range(6)]

        batch1_resp = json.dumps(
            {
                "ingredients": [
                    {"name": "Egg", "category": "Protein", "estimated_quantity": "6", "confidence": "high"},
                    {"name": "Milk", "category": "Dairy", "estimated_quantity": "1 carton", "confidence": "high"},
                ],
                "dish_suggestions": ["Omelette"],
                "notes": "",
            }
        )
        batch2_resp = json.dumps(
            {
                "ingredients": [
                    {"name": "milk", "category": "Dairy", "estimated_quantity": "", "confidence": "medium"},
                    {"name": "Spinach", "category": "Produce", "estimated_quantity": "1 bunch", "confidence": "high"},
                ],
                "dish_suggestions": ["Spinach Frittata", "Omelette"],
                "notes": "Lighting is dim on photo 6.",
            }
        )

        fake_client = _FakeGroqClient([batch1_resp, batch2_resp])
        result = identify_ingredients_from_images(
            images=images,
            api_key="dummy-key",
            client=fake_client,
        )

        self.assertEqual(len(fake_client.chat.completions.calls), 2)
        self.assertEqual([i["name"] for i in result["ingredients"]], ["Egg", "Milk", "Spinach"])
        self.assertEqual(result["dish_suggestions"], ["Omelette", "Spinach Frittata"])
        self.assertEqual(result["notes"], "Lighting is dim on photo 6.")

    def test_merge_ingredient_lists(self):
        merged = merge_ingredient_lists("tomato, Basil, garlic", ["basil", "Mozzarella", "Olive Oil"])
        self.assertEqual(merged, "tomato, Basil, garlic, Mozzarella, Olive Oil")

    def test_streamlit_scanner_to_recipe_flow(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file("main.py", default_timeout=15).run()
        self.assertFalse(at.exception)

        at.session_state["logged_in"] = True
        at.session_state["user"] = "test@example.com"
        at.session_state["user_id"] = 1
        at.run()
        self.assertFalse(at.exception)

        at.sidebar.radio(key="nav_page").set_value("AI Ingredient Scanner").run()
        self.assertFalse(at.exception)

        at.session_state["scanner_results"] = {
            "ingredients": [
                {
                    "name": "Tomato",
                    "category": "Produce",
                    "estimated_quantity": "2",
                    "confidence": "high",
                },
                {
                    "name": "Basil",
                    "category": "Spices & Herbs",
                    "estimated_quantity": "1 bunch",
                    "confidence": "medium",
                },
            ],
            "dish_suggestions": ["Tomato Basil Pasta"],
            "notes": "",
        }
        at.run()
        self.assertFalse(at.exception)

        at.selectbox(key="scanner_page_dish_choice").set_value("Tomato Basil Pasta")
        at.button(key="scanner_page_apply_btn").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.sidebar.radio(key="nav_page").value, "Generate Recipe")
        self.assertEqual(at.text_area(key="available_ingredients_input").value, "Tomato, Basil")
        self.assertEqual(at.text_input(key="dish_type_input").value, "Tomato Basil Pasta")


if __name__ == "__main__":
    unittest.main()
