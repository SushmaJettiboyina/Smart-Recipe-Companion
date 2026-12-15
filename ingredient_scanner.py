import base64
import io
import json
import os
import re
from typing import Any, Callable, Optional

import streamlit as st
from groq import APIError, AuthenticationError, Groq
from PIL import Image, ImageOps, UnidentifiedImageError

DEFAULT_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")

VISION_MODEL_OPTIONS = {
    "Qwen 3.8 27B (Vision)": "qwen/qwen3.8-27b",
}
if DEFAULT_VISION_MODEL not in VISION_MODEL_OPTIONS.values():
    VISION_MODEL_OPTIONS[f"Custom ({DEFAULT_VISION_MODEL})"] = DEFAULT_VISION_MODEL

MAX_IMAGES_PER_REQUEST = 5


def encode_image_to_data_url(
    image_bytes: bytes, max_dimension: int = 1024, quality: int = 85
) -> str:
    """Validate, orient, resize, and base64-encode an image as a JPEG data URL."""
    if not image_bytes:
        raise ValueError("Uploaded image file is empty.")

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img = ImageOps.exif_transpose(img)

            # Composite transparent images onto a white background before JPEG conversion.
            if img.mode in ("RGBA", "LA") or (
                img.mode == "P" and "transparency" in img.info
            ):
                rgba = img.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[3])
                img = background
            elif img.mode != "RGB":
                img = img.convert("RGB")

            if max(img.size) > max_dimension:
                resampling = getattr(Image, "Resampling", Image).LANCZOS
                img.thumbnail((max_dimension, max_dimension), resampling)

            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=quality, optimize=True)
            encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
            return f"data:image/jpeg;base64,{encoded}"
    except UnidentifiedImageError as exc:
        raise ValueError("Unsupported or corrupted image file.") from exc


