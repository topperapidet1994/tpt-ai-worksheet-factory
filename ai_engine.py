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


def _fallback_spec(topic: str, grade: str, difficulty: str) -> dict:
    t = (topic or "Math Practice").strip()
    low = t.lower()
    if any(k in low for k in ("pattern", "sequence", "repeat", "แพทเทิร์น", "แบบรูป")):
        mechanics = ["pattern_seq", "pattern_missing", "pattern_odd"]
    elif any(k in low for k in ("sub", "minus", "take", "ลบ")):
        mechanics = ["sub_pair", "missing_part", "compare_pair"]
    elif any(k in low for k in ("add", "plus", "sum", "บวก")):
        mechanics = ["add_pair", "missing_part", "count"]
    elif any(k in low for k in ("compare", "greater", "less", "more", "order", "เปรียบเทียบ")):
        mechanics = ["compare_pair", "count", "missing_part"]
    elif any(k in low for k in ("skip", "count by", "นับเพิ่มทีละ")):
        mechanics = ["skip_count", "count", "missing_part"]
    elif any(k in low for k in ("odd", "even", "คู่", "คี่")):
        mechanics = ["odd_even", "compare_pair", "count"]
    else:
        mechanics = ["count", "pattern_seq", "compare_pair"]

    blueprints = [
        {
            "mechanic": mechanics[i % len(mechanics)],
            "style": f"style_{(i % 4) + 1}",
            "layout": "compact_3x4" if i % 3 == 2 else "grid_2x6",
        }
        for i in range(10)
    ]

    return {
        "topic": t,
        "grade": grade,
        "difficulty": difficulty,
        "domain": t,
        "mechanics": mechanics,
        "visual_mode": "topic_driven",
        "page_blueprints": blueprints,
        "page_plan": [b["mechanic"] for b in blueprints],
        "worksheet_header_title": t,
        "student_instructions": f"Complete the {t} activities in each card.",
        "tpt_title": f"{t} Worksheets | {grade}",
        "tpt_subtitle": f"Printable US Letter Pack ({difficulty})",
        "tpt_description": f"Dynamic {t} worksheets for {grade} with answer keys.",
        "sample_questions": [],
    }


def _normalize_design(data: dict, topic: str, grade: str, difficulty: str) -> dict:
    base = _fallback_spec(topic, grade, difficulty)
    data = data if isinstance(data, dict) else {}

    mechanics = data.get("mechanics")
    if isinstance(mechanics, list) and mechanics:
        clean_mech = [
            re.sub(r"[^a-z0-9_]+", "_", str(m).strip().lower()).strip("_")
            for m in mechanics
            if str(m).strip()
        ]
        valid_mech = [m for m in clean_mech if m in ALL_MECHANICS]
        if valid_mech:
            base["mechanics"] = valid_mech[:6]

    blueprints = data.get("page_blueprints")
    if isinstance(blueprints, list) and blueprints:
        norm_bp = []
        for i, bp in enumerate(blueprints[:20]):
            if isinstance(bp, dict):
                mech = re.sub(r"[^a-z0-9_]+", "_", str(bp.get("mechanic") or "").strip().lower()).strip("_")
                if mech not in ALL_MECHANICS:
                    mech = base["mechanics"][i % len(base["mechanics"])]
                layout = str(bp.get("layout") or ("compact_3x4" if i % 3 == 2 else "grid_2x6")).strip()
                norm_bp.append({
                    "mechanic": mech,
                    "style": str(bp.get("style") or f"style_{(i % 4) + 1}"),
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
    ):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            base[key] = val.strip()

    if isinstance(data.get("sample_questions"), list):
        base["sample_questions"] = data["sample_questions"][:12]

    return base


def _call_gemini_json(api_key: str, model: str, prompt: str, status_callback=None) -> dict:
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
                    max_output_tokens=1600,
                    temperature=0.65,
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
        "You are an instructional designer for ANY math/early-learning topic.\n"
        f"Topic: \"{topic}\" | Grade: \"{grade}\" | Difficulty: \"{difficulty}\"\n"
        f"Available visual assets ({category_label}): {assets_hint or 'generic icons'}\n"
        "Infer the exact topic mechanics dynamically (do NOT force counting if the topic is patterns, "
        "skip counting, odd/even, comparison, addition, subtraction, etc.).\n"
        "Return strict JSON:\n"
        "- domain (short topic category)\n"
        "- worksheet_header_title (concise, natural title matching the topic)\n"
        "- student_instructions (1 short clear sentence matching the topic)\n"
        "- mechanics (array of 2-4 from: pattern_seq, pattern_missing, pattern_odd, count, "
        "compare_pair, add_pair, sub_pair, missing_part, skip_count, odd_even)\n"
        "- page_blueprints (array of 10 objects: {mechanic, style, layout})\n"
        "- tpt_title, tpt_subtitle, tpt_description\n"
        "- sample_questions (array of 6 objects: {q, a, kind, vals})"
    )
    raw = _call_gemini_json(api_key, model, prompt, status_callback=status_callback)
    return _normalize_design(raw, topic, grade, difficulty)


def revise_design_tpt(
    api_key: str,
    design_data: dict,
    edit_note: str,
    model: str = "gemini-3.5-flash-lite",
) -> dict:
    design_data = design_data if isinstance(design_data, dict) else {}
    prompt = (
        "Revise this worksheet design JSON so every page and instruction strictly follows "
        "the user's edit note and topic.\n"
        f"Edit note: {edit_note}\n"
        f"Current JSON: {json.dumps(design_data, ensure_ascii=False)}"
    )
    raw = _call_gemini_json(api_key, model, prompt)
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
