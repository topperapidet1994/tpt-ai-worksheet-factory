import io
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


def _bold_font_for(font_name):
    return {
        "Helvetica": "Helvetica-Bold",
        "Times-Roman": "Times-Bold",
        "Courier": "Courier-Bold",
    }.get(font_name, font_name)


def _normalize_asset_key(name):
    base = re.sub(r"\.[^.]+$", "", (name or "").strip().lower())
    clean = re.sub(r"[^a-z0-9]+", " ", base).strip()
    if clean.endswith("s") and len(clean) > 3 and not clean.endswith("ss"):
        clean = clean[:-1]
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
            reader = _prepare_image_reader(raw, is_bw=is_bw, alpha=0.96)
            if reader:
                key = _normalize_asset_key(str(k))
                if key:
                    lookup[key] = reader
    elif isinstance(asset_bank, list):
        names = asset_names or []
        for idx, raw in enumerate(asset_bank):
            reader = _prepare_image_reader(raw, is_bw=is_bw, alpha=0.96)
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

    # 1. จับคู่ชื่อตรงเป๊ะก่อน
    for cand in candidates:
        if cand and cand in lookup:
            return lookup[cand]

    # 2. จับคู่แบบเต็มคำ (ลดเคสชื่อย่อไปชนคำอื่นผิด)
    for cand in candidates:
        if not cand:
            continue
        pattern = r"\b" + re.escape(cand) + r"\b"
        for k, reader in lookup.items():
            if re.search(pattern, k):
                return reader

    # 3. Fallback ไปที่รูปที่ผู้ใช้แนบหรือภาพแรกเฉพาะเมื่อไม่มีชื่อตรง
    if fallback_reader is not None:
        return fallback_reader
    if lookup:
        return next(iter(lookup.values()))
    return None


def _wrap_text_lines(text, max_chars=54, max_lines=2):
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
        return 20, 18, 18
    return 20, 12, 13


def _resolve_page_border(border_style, page_dict, page_idx):
    if border_style == "Auto Rotate (สลับทุกหน้า)":
        planned = page_dict.get("border") if isinstance(page_dict, dict) else None
        if planned in ROTATABLE_BORDERS:
            return planned
        return ROTATABLE_BORDERS[page_idx % len(ROTATABLE_BORDERS)]
    return border_style or "Double Classic"


def draw_border(c, border_style, is_bw):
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
        reader = _prepare_image_reader(image_bytes, is_bw=is_bw, alpha=0.12)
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
            c.drawImage(reader, PAGE_W - 118, PAGE_H - 122, width=68, height=68, preserveAspectRatio=True, mask="auto")
    elif image_mode == "Corner Stickers":
        reader = _prepare_image_reader(image_bytes, is_bw=is_bw, alpha=0.9)
        if reader:
            s = 42
            coords = [
                (margin, PAGE_H - margin - s),
                (PAGE_W - margin - s, PAGE_H - margin - s),
                (margin, margin),
                (PAGE_W - margin - s, margin),
            ]
            for x, y in coords:
                c.drawImage(reader, x, y, width=s, height=s, preserveAspectRatio=True, mask="auto")