def _extract_json_block(text: str) -> Optional[dict[str, Any]]:
    """Attempt to extract a JSON object from raw LLM output."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    if not cleaned:
        return None

    # Strip markdown code fences if present.
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Fallback: find the outermost JSON object substring.
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    return None


def _normalize_ingredient_entry(item: Any) -> Optional[dict[str, str]]:
    """Normalize either a dict or plain string ingredient entry."""
    if isinstance(item, str):
        name = item.strip()
        if not name:
            return None
        return {
            "name": name,
            "category": "Other",
            "estimated_quantity": "",
            "confidence": "medium",
        }

    if isinstance(item, dict):
        name = str(item.get("name", "")).strip()
        if not name:
            return None
        confidence = str(item.get("confidence", "medium")).strip().lower()
        if confidence not in {"high", "medium", "low"}:
            confidence = "medium"
        return {
            "name": name,
            "category": str(item.get("category", "Other")).strip() or "Other",
            "estimated_quantity": str(item.get("estimated_quantity", "")).strip(),
            "confidence": confidence,
        }

    return None


def parse_scanner_response(raw_text: str) -> dict[str, Any]:
    """Parse structured ingredient scan output with graceful fallback."""
    data = _extract_json_block(raw_text)
    ingredients: list[dict[str, str]] = []
    seen_names: set[str] = set()
    dish_suggestions: list[str] = []
    notes = ""

    if data is not None:
        raw_ingredients = data.get("ingredients", [])
        if isinstance(raw_ingredients, list):
            for entry in raw_ingredients:
                normalized = _normalize_ingredient_entry(entry)
                if normalized:
                    key = normalized["name"].lower()
                    if key not in seen_names:
                        seen_names.add(key)
                        ingredients.append(normalized)

        raw_dishes = data.get("dish_suggestions", [])
        if isinstance(raw_dishes, list):
            dish_suggestions = [
                str(d).strip() for d in raw_dishes if str(d).strip()
            ][:5]

        notes = str(data.get("notes", "")).strip()
    else:
        # Fallback if the model returned plain lines or comma-separated text.
        for line in raw_text.splitlines():
            cleaned_line = re.sub(r"^[\-\*\d\.\)\s]+", "", line).strip()
            if cleaned_line and len(cleaned_line) <= 60:
                key = cleaned_line.lower()
                if key not in seen_names:
                    seen_names.add(key)
                    ingredients.append(
                        {
                            "name": cleaned_line,
                            "category": "Other",
                            "estimated_quantity": "",
                            "confidence": "medium",
                        }
                    )
        if not ingredients and raw_text.strip():
            notes = raw_text.strip()

    return {
        "ingredients": ingredients,
        "dish_suggestions": dish_suggestions,
        "notes": notes,
    }


def _build_scan_prompt(extra_hint: str = "") -> str:
    hint_block = (
        f"\nAdditional user context: {extra_hint.strip()}\n"
        if extra_hint and extra_hint.strip()
        else ""
    )
    return (
        "You are an expert culinary AI ingredient scanner. Carefully examine the "
        "uploaded food, grocery, pantry, or fridge image(s) and identify all visible "
        "edible ingredients.\n"
        f"{hint_block}"
        "Respond ONLY with valid JSON matching this exact schema:\n"
        "{\n"
        '  "ingredients": [\n'
        "    {\n"
        '      "name": "ingredient name (singular/standard culinary name, e.g. Tomato, Cheddar Cheese)",\n'
        '      "category": "one of: Produce, Protein, Dairy, Grains, Pantry, Spices & Herbs, Condiments, Other",\n'
        '      "estimated_quantity": "brief visual estimate if clear (e.g. 3 whole, ~200g, 1 bottle) or empty string",\n'
        '      "confidence": "high | medium | low"\n'
        "    }\n"
        "  ],\n"
        '  "dish_suggestions": ["2 to 4 realistic dish ideas using these ingredients"],\n'
        '  "notes": "brief helpful note if image is unclear, partially obscured, or contains non-food items; otherwise empty string"\n'
        "}\n"
        "Do not invent ingredients that are not visible. If no food ingredients are visible, "
        'return an empty "ingredients" list and explain briefly in "notes".'
    )


def identify_ingredients_from_images(
    images: list[tuple[str, bytes]],
    api_key: Optional[str],
    model_name: str = DEFAULT_VISION_MODEL,
    extra_hint: str = "",
    client: Optional[Groq] = None,
) -> dict[str, Any]:
    """Send uploaded image(s) to Groq Vision and return normalized ingredient results."""
    if not images:
        raise ValueError("Please upload at least one image to scan.")
    if not api_key and client is None:
        raise ValueError(
            "GROQ_API_KEY is missing. Please configure it in your .env file."
        )

    groq_client = client or Groq(api_key=api_key)
    prompt_text = _build_scan_prompt(extra_hint)

    encoded_urls: list[str] = []
    for filename, img_bytes in images:
        try:
            encoded_urls.append(encode_image_to_data_url(img_bytes))
        except ValueError as exc:
            raise ValueError(f"{filename}: {exc}") from exc

    merged_ingredients: list[dict[str, str]] = []
    seen_names: set[str] = set()
    merged_dishes: list[str] = []
    seen_dishes: set[str] = set()
    notes_parts: list[str] = []

    # Process in chunks of MAX_IMAGES_PER_REQUEST to respect API image limits per call.
    for start_idx in range(0, len(encoded_urls), MAX_IMAGES_PER_REQUEST):
        batch = encoded_urls[start_idx : start_idx + MAX_IMAGES_PER_REQUEST]
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt_text}]
        for url in batch:
            content.append({"type": "image_url", "image_url": {"url": url}})

        completion = groq_client.chat.completions.create(
            model=model_name,
            messages=[{"role": "user", "content": content}],
            temperature=0.1,
            max_tokens=2048,
        )
        raw_content = completion.choices[0].message.content or ""
        parsed = parse_scanner_response(raw_content)

        for item in parsed["ingredients"]:
            key = item["name"].lower()
            if key not in seen_names:
                seen_names.add(key)
                merged_ingredients.append(item)

        for dish in parsed["dish_suggestions"]:
            d_key = dish.lower()
            if d_key not in seen_dishes:
                seen_dishes.add(d_key)
                merged_dishes.append(dish)

        if parsed["notes"]:
            notes_parts.append(parsed["notes"])

    return {
        "ingredients": merged_ingredients,
        "dish_suggestions": merged_dishes[:5],
        "notes": " ".join(notes_parts).strip(),
    }


def merge_ingredient_lists(existing_csv: str, selected_items: list[str]) -> str:
    """Merge new scanned ingredients with existing comma-separated ingredients without duplicates."""
    merged: list[str] = []
    seen: set[str] = set()

    for raw in existing_csv.split(","):
        cleaned = raw.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            merged.append(cleaned)

    for item in selected_items:
        cleaned = item.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            merged.append(cleaned)

    return ", ".join(merged)


def render_ingredient_scanner(
    api_key: Optional[str],
    key_prefix: str = "scanner",
    on_use_ingredients: Optional[Callable[[str, str], None]] = None,
    compact: bool = False,
) -> None:
    """Render the Streamlit AI Ingredient Scanner UI."""
    if not compact:
        st.markdown(
            """
            <div class="hero-banner">
                <div class="hero-badge">📷 Vision AI Scanner</div>
                <h1 class="hero-title">What's in Your Kitchen?</h1>
                <p class="hero-sub">Upload photos of your fridge, pantry, or groceries — AI Vision identifies your ingredients so you can cook right away.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    uploaded_files = st.file_uploader(
        "Upload food or ingredient image(s)",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key=f"{key_prefix}_uploader",
        help="Supports PNG, JPG, JPEG, and WEBP images (fridge, countertop, grocery bag, or dish).",
    )

    if uploaded_files:
        cols_per_row = 3
        for row_start in range(0, len(uploaded_files), cols_per_row):
            cols = st.columns(cols_per_row)
            for idx, col in enumerate(cols):
                file_idx = row_start + idx
                if file_idx < len(uploaded_files):
                    f = uploaded_files[file_idx]
                    with col:
                        st.image(f, caption=f.name, use_column_width=True)

    col_model, col_hint = st.columns([1, 1])
    with col_model:
        selected_label = st.selectbox(
            "Vision Model",
            options=list(VISION_MODEL_OPTIONS.keys()),
            key=f"{key_prefix}_model",
        )
        selected_model = VISION_MODEL_OPTIONS[selected_label]
    with col_hint:
        extra_hint = st.text_input(
            "Optional Scan Hint",
            placeholder="e.g., focus on spices & veggies",
            key=f"{key_prefix}_hint",
        )

    scan_clicked = st.button(
        "🔍 Scan Ingredients",
        type="primary",
        disabled=not uploaded_files,
        use_container_width=True,
        key=f"{key_prefix}_scan_btn",
    )

    if scan_clicked and uploaded_files:
        image_payloads = [(f.name, f.getvalue()) for f in uploaded_files]
        with st.spinner("Scanning image(s) for ingredients..."):
            try:
                results = identify_ingredients_from_images(
                    images=image_payloads,
                    api_key=api_key,
                    model_name=selected_model,
                    extra_hint=extra_hint,
                )
                st.session_state["scanner_results"] = results
                # Reset per-item checkbox state for fresh scan results.
                for idx, item in enumerate(results["ingredients"]):
                    st.session_state[f"{key_prefix}_chk_{idx}"] = True
            except ValueError as exc:
                st.error(str(exc))
            except AuthenticationError:
                st.error(
                    "Groq API authentication failed. Please check that GROQ_API_KEY in your .env file is valid."
                )
            except APIError as exc:
                st.error(f"Groq Vision API error: {exc}")
            except Exception as exc:
                st.error(f"Unexpected error while scanning image(s): {exc}")

    results = st.session_state.get("scanner_results")
    if not results:
        return

    with st.container(border=True):
        st.subheader("Detected Ingredients")

        if results.get("notes"):
            if results["ingredients"]:
                st.info(results["notes"])
            else:
                st.warning(results["notes"])

        ingredients = results.get("ingredients", [])
        selected_ingredients: list[str] = []

        if ingredients:
            confidence_badge = {"high": "🟢", "medium": "🟡", "low": "🟠"}
            cols = st.columns(2)
            for idx, item in enumerate(ingredients):
                qty = f" — {item['estimated_quantity']}" if item["estimated_quantity"] else ""
                badge = confidence_badge.get(item["confidence"], "🟡")
                label = f"{badge} **{item['name']}** ({item['category']}){qty}"
                with cols[idx % 2]:
                    chk_key = f"{key_prefix}_chk_{idx}"
                    st.session_state.setdefault(chk_key, True)
                    checked = st.checkbox(label, key=chk_key)
                    if checked:
                        selected_ingredients.append(item["name"])
        else:
            st.info("No ingredients detected. Try a clearer, well-lit photo or add items below.")

        extra_manual = st.text_input(
            "Add any missed ingredients (comma-separated)",
            placeholder="e.g., olive oil, garlic, salt",
            key=f"{key_prefix}_extra_manual",
        )
        if extra_manual.strip():
            for raw in extra_manual.split(","):
                cleaned = raw.strip()
                if cleaned and cleaned.lower() not in {s.lower() for s in selected_ingredients}:
                    selected_ingredients.append(cleaned)

        dish_suggestions = results.get("dish_suggestions", [])
        chosen_dish = ""
        if dish_suggestions:
            dish_choice = st.selectbox(
                "Suggested Dish Ideas (optional)",
                options=["Keep current / decide later"] + dish_suggestions,
                key=f"{key_prefix}_dish_choice",
            )
            if dish_choice != "Keep current / decide later":
                chosen_dish = dish_choice

        existing_ingredients = st.session_state.get("available_ingredients_input", "").strip()
        append_mode = False
        if existing_ingredients:
            append_mode = st.checkbox(
                "Append to my existing ingredients list",
                value=True,
                key=f"{key_prefix}_append_mode",
            )

        btn_label = (
            "✅ Apply Scanned Ingredients"
            if compact
            else "🍳 Use Ingredients in Recipe Generator"
        )
        if st.button(
            btn_label,
            type="primary",
            use_container_width=True,
            disabled=not selected_ingredients,
            key=f"{key_prefix}_apply_btn",
        ):
            if append_mode and existing_ingredients:
                final_csv = merge_ingredient_lists(existing_ingredients, selected_ingredients)
            else:
                final_csv = ", ".join(selected_ingredients)

            if on_use_ingredients:
                on_use_ingredients(final_csv, chosen_dish)
