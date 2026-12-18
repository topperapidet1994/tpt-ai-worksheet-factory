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

BORDER_CYCLE = [
    "Double Classic",
    "Rounded Frame",
    "Dashed Doodle",
    "Corner Dots",
    "Scallop / Dotted",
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

ASSET_ALIASES = {
    "lama": "llama",
    "leo": "lion",
    "sloths": "sloth",
    "birds": "bird",
    "apples": "apple",
}

SUBTYPES_BY_MODE = {
    "counting_objects": ["count_write", "circle_number", "how_many_box", "match_total"],
    "more_or_less": ["circle_more", "circle_fewer", "diff_how_many", "pick_group"],
    "compare_gt_lt": ["compare_sign", "circle_greater", "circle_less", "equal_or_not"],
    "add_visual": ["add_horizontal", "add_missing_b", "add_missing_a", "add_compare_sum"],
    "sub_visual": ["sub_horizontal", "sub_take_away", "sub_missing", "sub_check_left"],
}


def clean_asset_label(raw_name: str) -> str:
    base = re.sub(r"\.[^.]+$", "", (raw_name or "").strip().lower())
    base = re.sub(r"[_-]+", " ", base)
    base = re.sub(r"\b(black|white|bw|color|colour|outline|filled|icon|vector|clipart)\b", " ", base)
    base = re.sub(r"\b\d+\b", " ", base)
    clean = " ".join(base.split()).strip()
    if clean in ASSET_ALIASES:
        clean = ASSET_ALIASES[clean]
    if clean.endswith("s") and len(clean) > 3 and not clean.endswith("ss"):
        singular = clean[:-1]
        clean = ASSET_ALIASES.get(singular, singular)
    return clean or "animal"


def _detect_mode_from_design(design_data: dict, visual_mode: str) -> str:
    vm = (visual_mode or "").strip().lower()
    if vm in ("counting_objects", "more_or_less", "compare_gt_lt", "add_visual", "sub_visual"):
        return vm
    if vm == "auto_math":
        ai_vm = str((design_data or {}).get("visual_mode") or "").strip().lower()
        if ai_vm in ("counting_objects", "more_or_less", "compare_gt_lt", "add_visual", "sub_visual"):
            return ai_vm

    blob = " ".join([
        str(design_data.get("topic", "")),
        str(design_data.get("worksheet_header_title", "")),
        str(design_data.get("tpt_title", "")),
        str(design_data.get("tpt_subtitle", "")),
        str(design_data.get("student_instructions", "")),
    ]).lower()

    if any(k in blob for k in ("subtract", "subtraction", "minus", "take away", "ลบ")):
        return "sub_visual"
    if any(k in blob for k in ("add", "addition", "plus", "sum", "บวก")):
        return "add_visual"
    if any(k in blob for k in ("compare", "greater", "less than", "เปรียบเทียบ", "มากกว่า", "น้อยกว่า")):
        return "compare_gt_lt"
    if any(k in blob for k in ("more or less", "fewer", "difference")):
        return "more_or_less"
    if any(k in blob for k in ("count", "counting", "how many", "นับ")):
        return "counting_objects"
    return "auto_math"


def _resolve_bounds(grade: str, design_data: dict) -> tuple[int, int]:
    g = (grade or "").lower()
    blob = " ".join([
        str(design_data.get("topic", "")),
        str(design_data.get("worksheet_header_title", "")),
        str(design_data.get("tpt_title", "")),
    ]).lower()

    m_within = re.search(r"within\s+(\d+)", blob)
    if m_within:
        cap = max(5, min(50, int(m_within.group(1))))
        return min(15, cap), cap

    is_k = "kindergarten" in g or "อนุบาล" in g or "pre-k" in g
    if is_k:
        return 10, 10
    if "grade 1" in g or "ป.1" in g:
        return 15, 20
    return 20, 50


def _pick_border(rng: random.Random, last_border: str | None) -> str:
    choices = [b for b in BORDER_CYCLE if b != last_border]
    return rng.choice(choices) if choices else BORDER_CYCLE[0]


def _pick_subtype(
    rng: random.Random,
    mode: str,
    page_idx: int,
    variety_mode: str,
    preferred_subtypes: list | None = None,
) -> str:
    pool = [s for s in (preferred_subtypes or []) if s in SUBTYPES_BY_MODE.get(mode, [])]
    if not pool:
        pool = SUBTYPES_BY_MODE.get(mode, ["count_write"])
    if variety_mode == "Classic Only":
        return pool[0]
    if variety_mode == "Balanced Variety":
        return pool[(page_idx // 2) % len(pool)]
    return rng.choice(pool)


def _build_question(
    rng: random.Random,
    mode: str,
    subtype: str,
    asset: str,
    max_count: int,
    max_sum: int,
    show_asset_tag: bool = True,
) -> dict:
    tag = f" ({asset})" if show_asset_tag else ""

    if mode == "counting_objects":
        cnt = rng.randint(1, max_count)
        if subtype == "circle_number":
            opts = sorted({cnt, max(1, (cnt % max_count) + 1), max(1, ((cnt + 2) % max_count) + 1)})
            q = f"Circle{tag}: {' / '.join(map(str, opts))}"
        elif subtype == "how_many_box":
            q = f"How many {asset}? [___]"
        elif subtype == "match_total":
            q = f"Total{tag}: ___"
        else:
            q = f"Count{tag}: ___"
        return {"q": q, "a": str(cnt), "kind": "count", "vals": {"asset": asset, "count": cnt}}

    if mode == "more_or_less":
        a_cnt = rng.randint(1, max_count)
        b_cnt = rng.randint(1, max_count)
        while b_cnt == a_cnt:
            b_cnt = rng.randint(1, max_count)
        if subtype == "diff_how_many":
            q = f"Difference{tag}: |A - B| = ___"
            a = str(abs(a_cnt - b_cnt))
        elif subtype == "pick_group":
            ask_more = rng.choice([True, False])
            q = f"Pick {'more' if ask_more else 'fewer'}{tag}:"
            a = "A" if (a_cnt > b_cnt if ask_more else a_cnt < b_cnt) else "B"
        else:
            ask_more = subtype != "circle_fewer"
            q = f"Circle {'more' if ask_more else 'fewer'}{tag}:"
            a = "A" if (a_cnt > b_cnt if ask_more else a_cnt < b_cnt) else "B"
        return {"q": q, "a": a, "kind": "compare_pair", "vals": {"asset": asset, "a": a_cnt, "b": b_cnt}}

    if mode == "compare_gt_lt":
        a_cnt = rng.randint(1, max_count)
        b_cnt = rng.randint(1, max_count)
        if subtype == "circle_greater":
            q = f"Greater{tag}: A or B?"
            a = "A" if a_cnt > b_cnt else ("B" if b_cnt > a_cnt else "=")
        elif subtype == "circle_less":
            q = f"Less{tag}: A or B?"
            a = "A" if a_cnt < b_cnt else ("B" if b_cnt < a_cnt else "=")
        elif subtype == "equal_or_not":
            q = f"Equal{tag}? Y / N"
            a = "Y" if a_cnt == b_cnt else "N"
        else:
            q = f"Compare{tag}: A ___ B"
            a = ">" if a_cnt > b_cnt else ("<" if a_cnt < b_cnt else "=")
        return {"q": q, "a": a, "kind": "compare_pair", "vals": {"asset": asset, "a": a_cnt, "b": b_cnt}}

    if mode == "sub_visual":
        low = max(2, min(max_sum, 4))
        total = rng.randint(low, max_sum)
        take = rng.randint(1, total - 1)
        ans = total - take
        if subtype == "sub_missing":
            q = f"{total} - ___ = {ans}{tag}"
            a = str(take)
        elif subtype == "sub_take_away":
            q = f"Take {take} from {total}: ___"
            a = str(ans)
        elif subtype == "sub_check_left":
            q = f"Left: {total} - {take} = ___"
            a = str(ans)
        else:
            q = f"{total} - {take} = ___{tag}"
            a = str(ans)
        return {"q": q, "a": a, "kind": "sub_pair", "vals": {"asset": asset, "a": total, "b": take}}

    a_num = rng.randint(1, max(2, max_sum - 1))
    b_num = rng.randint(1, max(1, max_sum - a_num))
    total = a_num + b_num
    if subtype == "add_missing_b":
        q = f"{a_num} + ___ = {total}{tag}"
        a = str(b_num)
    elif subtype == "add_missing_a":
        q = f"___ + {b_num} = {total}{tag}"
        a = str(a_num)
    elif subtype == "add_compare_sum":
        q = f"Sum{tag}: {a_num} + {b_num} = ___"
        a = str(total)
    else:
        q = f"{a_num} + {b_num} = ___{tag}"
        a = str(total)
    return {"q": q, "a": a, "kind": "add_pair", "vals": {"asset": asset, "a": a_num, "b": b_num}}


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
    exclude_questions: set | list | None = None,
) -> list[dict]:
    design_data = design_data or {}
    rng = random.Random(seed)
    cleaned_assets = [clean_asset_label(n) for n in (asset_names or []) if clean_asset_label(n)]
    if not cleaned_assets:
        cleaned_assets = list(DEFAULT_ASSETS)

    max_count, max_sum = _resolve_bounds(grade, design_data)
    detected_mode = _detect_mode_from_design(design_data, visual_mode)
    is_strict_auto = visual_mode == "auto_math" and detected_mode == "auto_math"
    page_plan = design_data.get("page_plan")
    preferred_subtypes = design_data.get("subtypes") if isinstance(design_data.get("subtypes"), list) else None
    excluded_global = set(exclude_questions or ())

    auto_pool = ["counting_objects", "more_or_less", "compare_gt_lt", "add_visual", "sub_visual"]
    pages = []
    used_signatures = set()
    last_border = None

    for p_idx in range(max(1, int(num_pages))):
        if isinstance(page_plan, list) and p_idx < len(page_plan):
            planned = str(page_plan[p_idx]).strip().lower()
            mode = planned if planned in SUBTYPES_BY_MODE else (rng.choice(auto_pool) if is_strict_auto else detected_mode)
        elif is_strict_auto:
            mode = auto_pool[p_idx % len(auto_pool)]
        else:
            mode = detected_mode

        subtype = _pick_subtype(rng, mode, p_idx, variety_mode, preferred_subtypes=preferred_subtypes)
        border = _pick_border(rng, last_border)
        last_border = border
        layout = "grid_2x6" if p_idx % 3 != 1 else ("grid_2x5_feature" if p_idx % 3 == 1 else "compact_3x4")

        questions = []
        page_seen = set()

        for _ in range(items_per_page):
            q_mode = rng.choice(auto_pool) if is_strict_auto else mode
            q_subtype = _pick_subtype(rng, q_mode, p_idx, variety_mode, preferred_subtypes=preferred_subtypes)
            chosen = None
            for _attempt in range(40):
                asset = rng.choice(cleaned_assets)
                item = _build_question(
                    rng,
                    q_mode,
                    q_subtype,
                    asset,
                    max_count,
                    max_sum,
                    show_asset_tag=bool(asset_names),
                )
                sig = (q_mode, item["q"], item["a"])
                q_key = (item["q"], item["a"])

                if sig in page_seen:
                    continue
                if variety_mode == "High Variety" and sig in used_signatures:
                    continue
                if q_key in excluded_global and _attempt < 30:
                    continue

                page_seen.add(sig)
                used_signatures.add(sig)
                excluded_global.add(q_key)
                chosen = item
                break

            if chosen is None:
                asset = rng.choice(cleaned_assets)
                chosen = _build_question(
                    rng,
                    q_mode,
                    q_subtype,
                    asset,
                    max_count,
                    max_sum,
                    show_asset_tag=bool(asset_names),
                )

            questions.append(chosen)

        pages.append({
            "page_num": p_idx + 1,
            "mode": mode,
            "subtype": subtype,
            "border": border,
            "layout": layout,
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
