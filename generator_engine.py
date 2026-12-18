import random
import re


def _infer_spec_from_design(design_data: dict, grade: str = "") -> dict:
    text = " ".join([
        str(design_data.get("worksheet_header_title", "")),
        str(design_data.get("student_instructions", "")),
        str(design_data.get("tpt_title", "")),
        str(grade or ""),
    ]).lower()

    if any(k in text for k in ["subtract", "minus", "ลบ"]):
        op = "sub"
    elif any(k in text for k in ["multiply", "multiplication", "คูณ"]):
        op = "mul"
    elif any(k in text for k in ["divide", "division", "หาร"]):
        op = "div"
    elif any(k in text for k in ["mixed", "ระคน"]):
        op = "mixed"
    else:
        op = "add"

    no_regroup = (
        ("without regrouping" in text)
        or ("no regrouping" in text)
        or ("ไม่มีทด" in text)
    )

    is_k = ("kindergarten" in text) or ("อนุบาล" in text) or ("k-" in text)

    if "3-digit" in text or "3 digit" in text:
        low, high = 100, 999
    elif "1-digit" in text or "single digit" in text:
        low, high = 1, 9
    elif is_k:
        low, high = 1, 10
    else:
        low, high = 10, 99

    return {
        "op": op,
        "low": low,
        "high": high,
        "no_regroup": no_regroup,
        "is_k": is_k,
    }


def _has_carry_add(a: int, b: int) -> bool:
    while a > 0 or b > 0:
        if (a % 10) + (b % 10) >= 10:
            return True
        a //= 10
        b //= 10
    return False


def _has_borrow_sub(a: int, b: int) -> bool:
    while a > 0 or b > 0:
        if (a % 10) < (b % 10):
            return True
        a //= 10
        b //= 10
    return False


def _normalize_key(q: str) -> str:
    return re.sub(r"\s+", "", q.lower())


def generate_pages_python(
    design_data: dict,
    total_pages: int,
    items_per_page: int = 12,
    seed: int | None = None,
    grade: str = "",
    variety_mode: str = "Balanced Variety",
) -> list:
    rng = random.Random(seed)
    spec = _infer_spec_from_design(design_data, grade=grade)
    global_seen = set()
    pages = []

    formats_pool = ["standard", "missing_b", "missing_a"]
    if variety_mode == "High Variety":
        formats_pool = ["standard", "missing_b", "missing_a", "compare_hint"]
    elif variety_mode == "Classic Only":
        formats_pool = ["standard"]

    for page_num in range(1, total_pages + 1):
        page_seen = set()
        questions = []
        attempts = 0
        max_attempts = items_per_page * 250

        while len(questions) < items_per_page and attempts < max_attempts:
            attempts += 1
            op = spec["op"]
            if op == "mixed":
                op = rng.choice(["add", "sub", "mul"])

            low, high = spec["low"], spec["high"]
            fmt = rng.choice(formats_pool)

            if op == "add":
                a = rng.randint(low, high)
                b = rng.randint(low, high)
                if spec["no_regroup"] and _has_carry_add(a, b):
                    continue
                total = a + b
                if fmt == "missing_b":
                    q = f"{a} + ___ = {total}"
                    ans = str(b)
                elif fmt == "missing_a":
                    q = f"___ + {b} = {total}"
                    ans = str(a)
                else:
                    q = f"{a} + {b} = ___"
                    ans = str(total)
            elif op == "sub":
                a = rng.randint(low, high)
                b = rng.randint(low, high)
                if b > a:
                    a, b = b, a
                if spec["no_regroup"] and _has_borrow_sub(a, b):
                    continue
                diff = a - b
                if fmt == "missing_b":
                    q = f"{a} - ___ = {diff}"
                    ans = str(b)
                elif fmt == "missing_a":
                    q = f"___ - {b} = {diff}"
                    ans = str(a)
                else:
                    q = f"{a} - {b} = ___"
                    ans = str(diff)
            elif op == "mul":
                upper = min(12, max(5, high))
                a = rng.randint(2, upper)
                b = rng.randint(2, upper)
                prod = a * b
                if fmt == "missing_b":
                    q = f"{a} x ___ = {prod}"
                    ans = str(b)
                else:
                    q = f"{a} x {b} = ___"
                    ans = str(prod)
            else:
                b = rng.randint(2, 10)
                ans_val = rng.randint(2, 10)
                a = b * ans_val
                q = f"{a} / {b} = ___"
                ans = str(ans_val)

            key = _normalize_key(q)
            if key in page_seen or key in global_seen:
                continue
            page_seen.add(key)
            global_seen.add(key)
            questions.append({"q": q, "a": ans})

        fallback_attempts = 0
        while len(questions) < items_per_page and fallback_attempts < items_per_page * 250:
            fallback_attempts += 1
            op = spec["op"] if spec["op"] != "mixed" else rng.choice(["add", "sub", "mul"])
            low, high = spec["low"], spec["high"]
            if op == "sub":
                a = rng.randint(low, high)
                b = rng.randint(low, high)
                if b > a:
                    a, b = b, a
                if spec["no_regroup"] and _has_borrow_sub(a, b):
                    continue
                q = f"{a} - {b} = ___"
                ans = str(a - b)
            elif op == "mul":
                a = rng.randint(2, 12)
                b = rng.randint(2, 12)
                q = f"{a} x {b} = ___"
                ans = str(a * b)
            elif op == "div":
                b = rng.randint(2, 10)
                ans_val = rng.randint(2, 10)
                q = f"{b * ans_val} / {b} = ___"
                ans = str(ans_val)
            else:
                a = rng.randint(low, high)
                b = rng.randint(low, high)
                if spec["no_regroup"] and _has_carry_add(a, b):
                    continue
                q = f"{a} + {b} = ___"
                ans = str(a + b)

            key = _normalize_key(q)
            if key in page_seen:
                continue
            page_seen.add(key)
            questions.append({"q": q, "a": ans})

        pages.append({"page_num": page_num, "questions": questions})

    return pages


def audit_duplicates(pages_data: list) -> dict:
    same_page_dups = []
    cross_page_dups = []
    seen_global = {}

    for p in pages_data:
        p_num = p.get("page_num", 0)
        seen_page = set()
        for idx, item in enumerate(p.get("questions", []), start=1):
            key = _normalize_key(str(item.get("q", "")))
            if not key:
                continue
            if key in seen_page:
                same_page_dups.append((p_num, idx, item.get("q", "")))
            seen_page.add(key)

            if key in seen_global:
                cross_page_dups.append((seen_global[key], (p_num, idx), item.get("q", "")))
            else:
                seen_global[key] = (p_num, idx)

    return {
        "same_page_count": len(same_page_dups),
        "cross_page_count": len(cross_page_dups),
        "same_page_samples": same_page_dups[:10],
        "cross_page_samples": cross_page_dups[:10],
    }
