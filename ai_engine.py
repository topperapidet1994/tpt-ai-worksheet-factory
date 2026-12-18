import json
import re
from google import genai
from google.genai import types

MODEL_FALLBACKS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]

ALL_MECHANICS = [
    "pattern_seq",
    "pattern_missing",
    "pattern_odd",
    "count",
    "compare_pair",
    "add_pair",
    "sub_pair",
    "missing_part",
    "skip_count",
    "odd_even",
]

ALLOWED_ANSWER_STYLES = [
    "inline_box",
    "center_badge",
    "sequence_slot",
    "choice_pills",
    "bottom_tray",
]

ASSET_FIXES = {
    "lama": "llama",
    "leo": "lion",
    "rhinocero": "rhinoceros",
    "rhinoceros": "rhinoceros",
    "sloths": "sloth",
    "birds": "bird",
    "apples": "apple",
}


def _clean_asset_name(name: str) -> str:
    val = re.sub(r"\.[^.]+$", "", (name or "").strip().lower())
    val = re.sub(r"[_-]+", " ", val)
    val = " ".join(val.split()).strip()
    if val in ASSET_FIXES:
        return ASSET_FIXES[val]
    if val.endswith("s") and len(val) > 3 and not val.endswith(("ss", "us", "is")):
        singular = val[:-1]
        return ASSET_FIXES.get(singular, singular)
    return val or "lion"


def _extract_json(raw_text: str) -> dict:
    txt = (raw_text or "").strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", txt, flags=re.S)
    if fence:
        txt = fence.group(1)
    else:
        start = txt.find("{")
        end = txt.rfind("}")
        if start != -1 and end != -1 and end > start:
            txt = txt[start : end + 1]
    txt = re.sub(r",\s*([}\]])", r"\1", txt)
    parsed = json.loads(txt)
    return parsed if isinstance(parsed, dict) else {}


def _default_answer_style_for_mechanic(mech: str) -> str:
    if mech in ("pattern_seq", "pattern_missing"):
        return "sequence_slot"
    if mech == "pattern_odd":
        return "choice_pills"
    if mech == "compare_pair":
        return "center_badge"
    if mech in ("add_pair", "sub_pair", "missing_part"):
        return "inline_box"
    return "bottom_tray"


def _fallback_spec(topic: str, grade: str, difficulty: str) -> dict:
    t = (topic or "Math Practice").strip()
    low = t.lower()
    if any(k in low for k in ("pattern", "sequence", "repeat", "แพทเทิร์น", "แบบรูป")):
        mechanics = ["pattern_seq", "pattern_missing", "pattern_odd"]
        activities = [
            {"title": "Train Car Rule", "mechanic": "pattern_seq", "answer_style": "sequence_slot", "twist": "Spot the repeating train"},
            {"title": "Mystery Gap", "mechanic": "pattern_missing", "answer_style": "sequence_slot", "twist": "Restore the missing link"},
            {"title": "Odd Buddy Out", "mechanic": "pattern_odd", "answer_style": "choice_pills", "twist": "Find the rule breaker"},
        ]
    elif any(k in low for k in ("sub", "minus", "take", "ลบ")):
        mechanics = ["sub_pair", "missing_part", "compare_pair"]
        activities = [
            {"title": "Vanishing Crew", "mechanic": "sub_pair", "answer_style": "inline_box", "twist": "Cross out and check leftover"},
            {"title": "Secret Part", "mechanic": "missing_part", "answer_style": "inline_box", "twist": "Find how many left"},
            {"title": "Leftover Duel", "mechanic": "compare_pair", "answer_style": "center_badge", "twist": "Compare two remainders"},
        ]
    elif any(k in low for k in ("add", "plus", "sum", "บวก")):
        mechanics = ["add_pair", "missing_part", "count"]
        activities = [
            {"title": "Team Up Totals", "mechanic": "add_pair", "answer_style": "inline_box", "twist": "Combine two squads"},
            {"title": "Missing Partner", "mechanic": "missing_part", "answer_style": "inline_box", "twist": "Complete the target sum"},
            {"title": "Squad Tally", "mechanic": "count", "answer_style": "bottom_tray", "twist": "Count the combined group"},
        ]
    elif any(k in low for k in ("compare", "greater", "less", "more", "order", "เปรียบเทียบ")):
        mechanics = ["compare_pair", "count", "missing_part"]
        activities = [
            {"title": "Balance Bridge", "mechanic": "compare_pair", "answer_style": "center_badge", "twist": "Pick >, <, or ="},
            {"title": "Crowd Check", "mechanic": "count", "answer_style": "bottom_tray", "twist": "Count before comparing"},
            {"title": "Gap Finder", "mechanic": "missing_part", "answer_style": "inline_box", "twist": "How much to match"},
        ]
    else:
        mechanics = ["count", "pattern_seq", "compare_pair"]
        activities = [
            {"title": "Field Spotter", "mechanic": "count", "answer_style": "bottom_tray", "twist": "Count with a twist"},
            {"title": "Trail Rhythm", "mechanic": "pattern_seq", "answer_style": "sequence_slot", "twist": "Predict the next trail sign"},
            {"title": "Side-by-Side", "mechanic": "compare_pair", "answer_style": "center_badge", "twist": "Compare two zones"},
        ]

    blueprints = []
    for i in range(10):
        act = activities[i % len(activities)]
        blueprints.append({
            "mechanic": act["mechanic"],
            "answer_style": act["answer_style"],
            "activity_title": act["title"],
            "style": f"creative_{(i % 4) + 1}",
            "layout": "compact_3x4" if i % 3 == 2 else "grid_2x6",
        })

    return {
        "topic": t,
        "grade": grade,
        "difficulty": difficulty,
        "domain": t,
        "theme_hook": f"Playful {t} Expedition",
        "activities": activities,
        "mechanics": mechanics,
        "visual_mode": "topic_driven",
        "page_blueprints": blueprints,
        "page_plan": [b["mechanic"] for b in blueprints],
        "worksheet_header_title": t,
        "student_instructions": f"Explore the {t} challenges and fill each answer slot neatly.",
        "tpt_title": f"{t} Worksheets | {grade}",
        "tpt_subtitle": f"Creative Printable US Letter Pack ({difficulty})",
        "tpt_description": f"Inventive {t} worksheets for {grade} with varied slots and answer keys.",
        "sample_questions": [],
    }


