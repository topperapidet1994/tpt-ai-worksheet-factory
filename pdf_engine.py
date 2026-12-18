import io
import random
import re
import textwrap
import fitz
from PIL import Image, ImageOps
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader

PAGE_W, PAGE_H = letter

AVAILABLE_FONTS = ["Helvetica", "Times-Roman", "Courier"]
AVAILABLE_BORDERS = [
    "Auto Rotate (สลับทุกหน้า)",
    "Double Classic",
    "Dashed Doodle",
    "Corner Dots",
    "Rounded Frame",
    "Scallop / Dotted",
    "Minimal None",
]
ROTATABLE_BORDERS = [
    "Double Classic",
    "Dashed Doodle",
    "Corner Dots",
    "Rounded Frame",
    "Scallop / Dotted",
]
IMAGE_MODES = ["None", "Header Mascot", "Corner Stickers", "Watermark", "Per-Question Icon"]

CARD_THEMES = [
    {"bg": "#FFFFFF", "border": "#334155", "accent": "#0EA5E9", "badge_bg": "#F0F9FF", "radius": 8, "dash": None, "header_tint": "#F8FAFC"},
    {"bg": "#FFFDF7", "border": "#92400E", "accent": "#D97706", "badge_bg": "#FEF3C7", "radius": 12, "dash": (4, 2), "header_tint": "#FFFBEB"},
    {"bg": "#F7FFFB", "border": "#065F46", "accent": "#10B981", "badge_bg": "#ECFDF5", "radius": 6, "dash": None, "header_tint": "#F0FDF4"},
    {"bg": "#FDF7FF", "border": "#6B21A8", "accent": "#A855F7", "badge_bg": "#FAF5FF", "radius": 14, "dash": (6, 3), "header_tint": "#FAF5FF"},
    {"bg": "#F7FAFF", "border": "#1E40AF", "accent": "#3B82F6", "badge_bg": "#EFF6FF", "radius": 4, "dash": None, "header_tint": "#EFF6FF"},
]

BW_CARD_THEMES = [
    {"bg": "#FFFFFF", "border": "#111827", "accent": "#111827", "badge_bg": "#F9FAFB", "radius": 8, "dash": None, "header_tint": "#F3F4F6"},
    {"bg": "#FFFFFF", "border": "#374151", "accent": "#374151", "badge_bg": "#FFFFFF", "radius": 12, "dash": (4, 2), "header_tint": "#FFFFFF"},
    {"bg": "#FFFFFF", "border": "#1F2937", "accent": "#1F2937", "badge_bg": "#F3F4F6", "radius": 5, "dash": (6, 3), "header_tint": "#F9FAFB"},
]


def _bold_font_for(font_name):
    return {
        "Helvetica": "Helvetica-Bold",
        "Times-Roman": "Times-Bold",
        "Courier": "Courier-Bold",
    }.get(font_name, font_name)


def _normalize_asset_key(name):
    base = re.sub(r"\.[^.]+$", "", (name or "").strip().lower())
    clean = re.sub(r"[^a-z0-9]+", " ", base).strip()
    aliases = {
        "lama": "llama",
        "leo": "lion",
        "rhinocero": "rhinoceros",
        "rhinoceros": "rhinoceros",
        "sloths": "sloth",
        "birds": "bird",
        "apples": "apple",
    }
    if clean in aliases:
        return aliases[clean]
    if clean.endswith("s") and len(clean) > 3 and not clean.endswith(("ss", "us", "is")):
        singular = clean[:-1]
        return aliases.get(singular, singular)
    return clean


def _safe_int(val, default=0):
    try:
        if isinstance(val, bool):
            return default
        return int(float(str(val).strip()))
    except Exception:
        return default


