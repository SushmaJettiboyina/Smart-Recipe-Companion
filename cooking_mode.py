import hashlib
import json
import re
from typing import Any

import streamlit as st
import streamlit.components.v1 as components


_SECTION_HEADER_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:\*{1,2})?"
    r"(Preparation\s*Time|Prep\s*Time|Difficulty|Ingredients|Kitchen\s*Tools\s*(?:Needed)?|"
    r"Tools\s*(?:Needed)?|Equipment|Instructions|Directions|Method|Steps|"
    r"Macros(?:\s*\([^)]*\))?|Nutrition(?:\s*Facts)?|Notes|Tips)"
    r"\s*:?\s*(?:\*{1,2})?\s*:?\s*(.*)$",
    re.IGNORECASE,
)

_NUMBERED_STEP_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:\*{1,2})?(?:Step\s+)?(\d+)[\.\):]\s*(?:\*{1,2})?\s*(.*)$",
    re.IGNORECASE,
)

_BULLET_RE = re.compile(r"^\s*[-*•]\s+(.*)$")

_DURATION_RE = re.compile(
    r"(?P<num1>\d+(?:\.\d+)?)\s*(?:[-–—to]+\s*(?P<num2>\d+(?:\.\d+)?)\s*)?"
    r"(?P<unit>hours?|hrs?|hr|minutes?|mins?|min|seconds?|secs?|sec)\b",
    re.IGNORECASE,
)


def _canonical_section(name: str) -> str:
    lowered = name.lower().strip()
    if "ingredient" in lowered:
        return "ingredients"
    if "tool" in lowered or "equipment" in lowered:
        return "tools"
    if any(k in lowered for k in ("instruction", "direction", "method", "step")):
        return "instructions"
    if "prep" in lowered:
        return "prep_time"
    if "difficulty" in lowered:
        return "difficulty"
    if "macro" in lowered or "nutrition" in lowered:
        return "macros"
    return "other"


def _strip_bold(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("**") and cleaned.endswith("**") and len(cleaned) > 4:
        cleaned = cleaned[2:-2].strip()
    return cleaned.strip("*").strip()


def extract_step_durations(step_text: str) -> list[dict[str, Any]]:
    """Extract cooking timer durations (e.g., '12–15 minutes', '30 seconds') from step text."""
    durations: list[dict[str, Any]] = []
    seen_seconds: set[int] = set()
    compound_spans: list[tuple[int, int]] = []

    # Check compound hour + minute expressions first (e.g., "1 hour 15 minutes").
    compound_re = re.compile(
        r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr)\s*(?:and\s+)?(\d+(?:\.\d+)?)\s*(?:minutes?|mins?|min)\b",
        re.IGNORECASE,
    )
    for match in compound_re.finditer(step_text):
        hrs = float(match.group(1))
        mins = float(match.group(2))
        total_secs = int(round(hrs * 3600 + mins * 60))
        if total_secs > 0 and total_secs not in seen_seconds:
            seen_seconds.add(total_secs)
            compound_spans.append(match.span())
            durations.append(
                {
                    "label": f"{match.group(1)} hr {match.group(2)} min",
                    "seconds": total_secs,
                }
            )

    for match in _DURATION_RE.finditer(step_text):
        m_start, m_end = match.span()
        if any(not (m_end <= c_start or m_start >= c_end) for c_start, c_end in compound_spans):
            continue
        num1 = float(match.group("num1"))
        num2 = match.group("num2")
        unit = match.group("unit").lower()

        if unit.startswith("h"):
            multiplier = 3600
            short_unit = "hr"
        elif unit.startswith("m"):
            multiplier = 60
            short_unit = "min"
        else:
            multiplier = 1
            short_unit = "sec"

        seconds = int(round(num1 * multiplier))
        if seconds <= 0:
            continue

        num1_disp = str(int(num1)) if num1.is_integer() else match.group("num1")
        if num2:
            num2_f = float(num2)
            num2_disp = str(int(num2_f)) if num2_f.is_integer() else num2
            label = f"{num1_disp}–{num2_disp} {short_unit}"
        else:
            label = f"{num1_disp} {short_unit}"

        if seconds not in seen_seconds:
            seen_seconds.add(seconds)
            durations.append({"label": label, "seconds": seconds})

    return durations


