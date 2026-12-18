import random
import re


def _infer_spec_from_design(design_data: dict) -> dict:
    text = " ".join([
        str(design_data.get("worksheet_header_title", "")),
        str(design_data.get("student_instructions", "")),
        str(design_data.get("tpt_title", "")),
    ]).lower()

    if "subtract" in text or "minus" in text or "ลบ" in text:
        op = "sub"
    elif "multiply" in text or "multiplication" in text or "คูณ" in text:
        op = "mul"
    elif "divide" in text or "division" in text or "หาร" in text:
        op = "div"
    else:
        op = "add"

    no_regroup = (
        ("without regrouping" in text)
        or ("no regrouping" in text)
        or ("ไม่มีทด" in text)
    )
    if "3-digit" in text or "3 digit" in text:
        low, high = 100, 999
    elif "1-digit" in text or "single digit" in text:
        low, high = 1, 9
    else:
        low, high = 10, 99

    return {"op": op, "low": low, "high": high, "no_regroup": no_regroup}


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


def generate_pages_python(
    design_data: dict,
    total_pages: int,
    items_per_page: int = 12,
    seed: int | None = None,
) -> list:
    """สร้างโจทย์และเฉลยสูงสุด 100 หน้าด้วย Python ล้วน (เร็วมาก ไม่เรียก API)"""
    rng = random.Random(seed)
    spec = _infer_spec_from_design(design_data)
    seen_q = set()
    pages = []

    for page_num in range(1, total_pages + 1):
        questions = []
        attempts = 0
        while len(questions) < items_per_page and attempts < items_per_page * 40:
            attempts += 1
            op = spec["op"]
            low, high = spec["low"], spec["high"]

            if op == "add":
                a = rng.randint(low, high)
                b = rng.randint(low, high)
                if spec["no_regroup"] and _has_carry_add(a, b):
                    continue
                q = f"{a} + {b} = ___"
                ans = str(a + b)
            elif op == "sub":
                a = rng.randint(low, high)
                b = rng.randint(low, high)
                if b > a:
                    a, b = b, a
                if spec["no_regroup"] and _has_borrow_sub(a, b):
                    continue
                q = f"{a} - {b} = ___"
                ans = str(a - b)
            elif op == "mul":
                a = rng.randint(2, min(12, high))
                b = rng.randint(2, min(12, high))
                q = f"{a} x {b} = ___"
                ans = str(a * b)
            else:
                b = rng.randint(2, 12)
                ans_val = rng.randint(2, 12)
                a = b * ans_val
                q = f"{a} / {b} = ___"
                ans = str(ans_val)

            key = re.sub(r"\s+", "", q)
            if key in seen_q:
                continue
            seen_q.add(key)
            questions.append({"q": q, "a": ans})

        pages.append({"page_num": page_num, "questions": questions})

    return pages