def _prepare_image_reader(image_bytes, is_bw=False, alpha=1.0):
    if not image_bytes:
        return None
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
        if is_bw:
            gray = ImageOps.grayscale(img).convert("RGBA")
            r, g, b, _ = gray.split()
            _, _, _, a = img.split()
            img = Image.merge("RGBA", (r, g, b, a))
        if alpha < 1.0:
            r, g, b, a = img.split()
            a = a.point(lambda px: int(px * max(0.0, min(1.0, alpha))))
            img = Image.merge("RGBA", (r, g, b, a))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return ImageReader(buf)
    except Exception:
        return None


def _build_asset_lookup(asset_bank, asset_names=None, is_bw=False):
    lookup = {}
    if isinstance(asset_bank, dict):
        for k, raw in asset_bank.items():
            reader = _prepare_image_reader(raw, is_bw=is_bw, alpha=0.98)
            if reader:
                key = _normalize_asset_key(str(k))
                if key:
                    lookup[key] = reader
    elif isinstance(asset_bank, list):
        names = asset_names or []
        for idx, raw in enumerate(asset_bank):
            reader = _prepare_image_reader(raw, is_bw=is_bw, alpha=0.98)
            if not reader:
                continue
            label = names[idx] if idx < len(names) else f"item_{idx}"
            key = _normalize_asset_key(str(label))
            if key:
                lookup[key] = reader
    return lookup


def _resolve_asset_reader(asset_name, q_text, lookup, fallback_reader=None):
    candidates = []
    if asset_name:
        candidates.append(_normalize_asset_key(asset_name))
    match = re.search(r"\(([^)]+)\)", q_text or "")
    if match:
        candidates.append(_normalize_asset_key(match.group(1)))
    m_count = re.search(r"count\s+([^:]+):", (q_text or "").lower())
    if m_count:
        candidates.append(_normalize_asset_key(m_count.group(1)))

    for cand in candidates:
        if cand and cand in lookup:
            return lookup[cand]
    for cand in candidates:
        if not cand:
            continue
        pattern = r"\b" + re.escape(cand) + r"\b"
        for k, reader in lookup.items():
            if re.search(pattern, k):
                return reader
    if fallback_reader is not None:
        return fallback_reader
    if lookup:
        return next(iter(lookup.values()))
    return None


def _clean_question_text(q_text):
    txt = str(q_text or "")
    txt = re.sub(r"\s*[\(\[]?\s*_*\s*[\)\]]\s*", " ", txt)
    txt = txt.replace("rhinocero", "rhinoceros")
    txt = re.sub(r"\s+([?:])", r"\1", txt)
    return " ".join(txt.split()).strip()


def _wrap_text_lines(text, max_chars=60, max_lines=2):
    clean = " ".join((text or "").split())
    if not clean:
        return []
    lines = textwrap.wrap(clean, width=max_chars)
    if len(lines) <= max_lines:
        return lines
    clipped = lines[:max_lines]
    last = clipped[-1]
    if len(last) > 3:
        clipped[-1] = last[:-3].rstrip() + "..."
    return clipped


def _resolve_sizes(grade):
    g = (grade or "").lower()
    if "kindergarten" in g or "อนุบาล" in g or "pre-k" in g:
        return 20, 13.5, 13.5
    return 20, 12, 12


def _resolve_page_border(border_style, page_dict, page_idx):
    if border_style == "Auto Rotate (สลับทุกหน้า)":
        planned = page_dict.get("border") if isinstance(page_dict, dict) else None
        if planned in ROTATABLE_BORDERS:
            return planned
        return ROTATABLE_BORDERS[page_idx % len(ROTATABLE_BORDERS)]
    return border_style or "Double Classic"


