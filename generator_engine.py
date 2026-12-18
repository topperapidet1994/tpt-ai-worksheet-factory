import random
import re

VISUAL_MODES = [
    "topic_driven",
    "auto_math",
    "pattern_visual",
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
    "rhinocero": "rhinoceros",
    "rhinoceros": "rhinoceros",
    "sloths": "sloth",
    "birds": "bird",
    "apples": "apple",
}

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

SUBTYPES_BY_MODE = {
    "pattern_visual": ["pattern_seq", "pattern_missing", "pattern_odd"],
    "counting_objects": ["count", "skip_count"],
    "more_or_less": ["compare_pair"],
    "compare_gt_lt": ["compare_pair"],
    "add_visual": ["add_pair", "missing_part"],
    "sub_visual": ["sub_pair", "missing_part"],
}


def clean_asset_label(raw_name: str) -> str:
    base = re.sub(r"\.[^.]+$", "", (raw_name or "").strip().lower())
    base = re.sub(r"[_-]+", " ", base)
    base = re.sub(r"\b(black|white|bw|color|colour|outline|filled|icon|vector|clipart)\b", " ", base)
    base = re.sub(r"\b\d+\b", " ", base)
    clean = " ".join(base.split()).strip()
    if clean in ASSET_ALIASES:
        clean = ASSET_ALIASES[clean]
    if clean.endswith("s") and len(clean) > 3 and not clean.endswith(("ss", "us", "is")):
        singular = clean[:-1]
        clean = ASSET_ALIASES.get(singular, singular)
    return clean or "animal"


def _extract_topic_mechanics(design_data: dict, visual_mode: str) -> list[str]:
    vm = (visual_mode or "").strip().lower()
    if vm in SUBTYPES_BY_MODE:
        return SUBTYPES_BY_MODE[vm]

    raw_mech = (design_data or {}).get("mechanics")
    if isinstance(raw_mech, list):
        valid = [str(m).strip().lower() for m in raw_mech if str(m).strip().lower() in ALL_MECHANICS]
        if valid:
            return valid

    blob = " ".join([
        str(design_data.get("topic", "")),
        str(design_data.get("domain", "")),
        str(design_data.get("worksheet_header_title", "")),
        str(design_data.get("tpt_title", "")),
        str(design_data.get("student_instructions", "")),
    ]).lower()

    detected = []
    if any(k in blob for k in ("pattern", "sequence", "repeat", "แพทเทิร์น", "แบบรูป")):
        detected.extend(["pattern_seq", "pattern_missing", "pattern_odd"])
    if any(k in blob for k in ("skip", "count by", "นับเพิ่มทีละ")):
        detected.append("skip_count")
    if any(k in blob for k in ("odd", "even", "คู่", "คี่")):
        detected.append("odd_even")
    if any(k in blob for k in ("subtract", "subtraction", "minus", "take away", "ลบ")):
        detected.extend(["sub_pair", "missing_part"])
    if any(k in blob for k in ("add", "addition", "plus", "sum", "บวก")):
        detected.extend(["add_pair", "missing_part"])
    if any(k in blob for k in ("compare", "greater", "less than", "more or less", "fewer", "เปรียบเทียบ")):
        detected.append("compare_pair")
    if any(k in blob for k in ("count", "counting", "how many", "นับ")):
        detected.append("count")

    return detected or ["count", "pattern_seq", "compare_pair"]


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


def _pick_mechanic(
    rng: random.Random,
    mechanics: list[str],
    primary_mech: str,
    page_idx: int,
    variety_mode: str,
    item_idx: int,
) -> str:
    if variety_mode == "Classic Only":
        return primary_mech
    if variety_mode == "Balanced Variety":
        return mechanics[(page_idx + item_idx) % len(mechanics)]
    return rng.choice(mechanics) if rng.random() < 0.75 else mechanics[(page_idx + item_idx) % len(mechanics)]


