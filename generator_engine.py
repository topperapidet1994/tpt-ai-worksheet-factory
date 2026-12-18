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

SUBTYPES_BY_MODE = {
    "counting_objects": ["count_write", "circle_number", "how_many_box", "match_total"],
    "more_or_less": ["circle_more", "circle_fewer", "diff_how_many", "pick_group"],
    "compare_gt_lt": ["compare_sign", "circle_greater", "circle_less", "equal_or_not"],
    "add_visual": ["add_horizontal", "add_missing_b", "add_missing_a", "missing_partner"],
    "sub_visual": ["sub_horizontal", "sub_take_away", "sub_missing", "number_chain"],
}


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
    if visual_mode == "auto_math":
        return "auto_math"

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


def _pick_border(rng: random.Random, last_border: str | None) -> str:
    choices = [b for b in BORDER_CYCLE if b != last_border]
    return rng.choice(choices) if choices else BORDER_CYCLE[0]


def _pick_subtype(rng: random.Random, mode: str, page_idx: int, variety_mode: str) -> str:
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
    allow_creative_auto: bool = False,
) -> dict:
    if allow_creative_auto and rng.random() < 0.35:
        idea = rng.choice(["balance_box", "odd_one_out", "number_chain", "missing_partner"])
        if idea == "balance_box":
            left = rng.randint(2, max_sum)
            a = rng.randint(1, left - 1)
            b = left - a
            return {
                "q": f"Balance ({asset}): {a} + ___ = {left}",
                "a": str(b),
                "kind": "add_pair",
                "vals": {"asset": asset, "a": a, "b": b},
            }
        if idea == "missing_partner":
            target = rng.randint(4, max_sum)
            given = rng.randint(1, target - 1)
            ans = target - given
            return {
                "q": f"Make {target} ({asset}): {given} & ___",
                "a": str(ans),
                "kind": "add_pair",
                "vals": {"asset": asset, "a": given, "b": ans},
            }
        if idea == "number_chain":
            start = rng.randint(3, max_sum)
            step = rng.randint(1, min(3, start - 1))
            ans = start - step
            return {
                "q": f"Chain ({asset}): {start} -> -{step} -> ___",
                "a": str(ans),
                "kind": "sub_pair",
                "vals": {"asset": asset, "a": start, "b": step},
            }
        base = rng.randint(2, max_count - 2)
        odd = base + rng.choice([-1, 1, 2])
        choices = [base, base, odd]
        rng.shuffle(choices)
        return {
            "q": f"Odd one ({asset}): {', '.join(map(str, choices))}",
            "a": str(odd),
            "kind": "count",
            "vals": {"asset": asset, "count": odd},
        }

    if mode == "counting_objects":
        cnt = rng.randint(1, max_count)
        if subtype == "circle_number":
            opts = sorted({cnt, max(1, (cnt % max_count) + 1), max(1, ((cnt + 2) % max_count) + 1)})
            q = f"Circle ({asset}): {' / '.join(map(str, opts))}"
        elif subtype == "how_many_box":
            q = f"How many {asset}? [___]"
        elif subtype == "match_total":
            q = f"Match {asset} total: ___"
        else:
            q = f"Count {asset}:"
        return {"q": q, "a": str(cnt), "kind": "count", "vals": {"asset": asset, "count": cnt}}

    if mode == "more_or_less":
        a_cnt = rng.randint(1, max_count)
        b_cnt = rng.randint(1, max_count)
        while b_cnt == a_cnt:
            b_cnt = rng.randint(1, max_count)
        if subtype == "diff_how_many":
            q = f"Difference ({asset}): |A - B| = ___"
            a = str(abs(a_cnt - b_cnt))
        elif subtype == "pick_group":
            ask_more = rng.choice([True, False])
            q = f"Pick {'bigger' if ask_more else 'smaller'} ({asset}):"
            a = "A" if (a_cnt > b_cnt if ask_more else a_cnt < b_cnt) else "B"
        else:
            ask_more = subtype != "circle_fewer" and (subtype == "circle_more" or rng.choice([True, False]))
            q = f"Circle {'more' if ask_more else 'fewer'} ({asset}):"
            a = "A" if (a_cnt > b_cnt if ask_more else a_cnt < b_cnt) else "B"
        return {"q": q, "a": a, "kind": "compare_pair", "vals": {"asset": asset, "a": a_cnt, "b": b_cnt}}

    if mode == "compare_gt_lt":
        a_cnt = rng.randint(1, max_count)
        b_cnt = rng.randint(1, max_count)
        if subtype == "circle_greater":
            q = f"Greater ({asset}): A or B?"
            a = "A" if a_cnt > b_cnt else ("B" if b_cnt > a_cnt else "=")
        elif subtype == "circle_less":
            q = f"Less ({asset}): A or B?"
            a = "A" if a_cnt < b_cnt else ("B" if b_cnt < a_cnt else "=")
        elif subtype == "equal_or_not":
            q = f"Same amount ({asset})? Y/N"
            a = "Y" if a_cnt == b_cnt else "N"
        else:
            q = f"Compare ({asset}): A ___ B"
            a = ">" if a_cnt > b_cnt else ("<" if a_cnt < b_cnt else "=")
        return {"q": q, "a": a, "kind": "compare_pair", "vals": {"asset": asset, "a": a_cnt, "b": b_cnt}}

    if mode == "sub_visual":
        total = rng.randint(2, max_sum)
        take = rng.randint(1, total - 1)
        ans = total - take
        if subtype == "sub_missing":
            q = f"{total} - ___ = {ans} ({asset})"
            a = str(take)
        elif subtype == "sub_take_away":
            q = f"Take {take} from {total} ({asset}): ___"
            a = str(ans)
        elif subtype == "sub_check_left":
            q = f"Left ({asset}): {total} - {take} = ___"
            a = str(ans)
        else:
            q = f"{total} - {take} = ___ ({asset})"
            a = str(ans)
        return {"q": q, "a": a, "kind": "sub_pair", "vals": {"asset": asset, "a": total, "b": take}}

    a_num = rng.randint(1, max_sum - 1)
    b_num = rng.randint(1, max_sum - a_num)
    total = a_num + b_num
    if subtype == "add_missing_b":
        q = f"{a_num} + ___ = {total} ({asset})"
        a = str(b_num)
    elif subtype == "add_missing_a":
        q = f"___ + {b_num} = {total} ({asset})"
        a = str(a_num)
    elif subtype == "add_compare_sum":
        q = f"Total ({asset}): {a_num} and {b_num} = ___"
        a = str(total)
    else:
        q = f"{a_num} + {b_num} = ___ ({asset})"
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
    excluded_global = set(exclude_questions or ())

    pages = []
    used_signatures = set()
    last_border = None
    auto_pool = ["counting_objects", "more_or_less", "compare_gt_lt", "add_visual", "sub_visual"]

    for p_idx in range(max(1, int(num_pages))):
        if base_mode == "auto_math":
            mode = rng.choice(auto_pool)
            allow_creative_auto = True
        elif isinstance(page_plan, list) and p_idx < len(page_plan) and str(page_plan[p_idx]).lower() in auto_pool:
            mode = str(page_plan[p_idx]).lower()
            allow_creative_auto = False
        else:
            mode = base_mode
            allow_creative_auto = False

        subtype = _pick_subtype(rng, mode, p_idx, variety_mode)
        border = _pick_border(rng, last_border)
        last_border = border
        layout = "grid_2x6" if p_idx % 3 != 1 else ("grid_2x5_feature" if p_idx % 3 == 1 else "compact_3x4")

        questions = []
        page_seen = set()

        for _ in range(items_per_page):
            q_mode = rng.choice(auto_pool) if base_mode == "auto_math" else mode
            q_subtype = _pick_subtype(rng, q_mode, p_idx, "High Variety" if base_mode == "auto_math" else variety_mode)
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
                    allow_creative_auto=allow_creative_auto,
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
                chosen = _build_question(rng, q_mode, q_subtype, asset, max_count, max_sum, allow_creative_auto=False)

            questions.append(chosen)

        pages.append({
            "page_num": p_idx + 1,
            "mode": "auto_math" if base_mode == "auto_math" else mode,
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
