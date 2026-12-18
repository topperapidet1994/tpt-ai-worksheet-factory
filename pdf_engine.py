import io
import textwrap
import fitz  # PyMuPDF สำหรับแปลง PDF เป็นภาพพรีวิวคมชัด
from PIL import Image, ImageOps
from reportlab.lib.pagesizes import letter  # 8.5 x 11 inches (612 x 792 pt)
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader

PAGE_W, PAGE_H = letter

AVAILABLE_FONTS = [
    "Helvetica",
    "Times-Roman",
    "Courier",
]

AVAILABLE_BORDERS = [
    "Double Classic",
    "Dashed Doodle",
    "Corner Dots",
    "Rounded Frame",
    "Scallop / Dotted",
    "Minimal None",
]

IMAGE_MODES = [
    "None",
    "Header Mascot",
    "Corner Stickers",
    "Watermark",
    "Per-Question Icon",
]


def _bold_font_for(font_name: str) -> str:
    if font_name == "Helvetica":
        return "Helvetica-Bold"
    if font_name == "Times-Roman":
        return "Times-Bold"
    if font_name == "Courier":
        return "Courier-Bold"
    return font_name


def _prepare_image_reader(image_bytes: bytes | None, is_bw: bool = False, alpha: float = 1.0) -> ImageReader | None:
    if not image_bytes:
        return None
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
        if is_bw:
            gray = ImageOps.grayscale(img).convert("RGBA")
            # Preserve original alpha channel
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


def _wrap_text_lines(text: str, max_chars: int = 58, max_lines: int = 2) -> list[str]:
    clean = " ".join((text or "").split())
    if not clean:
        return []
    lines = textwrap.wrap(clean, width=max_chars)
    if len(lines) <= max_lines:
        return lines
    clipped = lines[:max_lines]
    # Trim last line cleanly so it never overflows
    last = clipped[-1]
    if len(last) > 3:
        clipped[-1] = last[:-3].rstrip() + "..."
    return clipped


def _resolve_sizes(grade: str) -> tuple[int, int, int]:
    g = (grade or "").lower()
    if "kindergarten" in g or "อนุบาล" in g or "pre-k" in g:
        # ตามข้อกำหนด: อนุบาล หัวข้อ 20, คำสั่ง 18, โจทย์ 18
        return 20, 18, 18
    return 20, 12, 13


def draw_border(c, border_style: str, is_bw: bool):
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


def _draw_uploaded_images(c, image_bytes: bytes | None, image_mode: str, is_bw: bool):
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
        reader = _prepare_image_reader(image_bytes, is_bw=is_bw, alpha=0.95)
        if reader:
            c.drawImage(
                reader,
                PAGE_W - 118,
                PAGE_H - 122,
                width=68,
                height=68,
                preserveAspectRatio=True,
                mask="auto",
            )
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