def _draw_icon_grid(c, reader, x, y, count, max_w, max_h, strike_last=0):
    total = max(0, min(_safe_int(count, 0), 20))
    if total == 0:
        return
    cols = 5 if total > 5 else total
    rows = (total + cols - 1) // cols
    gap = 4
    cell_w = (max_w - gap * (cols - 1)) / max(1, cols)
    cell_h = (max_h - gap * (rows - 1)) / max(1, rows)
    size = max(10.0, min(cell_w, cell_h, 24.0))

    strike_start = max(0, total - max(0, _safe_int(strike_last, 0)))
    for i in range(total):
        r_idx = i // cols
        c_idx = i % cols
        ix = x + c_idx * (size + gap)
        iy = y + max_h - (r_idx + 1) * size - r_idx * gap
        c.drawImage(reader, ix, iy, width=size, height=size, preserveAspectRatio=True, mask="auto")
        if strike_last > 0 and i >= strike_start:
            c.setStrokeColor(colors.red)
            c.setLineWidth(1.5)
            c.line(ix, iy, ix + size, iy + size)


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
    visual_mode="auto_math",
    layout_mode="grid_2x6",
    page_idx=0,
):
    design_data = design_data if isinstance(design_data, dict) else {}
    questions = questions if isinstance(questions, list) else []

    draw_border(c, border_style, is_bw)
    _draw_bg_images(c, image_bytes, image_mode, is_bw, page_idx=page_idx)

    title_size, inst_size, q_size = _resolve_sizes(grade)
    bold_font = _bold_font_for(font_name)
    primary_text = colors.black
    accent_text = colors.black if is_bw else colors.HexColor("#1F618D")
    answer_color = colors.HexColor("#444444") if is_bw else colors.HexColor("#E74C3C")

    c.setFont(font_name, 10)
    c.setFillColor(primary_text)
    c.drawString(44, PAGE_H - 52, "Name: _____________________")
    c.drawString(PAGE_W - 225, PAGE_H - 52, "Date: ___________")
    c.drawString(PAGE_W - 112, PAGE_H - 52, "Score: ___/___")

    title_text = str(design_data.get("worksheet_header_title", "Worksheet") or "Worksheet")
    if is_answer_key:
        title_text = f"{title_text} [KEY]"
    c.setFont(bold_font, title_size)
    c.setFillColor(answer_color if is_answer_key else accent_text)
    has_mascot = image_mode == "Header Mascot" and (page_idx % 2 == 0)
    title_x = (PAGE_W / 2 - 28) if has_mascot else (PAGE_W / 2)
    c.drawCentredString(title_x, PAGE_H - 84, title_text)

    max_chars = 48 if inst_size >= 18 else 70
    inst_lines = _wrap_text_lines(design_data.get("student_instructions", ""), max_chars=max_chars, max_lines=2)
    c.setFont(font_name, inst_size)
    c.setFillColor(primary_text)
    inst_y = PAGE_H - 110
    for line in inst_lines:
        c.drawCentredString(title_x, inst_y, line)
        inst_y -= (inst_size + 4)

    divider_y = min(inst_y - 4, PAGE_H - 134)
    c.setStrokeColor(colors.grey if is_bw else colors.HexColor("#BDC3C7"))
    c.setLineWidth(1)
    c.line(44, divider_y, PAGE_W - 44, divider_y)

    usable_questions = questions[:12]
    if layout_mode == "compact_3x4" and len(usable_questions) >= 9:
        cols = 3
        rows = 4
        max_items = 12
    else:
        cols = 2
        max_items = min(12, max(1, len(usable_questions)))
        rows = max(1, (max_items + cols - 1) // cols)

    left_margin = 44
    right_margin = 44
    col_gap = 12 if cols == 3 else 14
    col_width = (PAGE_W - left_margin - right_margin - col_gap * (cols - 1)) / cols
    start_y = divider_y - 16
    bottom_limit = 58
    row_gap = 8 if rows >= 6 else 10
    row_height = (start_y - bottom_limit) / rows
    box_h = max(48.0, row_height - row_gap)

    lookup = _build_asset_lookup(asset_bank, asset_names=asset_names, is_bw=is_bw)
    fallback_reader = _prepare_image_reader(image_bytes, is_bw=is_bw, alpha=0.96)

    for idx, item in enumerate(usable_questions[:max_items]):
        col = idx % cols
        row = idx // cols
        x = left_margin + col * (col_width + col_gap)
        box_top = start_y - row * row_height
        box_bottom = box_top - box_h

        c.setStrokeColor(colors.lightgrey if not is_bw else colors.grey)
        c.setLineWidth(0.75)
        c.roundRect(x, box_bottom, col_width, box_h, 6)

        if not isinstance(item, dict):
            item = {"q": str(item or ""), "a": "", "kind": "math", "vals": {}}
        q_text = str(item.get("q", ""))
        a_text = str(item.get("a", ""))
        kind = str(item.get("kind", "math"))
        raw_vals = item.get("vals")
        vals = raw_vals if isinstance(raw_vals, dict) else {}
        asset_name = str(vals.get("asset", ""))

        eff_q_size = 12 if cols == 3 else q_size
        label = f"{idx + 1}. {q_text}"
        while eff_q_size > 10 and c.stringWidth(label, bold_font, eff_q_size) > (col_width - 16):
            eff_q_size -= 1

        c.setFont(bold_font, eff_q_size)
        c.setFillColor(primary_text)
        c.drawString(x + 8, box_top - eff_q_size - 6, label)

        reader = _resolve_asset_reader(asset_name, q_text, lookup, fallback_reader=fallback_reader)
        vis_bottom = box_bottom + (24 if is_answer_key else 8)
        vis_h = max(18.0, (box_top - eff_q_size - 12) - vis_bottom)

        should_draw_grid = reader is not None and (
            visual_mode != "auto_math" or kind in ("count", "compare_pair", "add_pair", "sub_pair")
        )

        if should_draw_grid:
            if kind == "count":
                cnt = _safe_int(vals.get("count", a_text if a_text.isdigit() else 1), 1)
                _draw_icon_grid(c, reader, x + 10, vis_bottom, cnt, col_width - 24, vis_h)
            elif kind == "compare_pair":
                a_cnt = _safe_int(vals.get("a", 1), 1)
                b_cnt = _safe_int(vals.get("b", 1), 1)
                half_w = (col_width - 42) / 2
                c.setFont(font_name, 10)
                c.drawString(x + 10, vis_bottom + vis_h - 12, "A:")
                _draw_icon_grid(c, reader, x + 24, vis_bottom, a_cnt, half_w - 12, vis_h - 2)
                c.drawString(x + col_width / 2 + 2, vis_bottom + vis_h - 12, "B:")
                _draw_icon_grid(c, reader, x + col_width / 2 + 16, vis_bottom, b_cnt, half_w - 12, vis_h - 2)
            elif kind == "add_pair":
                a_cnt = _safe_int(vals.get("a", 1), 1)
                b_cnt = _safe_int(vals.get("b", 1), 1)
                half_w = (col_width - 44) / 2
                _draw_icon_grid(c, reader, x + 10, vis_bottom, a_cnt, half_w, vis_h)
                c.setFont(bold_font, 14)
                c.drawCentredString(x + col_width / 2, vis_bottom + vis_h / 2 - 4, "+")
                _draw_icon_grid(c, reader, x + col_width / 2 + 12, vis_bottom, b_cnt, half_w, vis_h)
            elif kind == "sub_pair":
                a_cnt = _safe_int(vals.get("a", 2), 2)
                b_cnt = _safe_int(vals.get("b", 1), 1)
                _draw_icon_grid(c, reader, x + 10, vis_bottom, a_cnt, col_width - 24, vis_h, strike_last=b_cnt)
            elif image_mode == "Per-Question Icon":
                c.drawImage(reader, x + col_width - 30, box_bottom + 8, width=22, height=22, preserveAspectRatio=True, mask="auto")
        elif image_mode == "Per-Question Icon" and reader:
            c.drawImage(reader, x + col_width - 30, box_bottom + 8, width=22, height=22, preserveAspectRatio=True, mask="auto")

        if is_answer_key:
            ans_size = max(11, min(eff_q_size, 15))
            c.setFont(bold_font, ans_size)
            c.setFillColor(answer_color)
            c.drawRightString(x + col_width - 10, box_bottom + 8, f"Ans: {a_text}")

    c.setFont(font_name, 9)
    c.setFillColor(colors.grey)
    c.drawCentredString(
        PAGE_W / 2,
        36,
        f"Page {page_num} | Size: 8.5 x 11 in (US Letter) | Generated for Classroom Use",
    )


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
    visual_mode="auto_math",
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