def _normalize_design(data: dict, topic: str, grade: str, difficulty: str) -> dict:
    base = _fallback_spec(topic, grade, difficulty)
    data = data if isinstance(data, dict) else {}

    raw_activities = data.get("activities")
    clean_activities = []
    if isinstance(raw_activities, list):
        for act in raw_activities[:6]:
            if not isinstance(act, dict):
                continue
            mech = re.sub(r"[^a-z0-9_]+", "_", str(act.get("mechanic") or "").strip().lower()).strip("_")
            if mech not in ALL_MECHANICS:
                mech = base["mechanics"][len(clean_activities) % len(base["mechanics"])]
            style = str(act.get("answer_style") or _default_answer_style_for_mechanic(mech)).strip().lower()
            if style not in ALLOWED_ANSWER_STYLES:
                style = _default_answer_style_for_mechanic(mech)
            clean_activities.append({
                "title": str(act.get("title") or f"Activity {len(clean_activities) + 1}").strip(),
                "mechanic": mech,
                "answer_style": style,
                "twist": str(act.get("twist") or "").strip(),
            })
    if clean_activities:
        base["activities"] = clean_activities
        base["mechanics"] = [a["mechanic"] for a in clean_activities[:4]]

    mechanics = data.get("mechanics")
    if isinstance(mechanics, list) and mechanics:
        valid_mech = [
            m for m in (
                re.sub(r"[^a-z0-9_]+", "_", str(x).strip().lower()).strip("_")
                for x in mechanics
            )
            if m in ALL_MECHANICS
        ]
        if valid_mech:
            base["mechanics"] = valid_mech[:6]

    blueprints = data.get("page_blueprints")
    if isinstance(blueprints, list) and blueprints:
        norm_bp = []
        for i, bp in enumerate(blueprints[:20]):
            if not isinstance(bp, dict):
                continue
            act_fallback = base["activities"][i % len(base["activities"])]
            mech = re.sub(r"[^a-z0-9_]+", "_", str(bp.get("mechanic") or act_fallback["mechanic"]).strip().lower()).strip("_")
            if mech not in ALL_MECHANICS:
                mech = act_fallback["mechanic"]
            ans_style = str(bp.get("answer_style") or act_fallback["answer_style"]).strip().lower()
            if ans_style not in ALLOWED_ANSWER_STYLES:
                ans_style = _default_answer_style_for_mechanic(mech)
            layout = str(bp.get("layout") or ("compact_3x4" if i % 3 == 2 else "grid_2x6")).strip()
            norm_bp.append({
                "mechanic": mech,
                "answer_style": ans_style,
                "activity_title": str(bp.get("activity_title") or act_fallback["title"]).strip(),
                "style": str(bp.get("style") or f"creative_{(i % 4) + 1}"),
                "layout": layout,
            })
        if norm_bp:
            base["page_blueprints"] = norm_bp
            base["page_plan"] = [b["mechanic"] for b in norm_bp]

    for key in (
        "worksheet_header_title",
        "student_instructions",
        "tpt_title",
        "tpt_subtitle",
        "tpt_description",
        "domain",
        "theme_hook",
    ):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            base[key] = val.strip()

    if isinstance(data.get("sample_questions"), list):
        base["sample_questions"] = data["sample_questions"][:12]

    return base