def draw_single_page(
    c,
    design_data: dict,
    questions: list,
    page_num: int,
    font_name: str,
    border_style: str,
    is_bw: bool,
    is_answer_key: bool = False,
    grade: str = "",
    image_bytes: bytes | None = None,
    image_mode: str = "None",
):
    draw_border(c, border_style, is_bw)
    _draw_uploaded_images(c, image_bytes, image_mode, is_bw)

    title_size, inst_size, q_size = _resolve_sizes(grade)
    bold_font = _bold_font_for(font_name)

    primary_text = colors.black
    accent_text = colors.black if is_bw else colors.HexColor("#1F618D")
    answer_color = colors.HexColor("#444444") if is_bw else colors.HexColor("#E74C3C")

    # 1. Header fields
    c.setFont(font_name, 10)
    c.setFillColor(primary_text)
    c.drawString(44, PAGE_H - 52, "Name: _____________________")
    c.drawString(PAGE_W - 225, PAGE_H - 52, "Date: ___________")
    c.drawString(PAGE_W - 112, PAGE_H - 52, "Score: ___/___")

    # 2. Title
    title_text = design_data.get("worksheet_header_title", "Worksheet")
    if is_answer_key:
        title_text = f"{title_text} [KEY]"
    c.setFont(bold_font, title_size)
    c.setFillColor(answer_color if is_answer_key else accent_text)
    title_x = (PAGE_W / 2 - 28) if image_mode == "Header Mascot" else (PAGE_W / 2)
    c.drawCentredString(title_x, PAGE_H - 84, title_text)

    # 3. Instructions (wrapped up to 2 lines, never overflows border)
    raw_inst = design_data.get("student_instructions", "")
    max_chars = 50 if inst_size >= 18 else 72
    inst_lines = _wrap_text_lines(raw_inst, max_chars=max_chars, max_lines=2)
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

    # 4. Questions (2 columns, fixed layout for exact answer-key overlay)
    cols = 2
    left_margin = 46
    right_margin = 46
    col_gap = 14
    col_width = (PAGE_W - left_margin - right_margin - col_gap) / cols
    start_y = divider_y - 26
    usable_height = start_y - 72
    rows = 6
    row_height = usable_height / rows

    icon_reader = None
    if image_mode == "Per-Question Icon" and image_bytes:
        icon_reader = _prepare_image_reader(image_bytes, is_bw=is_bw, alpha=0.9)

    for idx, item in enumerate(questions[:12]):
        col = idx % cols
        row = idx // cols
        x = left_margin + col * (col_width + col_gap)
        box_top = start_y - row * row_height
        box_h = row_height - 10
        box_bottom = box_top - box_h

        c.setStrokeColor(colors.lightgrey if not is_bw else colors.grey)
        c.setLineWidth(0.6)
        c.roundRect(x, box_bottom, col_width, box_h, 6)

        q_text = str(item.get("q", ""))
        a_text = str(item.get("a", ""))

        # Auto-shrink slightly only if very long so it never clips box
        eff_q_size = q_size
        text_x = x + 10
        if icon_reader:
            icon_s = min(24, box_h - 10)
            c.drawImage(icon_reader, x + 8, box_bottom + (box_h - icon_s) / 2, width=icon_s, height=icon_s, preserveAspectRatio=True, mask="auto")
            text_x = x + 8 + icon_s + 6

        label = f"{idx + 1}. {q_text}"
        while eff_q_size > 11 and c.stringWidth(label, bold_font, eff_q_size) > (col_width - (text_x - x) - 10):
            eff_q_size -= 1

        c.setFont(bold_font, eff_q_size)
        c.setFillColor(primary_text)
        c.drawString(text_x, box_top - eff_q_size - 8, label)

        if is_answer_key:
            ans_size = max(12, min(eff_q_size, 16))
            c.setFont(bold_font, ans_size)
            c.setFillColor(answer_color)
            c.drawString(text_x + 12, box_bottom + 8, f"Ans: {a_text}")

    # 5. Footer
    c.setFont(font_name, 9)
    c.setFillColor(colors.grey)
    c.drawCentredString(
        PAGE_W / 2,
        36,
        f"Page {page_num} | Size: 8.5 x 11 in (US Letter) | Generated for Classroom Use",
    )


def build_pdf_bytes(
    design_data: dict,
    pages_data: list,
    font_name: str = "Helvetica",
    border_style: str = "Double Classic",
    is_bw: bool = False,
    include_keys: bool = True,
    grade: str = "",
    image_bytes: bytes | None = None,
    image_mode: str = "None",
) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)

    for p in pages_data:
        draw_single_page(
            c,
            design_data,
            p.get("questions", []),
            p.get("page_num", 1),
            font_name,
            border_style,
            is_bw,
            is_answer_key=False,
            grade=grade,
            image_bytes=image_bytes,
            image_mode=image_mode,
        )
        c.showPage()

    if include_keys:
        for p in pages_data:
            draw_single_page(
                c,
                design_data,
                p.get("questions", []),
                p.get("page_num", 1),
                font_name,
                border_style,
                is_bw,
                is_answer_key=True,
                grade=grade,
                image_bytes=image_bytes,
                image_mode=image_mode,
            )
            c.showPage()

    c.save()
    buffer.seek(0)
    return buffer.getvalue()


