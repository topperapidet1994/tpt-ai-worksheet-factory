import random
import re

VISUAL_MODES = [
    "auto_math",
    "counting_objects",
    "more_or_less",
    "compare_gt_lt",
    "add_visual",
    "sub_visual",
]

DEFAULT_ASSETS = [
    "lion",
    "elephant",
    "giraffe",
    "zebra",
    "panda",
    "monkey",
    "penguin",
    "koala",
    "fox",
    "turtle",
]


def clean_asset_label(raw_name: str) -> str:
    base = re.sub(r"\.[^.]+$", "", (raw_name or "").strip().lower())
    base = re.sub(r"[_-]+", " ", base)
    base = re.sub(r"\b(black|white|bw|color|colour|outline|filled|icon|vector|clipart)\b", " ", base)
    base = re.sub(r"\b\d+\b", " ", base)
    clean = " ".join(base.split()).strip()
    return clean or "animal"


def _detect_mode_from_design(design_data: dict, visual_mode: str) -> str:
    if visual_mode in ("counting_objects", "more_or_less", "compare_gt_lt", "add_visual", "sub_visual"):
        return visual_mode

    blob = " ".join([
        str(design_data.get("worksheet_header_title", "")),
        str(design_data.get("tpt_title", "")),
        str(design_data.get("student_instructions", "")),
    ]).lower()

    if "count" in blob or "counting" in blob:
        return "counting_objects"
    if "subtract" in blob or "minus" in blob or "take away" in blob:
        return "sub_visual"
    if "compare" in blob or "more or less" in blob or "greater" in blob:
        return "compare_gt_lt"
    if "add" in blob or "addition" in blob or "plus" in blob:
        return "add_visual"
    return "auto_math"


def _page_mode_for_index(base_mode: str, page_idx: int, variety_mode: str, page_plan: list | None) -> str:
    if isinstance(page_plan, list) and page_idx < len(page_plan):
        planned = str(page_plan[page_idx]).strip().lower()
        if planned in VISUAL_MODES and planned != "auto_math":
            return planned

    if variety_mode == "Classic Only" or base_mode != "auto_math":
        return base_mode

    cycle = ["counting_objects", "add_visual", "sub_visual", "compare_gt_lt"]
    if variety_mode == "High Variety":
        cycle = ["counting_objects", "more_or_less", "add_visual", "sub_visual", "compare_gt_lt"]
    return cycle[page_idx % len(cycle)]


def generate_pages_python(
    design_data: dict,
    num_pages: int,
    seed: int | None = None,
    grade: str = "",
    variety_mode: str = "Balanced Variety",
    visual_mode: str = "auto_math",
    asset_names: list[str] | None = None,
    category_label: str = "general",
    items_per_page: int = 12,
) -> list[dict]:
    rng = random.Random(seed)
    cleaned_assets = [clean_asset_label(n) for n in (asset_names or []) if clean_asset_label(n)]
    if not cleaned_assets:
        cleaned_assets = list(DEFAULT_ASSETS)

    g = (grade or "").lower()
    is_k = "kindergarten" in g or "อนุบาล" in g or "pre-k" in g
    max_count = 10 if is_k else 15
    max_sum = 10 if is_k else 20

    base_mode = _detect_mode_from_design(design_data or {}, visual_mode)
    page_plan = (design_data or {}).get("page_plan")

    pages = []
    used_signatures = set()

    for p_idx in range(max(1, int(num_pages))):
        mode = _page_mode_for_index(base_mode, p_idx, variety_mode, page_plan)
        questions = []
        page_seen = set()

        for _ in range(items_per_page):
            for _attempt in range(25):
                asset = rng.choice(cleaned_assets)
                if mode == "counting_objects":
                    cnt = rng.randint(1, max_count)
                    q = f"Count {asset}:"
                    a = str(cnt)
                    kind = "count"
                    vals = {"asset": asset, "count": cnt}
                elif mode == "more_or_less":
                    a_cnt = rng.randint(1, max_count)
                    b_cnt = rng.randint(1, max_count)
                    while b_cnt == a_cnt:
                        b_cnt = rng.randint(1, max_count)
                    ask_more = rng.choice([True, False])
                    q = f"Circle {'more' if ask_more else 'fewer'} ({asset}):"
                    a = "A" if (a_cnt > b_cnt if ask_more else a_cnt < b_cnt) else "B"
                    kind = "compare_pair"
                    vals = {"asset": asset, "a": a_cnt, "b": b_cnt}
                elif mode == "compare_gt_lt":
                    a_cnt = rng.randint(1, max_count)
                    b_cnt = rng.randint(1, max_count)
                    q = f"Compare ({asset}): A ___ B"
                    a = ">" if a_cnt > b_cnt else ("<" if a_cnt < b_cnt else "=")
                    kind = "compare_pair"
                    vals = {"asset": asset, "a": a_cnt, "b": b_cnt}
                elif mode == "sub_visual":
                    total = rng.randint(2, max_sum)
                    take = rng.randint(1, total - 1)
                    q = f"{total} - {take} = ___ ({asset})"
                    a = str(total - take)
                    kind = "sub_pair"
                    vals = {"asset": asset, "a": total, "b": take}
                else:
                    a_num = rng.randint(1, max_sum - 1)
                    b_num = rng.randint(1, max_sum - a_num)
                    q = f"{a_num} + {b_num} = ___ ({asset})"
                    a = str(a_num + b_num)
                    kind = "add_pair"
                    vals = {"asset": asset, "a": a_num, "b": b_num}

                sig = (mode, q, a)
                if sig not in page_seen and (variety_mode != "High Variety" or sig not in used_signatures):
                    page_seen.add(sig)
                    used_signatures.add(sig)
                    questions.append({"q": q, "a": a, "kind": kind, "vals": vals})
                    break
            else:
                cnt = rng.randint(1, max_count)
                questions.append({
                    "q": f"Count {asset}:",
                    "a": str(cnt),
                    "kind": "count",
                    "vals": {"asset": asset, "count": cnt},
                })

        pages.append({
            "page_num": p_idx + 1,
            "mode": mode,
            "questions": questions,
        })

    return pages


def audit_duplicates(pages: list[dict]) -> dict:
    same_page_count = 0
    cross_page_count = 0
    seen_global = set()

    for p in pages:
        seen_page = set()
        for item in p.get("questions", []):
            key = (item.get("q"), item.get("a"))
            if key in seen_page:
                same_page_count += 1
            seen_page.add(key)
            if key in seen_global:
                cross_page_count += 1
            seen_global.add(key)

    return {
        "same_page_count": same_page_count,
        "cross_page_count": cross_page_count,
    }