def parse_recipe_for_cooking(recipe_text: str) -> dict[str, Any]:
    """Parse structured sections, ingredients, tools, and numbered steps from a recipe."""
    ingredients: list[str] = []
    tools: list[str] = []
    steps: list[dict[str, Any]] = []
    prep_time = ""
    difficulty = ""

    current_section: str = ""
    current_step: dict[str, Any] | None = None
    unnumbered_step_idx = 0

    def _flush_step() -> None:
        nonlocal current_step
        if current_step is not None:
            body_text = "\n".join(current_step["lines"]).strip()
            combined = f"{current_step['title']}\n{body_text}".strip()
            current_step["body"] = body_text
            current_step["durations"] = extract_step_durations(combined)
            steps.append(
                {
                    "number": current_step["number"],
                    "title": current_step["title"],
                    "body": current_step["body"],
                    "durations": current_step["durations"],
                }
            )
            current_step = None

    for raw_line in (recipe_text or "").splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            if current_step is not None and current_step["lines"]:
                current_step["lines"].append("")
            continue

        header_match = _SECTION_HEADER_RE.match(stripped)
        if header_match:
            _flush_step()
            current_section = _canonical_section(header_match.group(1))
            inline_rest = header_match.group(2).strip()
            if inline_rest:
                if current_section == "prep_time":
                    prep_time = inline_rest
                elif current_section == "difficulty":
                    difficulty = inline_rest
            continue

        if current_section == "prep_time" and not prep_time:
            prep_time = stripped
        elif current_section == "difficulty" and not difficulty:
            difficulty = stripped
        elif current_section == "ingredients":
            bullet = _BULLET_RE.match(stripped)
            item = bullet.group(1).strip() if bullet else stripped
            if item:
                ingredients.append(item)
        elif current_section == "tools":
            bullet = _BULLET_RE.match(stripped)
            item = bullet.group(1).strip() if bullet else stripped
            if item:
                tools.append(item)
        elif current_section == "instructions":
            step_match = _NUMBERED_STEP_RE.match(line)
            if step_match:
                _flush_step()
                step_num = int(step_match.group(1))
                rest = step_match.group(2).strip()
                # If the line is e.g. "**Cook the rice**" -> title; if full sentence -> body.
                if rest and len(rest) <= 70 and not rest.endswith("."):
                    title = _strip_bold(rest)
                    initial_lines: list[str] = []
                else:
                    title = ""
                    initial_lines = [rest] if rest else []
                current_step = {
                    "number": step_num,
                    "title": title,
                    "lines": initial_lines,
                }
            elif current_step is not None:
                # Preserve sub-bullets cleanly for markdown rendering.
                sub_line = line.lstrip()
                current_step["lines"].append(sub_line)
            else:
                # Unnumbered bullet or paragraph inside instructions.
                bullet = _BULLET_RE.match(stripped)
                text = bullet.group(1).strip() if bullet else stripped
                unnumbered_step_idx += 1
                steps.append(
                    {
                        "number": unnumbered_step_idx,
                        "title": "",
                        "body": text,
                        "durations": extract_step_durations(text),
                    }
                )

    _flush_step()

    # Fallback if the recipe didn't use a standard "Instructions:" header.
    if not steps and (recipe_text or "").strip():
        for line in recipe_text.splitlines():
            m = _NUMBERED_STEP_RE.match(line)
            if m:
                text = m.group(2).strip()
                steps.append(
                    {
                        "number": int(m.group(1)),
                        "title": "",
                        "body": text,
                        "durations": extract_step_durations(text),
                    }
                )

    return {
        "prep_time": prep_time,
        "difficulty": difficulty,
        "ingredients": ingredients,
        "tools": tools,
        "steps": steps,
    }