def _call_gemini_json(api_key: str, model: str, prompt: str, status_callback=None, temperature: float = 0.85) -> dict:
    client = genai.Client(api_key=api_key)
    candidates = [model] + [m for m in MODEL_FALLBACKS if m != model]
    last_err = None

    for m in candidates:
        try:
            if status_callback:
                status_callback(f"กำลังเรียกโมเดล {m}...")
            resp = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    max_output_tokens=1800,
                    temperature=temperature,
                ),
            )
            return _extract_json(resp.text or "{}")
        except Exception as e:
            last_err = e
            continue

    raise RuntimeError(f"เรียก Gemini ไม่สำเร็จ: {last_err}")


def analyze_and_design_tpt(
    api_key: str,
    topic: str,
    grade: str,
    difficulty: str,
    model: str = "gemini-3.5-flash-lite",
    status_callback=None,
    asset_names: list[str] | None = None,
    category_label: str = "",
) -> dict:
    assets_hint = ", ".join(_clean_asset_name(n) for n in (asset_names or [])[:12])
    prompt = (
        "You are an imaginative Teachers Pay Teachers curriculum designer.\n"
        f"Topic: \"{topic}\" | Grade: \"{grade}\" | Difficulty: \"{difficulty}\"\n"
        f"Available visual assets ({category_label}): {assets_hint or 'generic icons'}\n"
        "Invent a playful theme_hook and 3-4 distinct creative activities with varied answer slots.\n"
        "Return strict JSON:\n"
        "- domain (short topic category)\n"
        "- theme_hook (creative hook, e.g. 'Midnight Zoo Train')\n"
        "- worksheet_header_title (catchy, concise title)\n"
        "- student_instructions (1 short clear sentence)\n"
        "- activities (array of 3-4 objects: {title, mechanic, answer_style, twist})\n"
        "  where mechanic is in [pattern_seq, pattern_missing, pattern_odd, count, compare_pair, add_pair, sub_pair, missing_part, skip_count, odd_even]\n"
        "  and answer_style is in [inline_box, center_badge, sequence_slot, choice_pills, bottom_tray]\n"
        "- page_blueprints (array of 10 objects: {mechanic, answer_style, activity_title, style, layout})\n"
        "- tpt_title, tpt_subtitle, tpt_description\n"
        "- sample_questions (array of 6 objects: {q, a, kind, vals})"
    )
    raw = _call_gemini_json(api_key, model, prompt, status_callback=status_callback, temperature=0.88)
    return _normalize_design(raw, topic, grade, difficulty)


def revise_design_tpt(
    api_key: str,
    design_data: dict,
    edit_note: str,
    model: str = "gemini-3.5-flash-lite",
) -> dict:
    design_data = design_data if isinstance(design_data, dict) else {}
    prompt = (
        "Reimagine this worksheet design JSON with fresh creativity while strictly obeying the edit note.\n"
        f"Edit note: {edit_note}\n"
        f"Current JSON: {json.dumps(design_data, ensure_ascii=False)}"
    )
    raw = _call_gemini_json(api_key, model, prompt, temperature=0.8)
    return _normalize_design(
        raw,
        topic=str(design_data.get("topic") or design_data.get("worksheet_header_title") or "Math Practice"),
        grade=str(design_data.get("grade") or "Kindergarten (อนุบาล)"),
        difficulty=str(design_data.get("difficulty") or "Easy / Beginner"),
    )


def generate_bulk_pages(
    api_key: str,
    design_data: dict,
    num_pages: int,
    model: str = "gemini-3.5-flash-lite",
    variety_mode: str = "Balanced Variety",
    visual_mode: str | None = None,
    asset_names: list[str] | None = None,
    category_label: str = "general",
    exclude_questions: set | list | None = None,
    seed: int | None = None,
) -> list[dict]:
    from generator_engine import generate_pages_python

    design_data = design_data if isinstance(design_data, dict) else {}
    return generate_pages_python(
        design_data,
        num_pages=num_pages,
        seed=seed,
        grade=str(design_data.get("grade") or "Kindergarten (อนุบาล)"),
        variety_mode=variety_mode,
        visual_mode=visual_mode or str(design_data.get("visual_mode") or "topic_driven"),
        asset_names=asset_names,
        category_label=category_label,
        exclude_questions=exclude_questions,
    )