def pdf_page_count(pdf_bytes: bytes) -> int:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    return len(doc)


def pdf_page_to_image(pdf_bytes: bytes, page_index: int = 0, dpi: int = 160) -> Image.Image:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc.load_page(page_index)
    pix = page.get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    return img
size=letter)

    for p in pages_data:
        draw_single_page(
            c, design_data, p.get("questions", []), p.get("page_num", 1),
            font_name, border_style, is_bw, is_answer_key=False,
            grade=grade, image_bytes=image_bytes, image_mode=image_mode,
            asset_bank=asset_bank, visual_mode=visual_mode,
        )
        c.showPage()

    if include_keys:
        for p in pages_data:
            draw_single_page(
                c, design_data, p.get("questions", []), p.get("page_num", 1),
                font_name, border_style, is_bw, is_answer_key=True,
                grade=grade, image_bytes=image_bytes, image_mode=image_mode,
                asset_bank=asset_bank, visual_mode=visual_mode,
            )
            c.showPage()

    c.save()
    buffer.seek(0)
    return buffer.getvalue()


def pdf_page_count(pdf_bytes: bytes) -> int:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    return len(doc)


def pdf_page_to_image(pdf_bytes: bytes, page_index: int = 0, dpi: int = 160) -> Image.Image:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc.load_page(page_index)
    pix = page.get_pixmap(dpi=dpi)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
               c.setFont(bold_font, 14)
                c.drawCentredString(x + col_width / 2, vis_bottom + vis_h / 2 - 4, "+")
                _draw_icon_grid(c, reader, x + col_width / 2 + 12, vis_bottom, b_cnt, half_w, vis_h)
            elif kind == "sub_pair":
                a_cnt = int(vals.get("a", 2))
                b_cnt = int(vals.get("b", 1))
                _draw_icon_grid(c, reader, x + 10, vis_bottom, a_cnt, col_width - 24, vis_h, strike_last=b_cnt)
        elif image_mode == "Per-Question Icon" and reader:
            c.drawImage(reader, x + col_width - 30, box_bottom + 8, width=22, height=22, preserveAspectRatio=True, mask="auto")

        if is_answer_key:
            ans_size = max(12, min(eff_q_size, 15))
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
    design_data: dict,
    pages_data: list,
    font_name: str = "Helvetica",
    border_style: str = "Double Classic",
    is_bw: bool = False,
    include_keys: bool = True,
    grade: str = "",
    image_bytes: bytes | None = None,
    image_mode: str = "None",
    asset_bank=None,
    asset_names: list[str] | None = None,
    visual_mode: str = "auto_math",
) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)

    for p in pages_data:
        draw_single_page(
            c,
            design_data,
            p.get("questions", []),
            p.get("page_num", 1),
            font_name,
            border_style,
            is_bw,
            is_answer_key=False,
            grade=grade,
            image_bytes=image_bytes,
            image_mode=image_mode,
            asset_bank=asset_bank,
            asset_names=asset_names,
            visual_mode=visual_mode,
        )
        c.showPage()

    if include_keys:
        for p in pages_data:
            draw_single_page(
                c,
                design_data,
                p.get("questions", []),
                p.get("page_num", 1),
                font_name,
                border_style,
                is_bw,
                is_answer_key=True,
                grade=grade,
                image_bytes=image_bytes,
                image_mode=image_mode,
                asset_bank=asset_bank,
                asset_names=asset_names,
                visual_mode=visual_mode,
            )
            c.showPage()

    c.save()
    buffer.seek(0)
    return buffer.getvalue()


def pdf_page_count(pdf_bytes: bytes) -> int:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    return len(doc)


def pdf_page_to_image(pdf_bytes: bytes, page_index: int = 0, dpi: int = 160) -> Image.Image:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc.load_page(page_index)
    pix = page.get_pixmap(dpi=dpi)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