def render_timer_widget(durations: list[dict[str, Any]], step_number: int) -> None:
    """Render a non-blocking client-side HTML/JS countdown timer for a cooking step."""
    presets = durations if durations else [
        {"label": "1 min", "seconds": 60},
        {"label": "3 min", "seconds": 180},
        {"label": "5 min", "seconds": 300},
        {"label": "10 min", "seconds": 600},
    ]
    default_seconds = presets[0]["seconds"]
    presets_json = json.dumps(presets)
    has_detected = bool(durations)
    heading = (
        f"⏱️ Step {step_number} Timer"
        if has_detected
        else f"⏱️ Kitchen Timer (Optional for Step {step_number})"
    )

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <style>
        * {{ box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
        body {{ margin: 0; padding: 2px; background: transparent; }}
        .timer-card {{
          background: linear-gradient(135deg, #FFF9F5 0%, #FFF3EB 100%);
          border: 1px solid #F0D9CA;
          border-radius: 14px;
          padding: 14px 16px;
          color: #1F2421;
        }}
        .timer-top {{
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          flex-wrap: wrap;
        }}
        .timer-label {{
          font-size: 13px;
          font-weight: 600;
          color: #7A3B2E;
        }}
        .timer-clock {{
          font-size: 32px;
          font-weight: 700;
          font-variant-numeric: tabular-nums;
          color: #1E2420;
          letter-spacing: 0.03em;
        }}
        .timer-clock.done {{ color: #C03F2D; }}
        .progress-track {{
          width: 100%;
          height: 8px;
          background: #EFE3D9;
          border-radius: 999px;
          overflow: hidden;
          margin: 10px 0 12px 0;
        }}
        .progress-fill {{
          height: 100%;
          width: 100%;
          background: linear-gradient(90deg, #D94E3B, #EE7B54);
          transition: width 0.2s linear;
        }}
        .presets {{
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          margin-bottom: 10px;
        }}
        .preset-btn {{
          border: 1px solid #E5CFC0;
          background: #FFFFFF;
          color: #5E3A2D;
          border-radius: 999px;
          padding: 4px 11px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
        }}
        .preset-btn.active {{
          background: #D94E3B;
          color: #FFFFFF;
          border-color: #D94E3B;
        }}
        .controls {{
          display: flex;
          align-items: center;
          gap: 8px;
          flex-wrap: wrap;
        }}
        .btn {{
          border-radius: 8px;
          padding: 7px 13px;
          font-size: 13px;
          font-weight: 600;
          cursor: pointer;
          border: 1px solid #DECFC2;
          background: #FFFFFF;
          color: #2B2D2F;
        }}
        .btn-primary {{
          background: #D94E3B;
          color: #FFFFFF;
          border-color: #D94E3B;
        }}
        .btn-primary:hover {{ background: #BF3E2C; }}
        .btn:hover {{ border-color: #D94E3B; }}
        .custom-wrap {{
          margin-left: auto;
          display: flex;
          align-items: center;
          gap: 4px;
          font-size: 12px;
          color: #5A626A;
        }}
        .custom-input {{
          width: 54px;
          padding: 5px 6px;
          border-radius: 7px;
          border: 1px solid #DECFC2;
          font-size: 12px;
          text-align: center;
        }}
        .status-msg {{
          margin-top: 8px;
          font-size: 13px;
          font-weight: 600;
          color: #C03F2D;
          display: none;
        }}
      </style>
    </head>
    <body>
      <div class="timer-card">
        <div class="timer-top">
          <div class="timer-label">{heading}</div>
          <div id="clock" class="timer-clock">00:00</div>
        </div>
        <div class="progress-track"><div id="fill" class="progress-fill"></div></div>
        <div id="presets" class="presets"></div>
        <div class="controls">
          <button id="toggleBtn" class="btn btn-primary">▶ Start</button>
          <button id="resetBtn" class="btn">↺ Reset</button>
          <button id="minusBtn" class="btn">-1m</button>
          <button id="plusBtn" class="btn">+1m</button>
          <div class="custom-wrap">
            <input id="customMin" class="custom-input" type="number" min="0" max="300" value="{max(1, default_seconds // 60)}" />
            <span>m</span>
            <button id="setCustomBtn" class="btn">Set</button>
          </div>
        </div>
        <div id="doneMsg" class="status-msg">⏰ Time's up! Ready for the next step.</div>
      </div>

      <script>
        const presets = {presets_json};
        let totalSeconds = {default_seconds};
        let remainingSeconds = totalSeconds;
        let running = false;
        let endTimeMs = null;
        let intervalId = null;

        const clockEl = document.getElementById("clock");
        const fillEl = document.getElementById("fill");
        const toggleBtn = document.getElementById("toggleBtn");
        const resetBtn = document.getElementById("resetBtn");
        const minusBtn = document.getElementById("minusBtn");
        const plusBtn = document.getElementById("plusBtn");
        const presetsEl = document.getElementById("presets");
        const customMinEl = document.getElementById("customMin");
        const setCustomBtn = document.getElementById("setCustomBtn");
        const doneMsg = document.getElementById("doneMsg");

        function formatTime(secs) {{
          const s = Math.max(0, Math.ceil(secs));
          const hrs = Math.floor(s / 3600);
          const mins = Math.floor((s % 3600) / 60);
          const rem = s % 60;
          const pad = (n) => String(n).padStart(2, "0");
          return hrs > 0 ? `${{hrs}}:${{pad(mins)}}:${{pad(rem)}}` : `${{pad(mins)}}:${{pad(rem)}}`;
        }}

        function playChime() {{
          try {{
            const ctx = new (window.AudioContext || window.webkitAudioContext)();
            [0, 0.25, 0.5].forEach((delay) => {{
              const osc = ctx.createOscillator();
              const gain = ctx.createGain();
              osc.type = "sine";
              osc.frequency.value = 880;
              gain.gain.setValueAtTime(0.18, ctx.currentTime + delay);
              gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + delay + 0.2);
              osc.connect(gain);
              gain.connect(ctx.destination);
              osc.start(ctx.currentTime + delay);
              osc.stop(ctx.currentTime + delay + 0.21);
            }});
          }} catch (e) {{}}
        }}

        function render() {{
          clockEl.textContent = formatTime(remainingSeconds);
          const pct = totalSeconds > 0 ? Math.max(0, Math.min(100, (remainingSeconds / totalSeconds) * 100)) : 0;
          fillEl.style.width = pct + "%";
          toggleBtn.textContent = running ? "⏸ Pause" : (remainingSeconds === 0 ? "▶ Restart" : "▶ Start");
          if (remainingSeconds <= 0) {{
            clockEl.classList.add("done");
            doneMsg.style.display = "block";
          }} else {{
            clockEl.classList.remove("done");
            doneMsg.style.display = "none";
          }}
        }}

        function stopTimer() {{
          running = false;
          if (intervalId) {{
            clearInterval(intervalId);
            intervalId = null;
          }}
        }}

        function startTimer() {{
          if (remainingSeconds <= 0) {{
            remainingSeconds = totalSeconds;
          }}
          running = true;
          endTimeMs = Date.now() + remainingSeconds * 1000;
          if (intervalId) clearInterval(intervalId);
          intervalId = setInterval(() => {{
            const left = (endTimeMs - Date.now()) / 1000;
            if (left <= 0) {{
              remainingSeconds = 0;
              stopTimer();
              render();
              playChime();
            }} else {{
              remainingSeconds = left;
              render();
            }}
          }}, 200);
          render();
        }}

        function loadDuration(secs, activeBtn) {{
          stopTimer();
          totalSeconds = Math.max(1, secs);
          remainingSeconds = totalSeconds;
          customMinEl.value = Math.max(1, Math.round(totalSeconds / 60));
          document.querySelectorAll(".preset-btn").forEach((b) => b.classList.remove("active"));
          if (activeBtn) activeBtn.classList.add("active");
          render();
        }}

        presets.forEach((p, idx) => {{
          const btn = document.createElement("button");
          btn.className = "preset-btn" + (idx === 0 ? " active" : "");
          btn.textContent = "⏱️ " + p.label;
          btn.onclick = () => loadDuration(p.seconds, btn);
          presetsEl.appendChild(btn);
        }});

        toggleBtn.onclick = () => {{
          if (running) {{
            remainingSeconds = Math.max(0, (endTimeMs - Date.now()) / 1000);
            stopTimer();
            render();
          }} else {{
            startTimer();
          }}
        }};

        resetBtn.onclick = () => {{
          stopTimer();
          remainingSeconds = totalSeconds;
          render();
        }};

        minusBtn.onclick = () => {{
          const next = Math.max(10, remainingSeconds - 60);
          remainingSeconds = next;
          if (totalSeconds < next) totalSeconds = next;
          if (running) endTimeMs = Date.now() + remainingSeconds * 1000;
          render();
        }};

        plusBtn.onclick = () => {{
          remainingSeconds += 60;
          if (totalSeconds < remainingSeconds) totalSeconds = remainingSeconds;
          if (running) endTimeMs = Date.now() + remainingSeconds * 1000;
          render();
        }};

        setCustomBtn.onclick = () => {{
          const mins = parseFloat(customMinEl.value || "1");
          if (mins > 0) loadDuration(Math.round(mins * 60), null);
        }};

        render();
      </script>
    </body>
    </html>
    """
    components.html(html, height=190)


def render_cooking_mode(
    recipe_text: str, recipe_title: str = "Recipe", key_prefix: str = "cook"
) -> None:
    """Render interactive step-by-step cooking mode with ingredient checklist and timers."""
    parsed = parse_recipe_for_cooking(recipe_text)
    steps = parsed["steps"]

    if not steps:
        st.info("Could not detect numbered steps in this recipe. Showing the full recipe instead.")
        st.markdown(recipe_text)
        return

    recipe_hash = hashlib.md5(recipe_text.encode("utf-8")).hexdigest()[:8]
    state_prefix = f"{key_prefix}_{recipe_hash}"
    step_idx_key = f"{state_prefix}_step_idx"
    done_key = f"{state_prefix}_done_steps"

    if step_idx_key not in st.session_state:
        st.session_state[step_idx_key] = 0
    if done_key not in st.session_state:
        st.session_state[done_key] = set()

    total_steps = len(steps)
    current_idx = max(0, min(st.session_state[step_idx_key], total_steps - 1))
    st.session_state[step_idx_key] = current_idx
    done_steps: set[int] = st.session_state[done_key]

    # Meta summary & Progress Bar (avoid repeating recipe_title since parent card displays it)
    meta_parts = []
    if parsed["prep_time"]:
        meta_parts.append(f"🕒 **Prep:** {parsed['prep_time']}")
    if parsed["difficulty"]:
        meta_parts.append(f"📊 **Difficulty:** {parsed['difficulty']}")
    meta_parts.append(f"✅ **Progress:** {len(done_steps)} / {total_steps} steps done")
    st.markdown("  ·  ".join(meta_parts))

    st.progress((current_idx + 1) / total_steps, text=f"Step {current_idx + 1} of {total_steps}")

    # Compact Step Jump Bar
    if total_steps <= 8:
        jump_cols = st.columns(total_steps)
        for s_idx, j_col in enumerate(jump_cols):
            with j_col:
                marker = "✅" if s_idx in done_steps else ("🔥" if s_idx == current_idx else "")
                btn_label = f"{marker} {s_idx + 1}".strip()
                btn_type = "primary" if s_idx == current_idx else "secondary"
                if st.button(
                    btn_label,
                    type=btn_type,
                    use_container_width=True,
                    key=f"{state_prefix}_jump_{s_idx}",
                ):
                    st.session_state[step_idx_key] = s_idx
                    st.rerun()

    # Full-width Guided Step Card + Timer + Navigation
    step = steps[current_idx]
    is_done = current_idx in done_steps

    with st.container(border=True):
        badge_text = "✅ Completed" if is_done else "🔥 Current Step"
        heading = (
            f"Step {step['number']} of {total_steps}: {step['title']}"
            if step["title"]
            else f"Step {step['number']} of {total_steps}"
        )
        st.caption(badge_text)
        st.subheader(heading)
        if step["body"]:
            st.markdown(step["body"])

        # Timer widget for this step
        render_timer_widget(step["durations"], step["number"])

        # Balanced single-line Navigation Bar
        col_prev, col_done, col_next = st.columns([1, 1.5, 1])
        with col_prev:
            if st.button(
                "⬅️ Previous",
                disabled=current_idx == 0,
                use_container_width=True,
                key=f"{state_prefix}_prev_{current_idx}",
            ):
                st.session_state[step_idx_key] = current_idx - 1
                st.rerun()

        with col_done:
            done_label = (
                "↩️ Unmark Done"
                if is_done
                else ("✅ Mark Done & Next" if current_idx < total_steps - 1 else "✅ Finish Cooking")
            )
            if st.button(
                done_label,
                type="primary",
                use_container_width=True,
                key=f"{state_prefix}_done_btn_{current_idx}",
            ):
                if is_done:
                    done_steps.discard(current_idx)
                else:
                    done_steps.add(current_idx)
                    if current_idx < total_steps - 1:
                        st.session_state[step_idx_key] = current_idx + 1
                st.rerun()

        with col_next:
            if st.button(
                "Next ➡️",
                disabled=current_idx >= total_steps - 1,
                use_container_width=True,
                key=f"{state_prefix}_next_{current_idx}",
            ):
                st.session_state[step_idx_key] = current_idx + 1
                st.rerun()

    if len(done_steps) == total_steps:
        st.success("🎉 All steps completed! Enjoy your meal!")

    # Compact 2-column Ingredient Prep Checklist & Kitchen Tools below the step card
    if parsed["ingredients"] or parsed["tools"]:
        prepped_count = sum(
            1
            for idx in range(len(parsed["ingredients"]))
            if st.session_state.get(f"{state_prefix}_ing_{idx}", False)
        )
        expander_title = (
            f"🥗 Ingredient Prep ({prepped_count}/{len(parsed['ingredients'])} ready)"
            + ("  ·  🍳 Kitchen Tools" if parsed["tools"] else "")
        )
        with st.expander(expander_title, expanded=True):
            if parsed["ingredients"]:
                ing_cols = st.columns(2)
                for idx, item in enumerate(parsed["ingredients"]):
                    ing_key = f"{state_prefix}_ing_{idx}"
                    st.session_state.setdefault(ing_key, False)
                    with ing_cols[idx % 2]:
                        st.checkbox(item, key=ing_key)

            if parsed["tools"]:
                if parsed["ingredients"]:
                    st.markdown("---")
                st.markdown("**🍳 Tools Needed:** " + " · ".join(parsed["tools"]))
