import json
import re
from google import genai
from google.genai import types

MODEL_FALLBACKS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]

ALLOWED_VISUAL_MODES = [
    "counting_objects",
    "more_or_less",
    "compare_gt_lt",
    "add_visual",
    "sub_visual",
]


def _infer_visual_mode(topic: str, grade: str = "") -> str:
    t = (topic or "").lower()
    if any(k in t for k in ["count", "counting", "how many", "นับ"]):
        return "counting_objects"
    if any(k in t for k in ["more or less", "fewer", "more than", "less than"]):
        return "more_or_less"
    if any(k in t for k in ["compare", "greater", "equal", "เปรียบเทียบ"]):
        return "compare_gt_lt"
    if any(k in t for k in ["subtract", "subtraction", "minus", "take away", "ลบ"]):
        return "sub_visual"
    if any(k in t for k in ["add", "addition", "plus", "บวก"]):
        return "add_visual"
    g = (grade or "").lower()
    return "counting_objects" if ("kindergarten" in g or "อนุบาล" in g) else "add_visual"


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
    return json.loads(txt)


def _normalize_design(data: dict, topic: str, grade: str, difficulty: str) -> dict:
    inferred_mode = _infer_visual_mode(topic, grade)
    mode = str(data.get("visual_mode", inferred_mode)).strip().lower()
    if mode not in ALLOWED_VISUAL_MODES:
        mode = inferred_mode

    raw_plan = data.get("page_plan")
    page_plan = []
    if isinstance(raw_plan, list):
        for item in raw_plan[:20]:
            m = str(item).strip().lower()
            page_plan.append(m if m in ALLOWED_VISUAL_MODES else mode)
    if not page_plan:
        page_plan = [mode] * 10

    header_title = str(data.get("worksheet_header_title") or f"{(topic.strip() or 'Math Practice')}!").strip()
    instructions = str(
        data.get("student_instructions")
        or ("Count the objects in each box and write the number." if mode == "counting_objects" else "Solve each problem carefully.")
    ).strip()

    sample_q = data.get("sample_questions")
    if not isinstance(sample_q, list) or not sample_q:
        sample_q = [
            {"q": "Count lion:", "a": "3", "kind": "count", "vals": {"asset": "lion", "count": 3}},
            {"q": "Count elephant:", "a": "5", "kind": "count", "vals": {"asset": "elephant", "count": 5}},
        ]

    return {
        "topic": topic,
        "grade": grade,
        "difficulty": difficulty,
        "visual_mode": mode,
        "page_plan": page_plan,
        "worksheet_header_title": header_title,
        "student_instructions": instructions,
        "tpt_title": str(data.get("tpt_title") or f"{topic} Worksheets | {grade}").strip(),
        "tpt_subtitle": str(data.get("tpt_subtitle") or f"Printable US Letter Pack ({difficulty})").strip(),
        "tpt_description": str(data.get("tpt_description") or f"No-prep {topic} worksheets for {grade} with answer keys.").strip(),
        "sample_questions": sample_q[:12],
    }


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
                    max_output_tokens=1400,
                    temperature=0.5,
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
) -> dict:
    inferred_mode = _infer_visual_mode(topic, grade)
    prompt = (
        f"Design a Teachers Pay Teachers worksheet pack for topic=\"{topic}\", "
        f"grade=\"{grade}\", difficulty=\"{difficulty}\".\n"
        f"Default visual_mode must match the topic: \"{inferred_mode}\".\n"
        "Return strict JSON with keys:\n"
        "- worksheet_header_title (short, matching topic)\n"
        "- student_instructions (1-2 short sentences)\n"
        "- visual_mode (one of counting_objects, more_or_less, compare_gt_lt, add_visual, sub_visual)\n"
        "- page_plan (array of 10 visual_mode strings for pages 1..10)\n"
        "- tpt_title, tpt_subtitle, tpt_description\n"
        "- sample_questions (array of 6 objects with q, a, kind, vals)"
    )
    raw = _call_gemini_json(api_key, model, prompt, status_callback=status_callback)
    return _normalize_design(raw, topic, grade, difficulty)


def revise_design_tpt(
    api_key: str,
    design_data: dict,
    edit_note: str,
    model: str = "gemini-3.5-flash-lite",
) -> dict:
    prompt = (
        "Revise this worksheet design JSON according to the instruction.\n"
        f"Instruction: {edit_note}\n"
        f"Current JSON: {json.dumps(design_data, ensure_ascii=False)}\n"
        "Keep visual_mode and page_plan aligned with the instruction."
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
) -> list[dict]:
    from generator_engine import generate_pages_python

    base_pages = generate_pages_python(
        design_data,
        num_pages=num_pages,
        grade=str(design_data.get("grade") or "Kindergarten (อนุบาล)"),
        variety_mode="Balanced Variety",
        visual_mode=str(design_data.get("visual_mode") or "auto_math"),
    )
    return base_pages