def draw_border(c, border_style, is_bw):
    if border_style == "Minimal None":
        return
    stroke_color = colors.black if is_bw else colors.HexColor("#2C3E50")
    accent_color = colors.black if is_bw else colors.HexColor("#3498DB")
    c.setStrokeColor(stroke_color)
    margin = 26

    if border_style == "Double Classic":
        c.setLineWidth(2.4)
        c.rect(margin, margin, PAGE_W - 2 * margin, PAGE_H - 2 * margin)
        c.setLineWidth(0.8)
        c.rect(margin + 5, margin + 5, PAGE_W - 2 * (margin + 5), PAGE_H - 2 * (margin + 5))
    elif border_style == "Dashed Doodle":
        c.setLineWidth(2.0)
        c.setDash(6, 4)
        c.roundRect(margin, margin, PAGE_W - 2 * margin, PAGE_H - 2 * margin, 14)
        c.setDash()
    elif border_style == "Corner Dots":
        c.setLineWidth(1.6)
        c.setStrokeColor(accent_color)
        c.rect(margin, margin, PAGE_W - 2 * margin, PAGE_H - 2 * margin)
        c.setFillColor(accent_color)
        for x in (margin, PAGE_W - margin):
            for y in (margin, PAGE_H - margin):
                c.circle(x, y, 6, fill=1)
    elif border_style == "Rounded Frame":
        c.setLineWidth(2.2)
        c.roundRect(margin, margin, PAGE_W - 2 * margin, PAGE_H - 2 * margin, 18)
    elif border_style == "Scallop / Dotted":
        c.setLineWidth(1.2)
        c.rect(margin + 4, margin + 4, PAGE_W - 2 * (margin + 4), PAGE_H - 2 * (margin + 4))
        c.setFillColor(stroke_color)
        step = 18
        x = margin
        while x <= PAGE_W - margin:
            c.circle(x, PAGE_H - margin, 2.2, fill=1)
            c.circle(x, margin, 2.2, fill=1)
            x += step
        y = margin
        while y <= PAGE_H - margin:
            c.circle(margin, y, 2.2, fill=1)
            c.circle(PAGE_W - margin, y, 2.2, fill=1)
            y += step


def _draw_bg_images(c, image_bytes, image_mode, is_bw, page_idx=0):
    if not image_bytes or image_mode in ("None", "Per-Question Icon"):
        return
    margin = 34
    if image_mode == "Watermark":
        reader = _prepare_image_reader(image_bytes, is_bw=is_bw, alpha=0.10)
        if reader:
            size = 240
            c.drawImage(
                reader,
                (PAGE_W - size) / 2,
                (PAGE_H - size) / 2 - 20,
                width=size,
                height=size,
                preserveAspectRatio=True,
                mask="auto",
            )
    elif image_mode == "Header Mascot":
        if page_idx % 2 == 1:
            return
        reader = _prepare_image_reader(image_bytes, is_bw=is_bw, alpha=0.95)
        if reader:
            c.drawImage(reader, PAGE_W - 118, PAGE_H - 122, width=62, height=62, preserveAspectRatio=True, mask="auto")
    elif image_mode == "Corner Stickers":
        reader = _prepare_image_reader(image_bytes, is_bw=is_bw, alpha=0.9)
        if reader:
            s = 36
            coords = [
                (margin, PAGE_H - margin - s),
                (PAGE_W - margin - s, PAGE_H - margin - s),
                (margin, margin),
                (PAGE_W - margin - s, margin),
            ]
            for x, y in coords:
                c.drawImage(reader, x, y, width=s, height=s, preserveAspectRatio=True, mask="auto")


def _grid_cols_for_count(total):
    if total <= 3:
        return total
    if total <= 6:
        return 3
    if total <= 10:
        return 5
    return 6