def _build_universal_question(
    rng: random.Random,
    mech: str,
    assets: list[str],
    max_count: int,
    max_sum: int,
    page_idx: int,
    show_asset_tag: bool = True,
) -> dict:
    pool = assets if len(assets) >= 3 else list(DEFAULT_ASSETS)
    asset = rng.choice(pool)
    tag = f" ({asset})" if show_asset_tag else ""

    if mech in ("pattern_seq", "pattern_missing", "pattern_odd"):
        a, b, c_item = rng.sample(pool, 3)
        if mech == "pattern_odd":
            seq = [a, a, b]
            return {
                "q": f"Odd one out: {a}, {a}, {b}",
                "a": b,
                "kind": "pattern",
                "vals": {"asset": a, "sequence": seq, "answer_asset": b},
            }
        if mech == "pattern_missing":
            seq = [a, b, a, b, a]
            return {
                "q": f"Missing: {a}, {b}, ?, {b}, {a}",
                "a": a,
                "kind": "pattern",
                "vals": {"asset": a, "sequence": seq, "answer_asset": a},
            }
        rule = page_idx % 3
        if rule == 1:
            seq = [a, a, b, a, a]
            return {
                "q": f"AAB ({a}/{b}): {a}, {a}, {b}, {a}, {a}, ?",
                "a": b,
                "kind": "pattern",
                "vals": {"asset": a, "sequence": seq, "answer_asset": b},
            }
        if rule == 2:
            seq = [a, b, c_item, a, b]
            return {
                "q": f"ABC: {a}, {b}, {c_item}, {a}, {b}, ?",
                "a": c_item,
                "kind": "pattern",
                "vals": {"asset": a, "sequence": seq, "answer_asset": c_item},
            }
        seq = [a, b, a, b, a]
        return {
            "q": f"AB ({a}/{b}): {a}, {b}, {a}, {b}, {a}, ?",
            "a": b,
            "kind": "pattern",
            "vals": {"asset": a, "sequence": seq, "answer_asset": b},
        }

    if mech == "skip_count":
        step = rng.choice([2, 5, 10])
        start = step * rng.randint(1, 4)
        seq_nums = [start + step * i for i in range(4)]
        ans = seq_nums[-1] + step
        return {
            "q": f"Skip +{step}: {', '.join(map(str, seq_nums))}, ?",
            "a": str(ans),
            "kind": "count",
            "vals": {"asset": asset, "count": min(max_count, step)},
        }

    if mech == "odd_even":
        n = rng.randint(1, max_sum)
        return {
            "q": f"Odd or Even: {n}",
            "a": "Even" if n % 2 == 0 else "Odd",
            "kind": "count",
            "vals": {"asset": asset, "count": min(max_count, max(1, n % 10 or 1))},
        }

    if mech == "compare_pair":
        a_cnt = rng.randint(1, max_count)
        b_cnt = rng.randint(1, max_count)
        mode_pick = page_idx % 3
        if mode_pick == 1:
            ans = "A" if a_cnt > b_cnt else ("B" if b_cnt > a_cnt else "=")
            q = f"More{tag}: A or B?"
        elif mode_pick == 2:
            ans = "A" if a_cnt < b_cnt else ("B" if b_cnt < a_cnt else "=")
            q = f"Fewer{tag}: A or B?"
        else:
            ans = ">" if a_cnt > b_cnt else ("<" if a_cnt < b_cnt else "=")
            q = f"Compare{tag}: A ? B"
        return {"q": q, "a": ans, "kind": "compare_pair", "vals": {"asset": asset, "a": a_cnt, "b": b_cnt}}

    if mech == "sub_pair":
        low = max(2, min(max_sum, 4))
        total = rng.randint(low, max_sum)
        take = rng.randint(1, total - 1)
        ans = total - take
        q = f"Take {take} from {total}{tag}" if (page_idx % 2 == 1) else f"{total} - {take} = ?{tag}"
        return {"q": q, "a": str(ans), "kind": "sub_pair", "vals": {"asset": asset, "a": total, "b": take}}

    if mech == "missing_part":
        low = max(3, min(max_sum, 5))
        total = rng.randint(low, max_sum)
        part = rng.randint(1, total - 1)
        ans = total - part
        return {"q": f"{part} + ? = {total}{tag}", "a": str(ans), "kind": "add_pair", "vals": {"asset": asset, "a": part, "b": ans}}

    if mech == "add_pair":
        a_num = rng.randint(1, max(2, max_sum - 1))
        b_num = rng.randint(1, max(1, max_sum - a_num))
        total = a_num + b_num
        return {"q": f"{a_num} + {b_num} = ?{tag}", "a": str(total), "kind": "add_pair", "vals": {"asset": asset, "a": a_num, "b": b_num}}

    cnt = rng.randint(1, max_count)
    return {"q": f"Count{tag}", "a": str(cnt), "kind": "count", "vals": {"asset": asset, "count": cnt}}


def generate_pages_python(
    design_data: dict,
    num_pages: int,
    seed: int | None = None,
    grade: str = "",
    variety_mode: str = "Balanced Variety",
    visual_mode: str = "topic_driven",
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
    mechanics = _extract_topic_mechanics(design_data, visual_mode)
    blueprints = design_data.get("page_blueprints") if isinstance(design_data.get("page_blueprints"), list) else []
    excluded_global = set(exclude_questions or ())

    pages = []
    used_signatures = set()
    last_border = None

    for p_idx in range(max(1, int(num_pages))):
        bp = blueprints[p_idx] if p_idx < len(blueprints) and isinstance(blueprints[p_idx], dict) else {}
        primary_mech = str(bp.get("mechanic") or mechanics[p_idx % len(mechanics)]).strip().lower()
        if primary_mech not in ALL_MECHANICS:
            primary_mech = mechanics[p_idx % len(mechanics)]

        border = str(bp.get("border") or _pick_border(rng, last_border))
        last_border = border
        layout = str(bp.get("layout") or ("compact_3x4" if p_idx % 3 == 2 else "grid_2x6"))

        questions = []
        page_seen = set()

        for item_idx in range(items_per_page):
            mech = _pick_mechanic(rng, mechanics, primary_mech, p_idx, variety_mode, item_idx)
            chosen = None
            for _attempt in range(40):
                item = _build_universal_question(
                    rng,
                    mech,
                    cleaned_assets,
                    max_count,
                    max_sum,
                    p_idx,
                    show_asset_tag=bool(asset_names),
                )
                sig = (mech, item["q"], item["a"])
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
                chosen = _build_universal_question(
                    rng,
                    mech,
                    cleaned_assets,
                    max_count,
                    max_sum,
                    p_idx,
                    show_asset_tag=bool(asset_names),
                )

            questions.append(chosen)

        pages.append({
            "page_num": p_idx + 1,
            "mode": primary_mech,
            "subtype": primary_mech,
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
