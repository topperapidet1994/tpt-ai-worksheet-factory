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
    txt = re.sub(r",\s*([}\]])", r"\1", txt)
    parsed = json.loads(txt)
    return parsed if isinstance(parsed, dict) else {}


def _default_instructions_for_mode(mode: str) -> str:
    mapping = {
        "counting_objects": "Count the objects in each box and write the correct number.",
        "more_or_less": "Compare groups A and B and circle the group that matches.",
        "compare_gt_lt": "Compare the two groups and write >, <, or =.",
        "add_visual": "Add the objects together and write the sum.",
        "sub_visual": "Cross out the objects taken away and write how many are left.",
    }
    return mapping.get(mode, "Solve each problem carefully.")


def _default_sample_questions(mode: str, asset_names: list[str] | None = None) -> list[dict]:
    assets = [_clean_asset_name(n) for n in (asset_names or []) if _clean_asset_name(n)]
    if not assets:
        assets = ["lion", "elephant", "giraffe", "zebra", "panda", "monkey"]

    samples = []
    for i in range(6):
        asset = assets[i % len(assets)]
        if mode == "sub_visual":
            total = 5 + (i % 5)
            take = 1 + (i % 3)
            samples.append({
                "q": f"{total} - {take} = ___ ({asset})",
                "a": str(total - take),
                "kind": "sub_pair",
                "vals": {"asset": asset, "a": total, "b": take},
            })
        elif mode == "add_visual":
            a = 2 + (i % 4)
            b = 1 + (i % 3)
            samples.append({
                "q": f"{a} + {b} = ___ ({asset})",
                "a": str(a + b),
                "kind": "add_pair",
                "vals": {"asset": asset, "a": a, "b": b},
            })
        elif mode in ("more_or_less", "compare_gt_lt"):
            a = 2 + (i % 4)
            b = 1 + ((i + 2) % 5)
            if a == b:
                b += 1
            ans = ">" if a > b else "<"
            samples.append({
                "q": f"Compare ({asset}): A ___ B",
                "a": ans,
                "kind": "compare_pair",
                "vals": {"asset": asset, "a": a, "b": b},
            })
        else:
            cnt = 2 + (i % 6)
            samples.append({
                "q": f"Count ({asset}): ___",
                "a": str(cnt),
                "kind": "count",
                "vals": {"asset": asset, "count": cnt},
            })
    return samples


def _normalize_question_item(item, mode: str, asset_names: list[str] | None = None) -> dict:
    fallback_asset = _clean_asset_name((asset_names or ["lion"])[0])
    kind_by_mode = {
        "counting_objects": "count",
        "more_or_less": "compare_pair",
        "compare_gt_lt": "compare_pair",
        "add_visual": "add_pair",
        "sub_visual": "sub_pair",
    }
    if not isinstance(item, dict):
        q_txt = str(item or "").strip()
        return {"q": q_txt, "a": "", "kind": kind_by_mode.get(mode, "count"), "vals": {"asset": fallback_asset, "count": 1}}

    q_txt = str(item.get("q") or "").strip()
    a_txt = str(item.get("a") or "").strip()
    kind = str(item.get("kind") or kind_by_mode.get(mode, "count")).strip()
    raw_vals = item.get("vals")
    vals = dict(raw_vals) if isinstance(raw_vals, dict) else {}
    vals["asset"] = _clean_asset_name(str(vals.get("asset") or fallback_asset))
    return {"q": q_txt, "a": a_txt, "kind": kind, "vals": vals}


def _normalize_design(
    data: dict,
    topic: str,
    grade: str,
    difficulty: str,
    asset_names: list[str] | None = None,
) -> dict:
    inferred_mode = _infer_visual_mode(topic, grade)
    mode = str(data.get("visual_mode") or inferred_mode).strip().lower()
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
        data.get("student_instructions") or _default_instructions_for_mode(mode)
    ).strip()

    raw_samples = data.get("sample_questions")
    if isinstance(raw_samples, list) and raw_samples:
        sample_q = [_normalize_question_item(x, mode, asset_names=asset_names) for x in raw_samples[:12]]
    else:
        sample_q = _default_sample_questions(mode, asset_names=asset_names)

    subtypes = data.get("subtypes")
    clean_subtypes = [str(s).strip() for s in subtypes if str(s).strip()] if isinstance(subtypes, list) else []

    return {
        "topic": topic,
        "grade": grade,
        "difficulty": difficulty,
        "visual_mode": mode,
        "subtypes": clean_subtypes,
        "page_plan": page_plan,
        "worksheet_header_title": header_title,
        "student_instructions": instructions,
        "tpt_title": str(data.get("tpt_title") or f"{topic} Worksheets | {grade}").strip(),
        "tpt_subtitle": str(data.get("tpt_subtitle") or f"Printable US Letter Pack ({difficulty})").strip(),
        "tpt_description": str(
            data.get("tpt_description") or f"No-prep {topic} worksheets for {grade} with answer keys."
        ).strip(),
        "sample_questions": sample_q,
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
                    max_output_tokens=1600,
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
    asset_names: list[str] | None = None,
    category_label: str = "",
) -> dict:
    inferred_mode = _infer_visual_mode(topic, grade)
    cleaned_assets = [_clean_asset_name(n) for n in (asset_names or []) if _clean_asset_name(n)][:12]
    asset_hint = f"Available visual assets ({category_label}): {', '.join(cleaned_assets)}.\n" if cleaned_assets else ""

    prompt = (
        f"Design a Teachers Pay Teachers worksheet pack for topic=\"{topic}\", "
        f"grade=\"{grade}\", difficulty=\"{difficulty}\".\n"
        f"{asset_hint}"
        f"Default visual_mode must match the topic: \"{inferred_mode}\".\n"
        "Return strict JSON with keys:\n"
        "- worksheet_header_title (short, matching topic)\n"
        "- student_instructions (1-2 short sentences)\n"
        "- visual_mode (one of counting_objects, more_or_less, compare_gt_lt, add_visual, sub_visual)\n"
        "- subtypes (array of 2-4 subtype strings matching visual_mode)\n"
        "- page_plan (array of 10 visual_mode strings for pages 1..10)\n"
        "- tpt_title, tpt_subtitle, tpt_description\n"
        "- sample_questions (array of 6 objects with q, a, kind, vals where vals includes asset and numeric counts)"
    )
    raw = _call_gemini_json(api_key, model, prompt, status_callback=status_callback)
    return _normalize_design(raw, topic, grade, difficulty, asset_names=cleaned_assets)


def revise_design_tpt(
    api_key: str,
    design_data: dict,
    edit_note: str,
    model: str = "gemini-3.5-flash-lite",
) -> dict:
    design_data = design_data if isinstance(design_data, dict) else {}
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
    variety_mode: str = "Balanced Variety",
    visual_mode: str | None = None,
    asset_names: list[str] | None = None,
    category_label: str = "general",
    exclude_questions: set | list | None = None,
    seed: int | None = None,
) -> list[dict]:
    from generator_engine import generate_pages_python

    design_data = design_data if isinstance(design_data, dict) else {}
    effective_vis = visual_mode or str(design_data.get("visual_mode") or "auto_math")

    pages = generate_pages_python(
        design_data,
        num_pages=num_pages,
        seed=seed,
        grade=str(design_data.get("grade") or "Kindergarten (อนุบาล)"),
        variety_mode=variety_mode,
        visual_mode=effective_vis,
        asset_names=asset_names,
        category_label=category_label,
        exclude_questions=exclude_questions,
    )
    return pages