def _draw_icon_grid(c, reader, x, y, count, max_w, max_h, strike_last=0, is_bw=False, max_icon_size=40.0, rng=None):
    total = max(0, min(_safe_int(count, 0), 20))
    if total == 0:
        return
    cols = min(total, _grid_cols_for_count(total))
    rows = (total + cols - 1) // cols
    gap = 3 if total <= 10 else 2
    cell_w = (max_w - gap * (cols - 1)) / max(1, cols)
    cell_h = (max_h - gap * (rows - 1)) / max(1, rows)
    size = max(14.0, min(cell_w, cell_h, max_icon_size))

    grid_w = cols * size + (cols - 1) * gap
    start_x = x + max(0.0, (max_w - grid_w) / 2.0)

    jitter = rng.choice([-1.2, 0.0, 1.2]) if rng else 0.0
    strike_start = max(0, total - max(0, _safe_int(strike_last, 0)))
    for i in range(total):
        r_idx = i // cols
        c_idx = i % cols
        ix = start_x + c_idx * (size + gap) + (jitter if (i % 2 == 1) else 0.0)
        iy = y + max_h - (r_idx + 1) * size - r_idx * gap
        c.drawImage(reader, ix, iy, width=size, height=size, preserveAspectRatio=True, mask="auto")
        if strike_last > 0 and i >= strike_start:
            c.setStrokeColor(colors.black if is_bw else colors.HexColor("#C0392B"))
            c.setLineWidth(1.8)
            c.line(ix + 2, iy + 2, ix + size - 2, iy + size - 2)
            c.line(ix + 2, iy + size - 2, ix + size - 2, iy + 2)


def _clamp_slot_to_card(ax, ay, aw, ah, x, box_bottom, col_width, box_h, strip_h=20.0):
    pad = 6.0
    aw = min(aw, max(24.0, col_width - 2 * pad))
    ah = min(ah, max(18.0, box_h - strip_h - 2 * pad))
    min_x = x + pad
    max_x = x + col_width - pad - aw
    min_y = box_bottom + pad
    max_y = box_bottom + box_h - strip_h - pad - ah
    ax = max(min_x, min(ax, max_x)) if max_x >= min_x else min_x
    ay = max(min_y, min(ay, max_y)) if max_y >= min_y else min_y
    return ax, ay, aw, ah


def _compute_answer_slot(
    kind,
    answer_style,
    x,
    box_bottom,
    col_width,
    box_h,
    vis_bottom,
    vis_h,
    is_answer_key,
    page_idx=0,
    card_idx=0,
    strip_h=20.0,
):
    """คำนวณตำแหน่ง (ax, ay, aw, ah, pos, style) ของกรอบคำตอบตามเรื่อง + กันชนไม่ให้ทับโซนภาพ"""
    style = (answer_style or "").strip().lower()
    if not style:
        if kind == "compare_pair":
            style = "center_badge"
        elif kind == "pattern":
            style = "sequence_slot"
        elif kind in ("add_pair", "sub_pair"):
            style = "inline_box"
        else:
            style = ("bottom_tray", "inline_box", "choice_pills")[(page_idx + card_idx) % 3]

    if is_answer_key:
        aw, ah = 76.0, 20.0
    elif style == "choice_pills":
        aw, ah = min(84.0, col_width * 0.45), 22.0
    elif style == "center_badge":
        aw, ah = 36.0, 24.0
    elif style == "sequence_slot":
        aw, ah = 36.0, 26.0
    elif style == "bottom_tray":
        aw, ah = min(110.0, col_width * 0.55), 21.0
    else:
        aw, ah = 44.0, 22.0

    if style == "center_badge":
        ax = x + (col_width - aw) / 2.0
        ay = vis_bottom + (vis_h - ah) / 2.0
        pos = "center"
    elif style == "sequence_slot":
        ax = x + col_width - aw - 8.0
        ay = vis_bottom + (vis_h - ah) / 2.0
        pos = "right"
    elif style == "choice_pills":
        ax = x + col_width - aw - 8.0
        ay = box_bottom + 6.0
        pos = "bottom_right"
    elif style == "bottom_tray":
        ax = x + (col_width - aw) / 2.0
        ay = box_bottom + 5.0
        pos = "bottom_center"
    else:
        ax = x + col_width - aw - 8.0
        ay = vis_bottom + (vis_h - ah) / 2.0
        pos = "right"

    ax, ay, aw, ah = _clamp_slot_to_card(ax, ay, aw, ah, x, box_bottom, col_width, box_h, strip_h=strip_h)
    return ax, ay, aw, ah, pos, style


def _draw_pattern_strip(
    c,
    seq,
    lookup,
    fallback_reader,
    x,
    vis_bottom,
    vis_w,
    vis_h,
):
    items = [str(s) for s in (seq or []) if str(s).strip()]
    if not items:
        return
    slots = len(items)
    gap = 4.0
    slot_size = max(14.0, min(vis_h - 4.0, (vis_w - gap * (slots - 1)) / slots))
    total_w = slots * slot_size + gap * (slots - 1)
    sx = x + max(0.0, (vis_w - total_w) / 2.0)
    sy = vis_bottom + (vis_h - slot_size) / 2.0

    for s_name in items:
        s_reader = _resolve_asset_reader(s_name, "", lookup, fallback_reader=fallback_reader)
        if s_reader:
            c.drawImage(s_reader, sx, sy, width=slot_size, height=slot_size, preserveAspectRatio=True, mask="auto")
        sx += slot_size + gap


def draw_single_page(
    c,
    design_data,
    questions,
    page_num,
    font_name,
    border_style,
    is_bw,
    is_answer_key=False,
    grade="",
    image_bytes=None,
    image_mode="None",
    asset_bank=None,
    asset_names=None,
    visual_mode="topic_driven",
    layout_mode="grid_2x6",
    page_idx=0,
):
    design_data = design_data if isinstance(design_data, dict) else {}
    questions = questions if isinstance(questions, list) else []
    rng = random.Random(page_idx * 97 + (1000 if is_answer_key else 0) + len(questions))

    themes = BW_CARD_THEMES if is_bw else CARD_THEMES
    theme = themes[page_idx % len(themes)]

    draw_border(c, border_style, is_bw)
    _draw_bg_images(c, image_bytes, image_mode, is_bw, page_idx=page_idx)

    title_size, inst_size, q_size = _resolve_sizes(grade)
    bold_font = _bold_font_for(font_name)
    primary_text = colors.black
    accent_text = colors.black if is_bw else colors.HexColor(theme["accent"])
    answer_color = colors.HexColor("#111827") if is_bw else colors.HexColor("#B91C1C")

    # Metadata Row
    c.setFont(font_name, 9.5)
    c.setFillColor(primary_text)
    c.drawString(44, PAGE_H - 50, "Name: _____________________")
    c.drawString(PAGE_W - 222, PAGE_H - 50, "Date: __________")
    c.drawString(PAGE_W - 114, PAGE_H - 50, "Score: ___/___")

    # Title Banner
    title_text = str(design_data.get("worksheet_header_title") or design_data.get("tpt_title") or "Worksheet")
    if is_answer_key:
        title_text = f"{title_text}  [ANSWER KEY]"
    has_mascot = image_mode == "Header Mascot" and (page_idx % 2 == 0)
    title_x = (PAGE_W / 2 - 26) if has_mascot else (PAGE_W / 2)

    c.setFont(bold_font, title_size)
    c.setFillColor(answer_color if is_answer_key else accent_text)
    title_lines = _wrap_text_lines(title_text, max_chars=42, max_lines=1)
    c.drawCentredString(title_x, PAGE_H - 80, title_lines[0] if title_lines else title_text)

    # Instructions
    inst_lines = _wrap_text_lines(design_data.get("student_instructions", ""), max_chars=68, max_lines=2)
    c.setFont(font_name, inst_size)
    c.setFillColor(primary_text)
    inst_y = PAGE_H - 102
    for line in inst_lines:
        c.drawCentredString(title_x, inst_y, line)
        inst_y -= (inst_size + 3.5)

    divider_y = min(inst_y - 4, PAGE_H - 134)
    c.setStrokeColor(colors.HexColor(theme["border"]))
    c.setLineWidth(1.0)
    c.line(44, divider_y, PAGE_W - 44, divider_y)

    usable_questions = questions[:12]
    if layout_mode == "compact_3x4" and len(usable_questions) >= 9:
        cols, rows, max_items = 3, 4, 12
    else:
        cols = 2
        max_items = min(12, max(1, len(usable_questions)))
        rows = max(1, (max_items + cols - 1) // cols)

    left_margin = 42
    right_margin = 42
    col_gap = 10 if cols == 3 else 12
    col_width = (PAGE_W - left_margin - right_margin - col_gap * (cols - 1)) / cols
    start_y = divider_y - 12
    bottom_limit = 38
    row_gap = 8
    row_height = (start_y - bottom_limit) / rows
    box_h = max(64.0, row_height - row_gap)

    lookup = _build_asset_lookup(asset_bank, asset_names=asset_names, is_bw=is_bw)
    fallback_reader = _prepare_image_reader(image_bytes, is_bw=is_bw, alpha=0.98)
    has_any_asset = bool(lookup or fallback_reader)

    blueprints = design_data.get("page_blueprints") if isinstance(design_data.get("page_blueprints"), list) else []
    page_bp = blueprints[page_idx] if page_idx < len(blueprints) and isinstance(blueprints[page_idx], dict) else {}
    bp_answer_style = str(page_bp.get("answer_style") or "")

    for idx, item in enumerate(usable_questions[:max_items]):
        col = idx % cols
        row = idx // cols
        x = left_margin + col * (col_width + col_gap)
        box_top = start_y - row * row_height
        box_bottom = box_top - box_h
        radius = min(theme["radius"], box_h / 4.0)

        # Card Background + Varied Border Style
        c.setFillColor(colors.HexColor(theme["bg"]))
        c.setStrokeColor(colors.HexColor(theme["border"]))
        c.setLineWidth(0.95)
        if theme["dash"]:
            c.setDash(*theme["dash"])
        c.roundRect(x, box_bottom, col_width, box_h, radius, fill=1, stroke=1)
        if theme["dash"]:
            c.setDash()

        # Subtle Top Header Strip inside Card
        strip_h = 20
        c.setFillColor(colors.HexColor(theme["header_tint"]))
        c.rect(x + 1, box_top - strip_h, col_width - 2, strip_h - 1, fill=1, stroke=0)

        if not isinstance(item, dict):
            item = {"q": str(item or ""), "a": "", "kind": "math", "vals": {}}
        q_text = _clean_question_text(item.get("q", ""))
        a_text = str(item.get("a", ""))
        kind = str(item.get("kind", "math"))
        raw_vals = item.get("vals")
        vals = raw_vals if isinstance(raw_vals, dict) else {}
        asset_name = str(vals.get("asset", ""))
        item_answer_style = str(item.get("answer_style") or vals.get("answer_style") or bp_answer_style)

        # Zone 1: Question Header
        eff_q_size = 10.2 if cols == 3 else min(q_size, 12.0)
        full_q = f"{idx + 1}. {q_text}"
        q_lines = _wrap_text_lines(full_q, max_chars=34 if cols == 3 else 48, max_lines=1)
        c.setFont(bold_font, eff_q_size)
        c.setFillColor(primary_text)
        qy = box_top - 14
        if q_lines:
            c.drawString(x + 8, qy, q_lines[0])

        # Base Visual Area
        vis_bottom = box_bottom + 5
        vis_top = box_top - strip_h - 3
        vis_h = max(24.0, vis_top - vis_bottom)
        vis_w = col_width - 16

        # Zone 3: Answer Slot (คำนวณตำแหน่งตามเรื่อง/Activity Spec + กันชนไม่ให้ทับโซนภาพ)
        ax, ay, aw, ah, slot_pos, resolved_style = _compute_answer_slot(
            kind,
            item_answer_style,
            x,
            box_bottom,
            col_width,
            box_h,
            vis_bottom,
            vis_h,
            is_answer_key,
            page_idx=page_idx,
            card_idx=idx,
            strip_h=strip_h,
        )

        # ปรับพื้นที่โซนภาพให้หลบกรอบคำตอบเสมอ
        eff_vis_x = x + 8
        eff_vis_w = vis_w
        eff_vis_bottom = vis_bottom
        eff_vis_h = vis_h

        if slot_pos in ("right", "bottom_right"):
            eff_vis_w = max(24.0, (ax - 6.0) - eff_vis_x)
        elif slot_pos == "bottom_center":
            eff_vis_bottom = ay + ah + 5.0
            eff_vis_h = max(20.0, vis_top - eff_vis_bottom)

        reader = _resolve_asset_reader(asset_name, q_text, lookup, fallback_reader=fallback_reader)
        should_draw_grid = has_any_asset and (
            visual_mode in ("topic_driven", "pattern_visual")
            or visual_mode != "auto_math"
            or kind in ("count", "compare_pair", "add_pair", "sub_pair", "pattern")
        )

        if should_draw_grid:
            if kind == "pattern":
                _draw_pattern_strip(
                    c,
                    vals.get("sequence"),
                    lookup,
                    reader,
                    eff_vis_x,
                    eff_vis_bottom,
                    eff_vis_w,
                    eff_vis_h,
                )
            elif reader is not None and kind == "count":
                cnt = _safe_int(vals.get("count", a_text if a_text.isdigit() else 1), 1)
                _draw_icon_grid(c, reader, eff_vis_x, eff_vis_bottom, cnt, eff_vis_w, eff_vis_h, is_bw=is_bw, max_icon_size=40.0, rng=rng)
            elif reader is not None and kind == "compare_pair":
                left_w = max(18.0, (ax - 6.0) - eff_vis_x)
                right_x = ax + aw + 6.0
                right_w = max(18.0, (x + col_width - 8.0) - right_x)
                c.setFont(bold_font, 9)
                c.setFillColor(primary_text)
                c.drawString(eff_vis_x, vis_top - 9, "A")
                _draw_icon_grid(c, reader, eff_vis_x, eff_vis_bottom, _safe_int(vals.get("a", 1), 1), left_w, eff_vis_h - 8, is_bw=is_bw, max_icon_size=30.0, rng=rng)
                c.drawString(right_x, vis_top - 9, "B")
                _draw_icon_grid(c, reader, right_x, eff_vis_bottom, _safe_int(vals.get("b", 1), 1), right_w, eff_vis_h - 8, is_bw=is_bw, max_icon_size=30.0, rng=rng)
            elif reader is not None and kind == "add_pair":
                a_cnt = _safe_int(vals.get("a", 1), 1)
                b_cnt = _safe_int(vals.get("b", 1), 1)
                half_w = max(16.0, (eff_vis_w - 22.0) / 2.0)
                _draw_icon_grid(c, reader, eff_vis_x, eff_vis_bottom, a_cnt, half_w, eff_vis_h, is_bw=is_bw, max_icon_size=30.0, rng=rng)
                c.setFont(bold_font, 13)
                c.setFillColor(primary_text)
                c.drawCentredString(eff_vis_x + half_w + 11.0, eff_vis_bottom + eff_vis_h / 2.0 - 4.0, "+")
                _draw_icon_grid(c, reader, eff_vis_x + half_w + 22.0, eff_vis_bottom, b_cnt, half_w, eff_vis_h, is_bw=is_bw, max_icon_size=30.0, rng=rng)
            elif reader is not None and kind == "sub_pair":
                a_cnt = _safe_int(vals.get("a", 2), 2)
                b_cnt = _safe_int(vals.get("b", 1), 1)
                _draw_icon_grid(c, reader, eff_vis_x, eff_vis_bottom, a_cnt, eff_vis_w, eff_vis_h, strike_last=b_cnt, is_bw=is_bw, max_icon_size=38.0, rng=rng)
            elif image_mode == "Per-Question Icon" and reader is not None:
                c.drawImage(reader, eff_vis_x, eff_vis_bottom, width=32, height=32, preserveAspectRatio=True, mask="auto")
        elif image_mode == "Per-Question Icon" and reader is not None:
            c.drawImage(reader, eff_vis_x, eff_vis_bottom, width=32, height=32, preserveAspectRatio=True, mask="auto")

        # วาดกรอบคำตอบทับโซนว่างที่กันไว้แล้ว
        if is_answer_key:
            c.setFillColor(colors.HexColor(theme["badge_bg"]))
            c.setStrokeColor(answer_color)
            c.setLineWidth(0.9)
            c.roundRect(ax, ay, aw, ah, 5, fill=1, stroke=1)
            ans_asset = vals.get("answer_asset")
            ans_reader = _resolve_asset_reader(str(ans_asset), "", lookup, fallback_reader=None) if (kind == "pattern" and ans_asset) else None
            if ans_reader is not None:
                pad = 2.5
                c.drawImage(ans_reader, ax + pad, ay + pad, width=max(8.0, aw - 2 * pad), height=max(8.0, ah - 2 * pad), preserveAspectRatio=True, mask="auto")
            else:
                c.setFont(bold_font, 9.5)
                c.setFillColor(answer_color)
                ans_label = _wrap_text_lines(f"Ans: {a_text}", max_chars=12, max_lines=1)
                c.drawCentredString(ax + aw / 2.0, ay + 6.0, ans_label[0] if ans_label else f"Ans: {a_text}")
        else:
            c.setFillColor(colors.white)
            c.setStrokeColor(colors.HexColor(theme["border"]))
            c.setLineWidth(1.0)
            c.roundRect(ax, ay, aw, ah, 4, fill=1, stroke=1)
            if resolved_style == "choice_pills" and aw >= 40:
                c.setDash(2, 2)
                c.line(ax + aw / 2.0, ay + 2, ax + aw / 2.0, ay + ah - 2)
                c.setDash()
            elif kind == "pattern" or resolved_style == "sequence_slot":
                c.setFont(bold_font, 12)
                c.setFillColor(colors.HexColor(theme["border"]))
                c.drawCentredString(ax + aw / 2.0, ay + 7.0, "?")


def build_pdf_bytes(
    design_data,
    pages_data,
    font_name="Helvetica",
    border_style="Auto Rotate (สลับทุกหน้า)",
    is_bw=False,
    include_keys=True,
    grade="",
    image_bytes=None,
    image_mode="None",
    asset_bank=None,
    asset_names=None,
    visual_mode="topic_driven",
):
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    safe_pages = pages_data if isinstance(pages_data, list) else []

    for idx, p in enumerate(safe_pages):
        p_dict = p if isinstance(p, dict) else {}
        page_border = _resolve_page_border(border_style, p_dict, idx)
        layout_mode = str(p_dict.get("layout") or "grid_2x6")
        draw_single_page(
            c,
            design_data,
            p_dict.get("questions", []),
            p_dict.get("page_num", idx + 1),
            font_name,
            page_border,
            is_bw,
            is_answer_key=False,
            grade=grade,
            image_bytes=image_bytes,
            image_mode=image_mode,
            asset_bank=asset_bank,
            asset_names=asset_names,
            visual_mode=visual_mode,
            layout_mode=layout_mode,
            page_idx=idx,
        )
        c.showPage()

    if include_keys:
        for idx, p in enumerate(safe_pages):
            p_dict = p if isinstance(p, dict) else {}
            page_border = _resolve_page_border(border_style, p_dict, idx)
            layout_mode = str(p_dict.get("layout") or "grid_2x6")
            draw_single_page(
                c,
                design_data,
                p_dict.get("questions", []),
                p_dict.get("page_num", idx + 1),
                font_name,
                page_border,
                is_bw,
                is_answer_key=True,
                grade=grade,
                image_bytes=image_bytes,
                image_mode=image_mode,
                asset_bank=asset_bank,
                asset_names=asset_names,
                visual_mode=visual_mode,
                layout_mode=layout_mode,
                page_idx=idx,
            )
            c.showPage()

    c.save()
    buffer.seek(0)
    return buffer.getvalue()


def pdf_page_count(pdf_bytes):
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    return len(doc)


def pdf_page_to_image(pdf_bytes, page_index=0, dpi=160):
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc.load_page(page_index)
    pix = page.get_pixmap(dpi=dpi)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
