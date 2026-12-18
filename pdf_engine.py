import io
import fitz  # PyMuPDF สำหรับแปลง PDF เป็นภาพพรีวิวคมชัด
from PIL import Image
from reportlab.lib.pagesizes import letter  # 8.5 x 11 inches (612 x 792 pt)
from reportlab.pdfgen import canvas
from reportlab.lib import colors

PAGE_W, PAGE_H = letter

def draw_border(c, border_style: str, is_bw: bool):
    """วาดกรอบใบงานหลากหลายรูปแบบ"""
    stroke_color = colors.black if is_bw else colors.HexColor("#2C3E50")
    accent_color = colors.black if is_bw else colors.HexColor("#3498DB")
    c.setStrokeColor(stroke_color)
    
    margin = 28
    if border_style == "Double Classic":
        c.setLineWidth(2.5)
        c.rect(margin, margin, PAGE_W - 2*margin, PAGE_H - 2*margin)
        c.setLineWidth(0.8)
        c.rect(margin+5, margin+5, PAGE_W - 2*(margin+5), PAGE_H - 2*(margin+5))
    elif border_style == "Dashed Doodle":
        c.setLineWidth(2)
        c.setDash(6, 4)
        c.roundRect(margin, margin, PAGE_W - 2*margin, PAGE_H - 2*margin, 15)
        c.setDash()
    elif border_style == "Corner Dots":
        c.setLineWidth(1.5)
        c.setStrokeColor(accent_color)
        c.rect(margin, margin, PAGE_W - 2*margin, PAGE_H - 2*margin)
        c.setFillColor(accent_color)
        for x in (margin, PAGE_W - margin):
            for y in (margin, PAGE_H - margin):
                c.circle(x, y, 6, fill=1)
    # "Minimal None" จะไม่วาดกรอบ

def draw_single_page(c, design_data: dict, questions: list, page_num: int, 
                     font_name: str, border_style: str, is_bw: bool, is_answer_key: bool = False):
    """วาดหน้าใบงาน 1 หน้า (ถ้า is_answer_key=True จะพิมพ์เฉลยทับตำแหน่งเดิม)"""
    draw_border(c, border_style, is_bw)
    
    # โทนสี
    primary_text = colors.black
    accent_text = colors.black if is_bw else colors.HexColor("#1F618D")
    answer_color = colors.HexColor("#444444") if is_bw else colors.HexColor("#E74C3C") # สีแดง (หรือเทาเข้มเมื่อเป็น B&W)

    # 1. ส่วนหัว: ชื่อ / วันที่ / คะแนน
    c.setFont(font_name, 10)
    c.setFillColor(primary_text)
    c.drawString(48, PAGE_H - 55, "Name: _______________________")
    c.drawString(PAGE_W - 210, PAGE_H - 55, "Date: ____________")
    c.drawString(PAGE_W - 105, PAGE_H - 55, "Score: ___ / ___")

    # 2. ชื่อใบงาน (Title) & คำชี้แจง
    title_text = design_data.get("worksheet_header_title", "Worksheet")
    if is_answer_key:
        title_text += " [ANSWER KEY]"
    c.setFont(font_name + "-Bold" if font_name == "Helvetica" else font_name, 20)
    c.setFillColor(answer_color if is_answer_key else accent_text)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 92, title_text)

    c.setFont(font_name, 11)
    c.setFillColor(primary_text)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 115, design_data.get("student_instructions", ""))
    
    # เส้นคั่นหัวกระดาษ
    c.setStrokeColor(colors.grey if is_bw else colors.HexColor("#BDC3C7"))
    c.setLineWidth(1)
    c.line(48, PAGE_H - 128, PAGE_W - 48, PAGE_H - 128)

    # 3. วางโจทย์แบบ 2 คอลัมน์ (จัดตำแหน่งคงที่ เพื่อให้เฉลยทับหน้าเดิมเป๊ะ 100%)
    cols = 2
    col_width = (PAGE_W - 96) / cols
    start_y = PAGE_H - 165
    row_height = 85

    for idx, item in enumerate(questions):
        col = idx % cols
        row = idx // cols
        x = 55 + (col * col_width)
        y = start_y - (row * row_height)

        # กรอบย่อยแต่ละข้อ
        c.setStrokeColor(colors.lightgrey if not is_bw else colors.grey)
        c.setLineWidth(0.5)
        c.roundRect(x - 6, y - 48, col_width - 14, 68, 6)

        # เลขข้อและโจทย์
        c.setFont(font_name + "-Bold" if font_name == "Helvetica" else font_name, 12)
        c.setFillColor(primary_text)
        c.drawString(x, y, f"{idx + 1}. {item['q']}")

        # ถ้าเป็นหน้าเฉลย -> เขียนคำตอบทับลงไปในตำแหน่งตอบ
        if is_answer_key:
            c.setFont(font_name + "-Bold" if font_name == "Helvetica" else font_name, 13)
            c.setFillColor(answer_color)
            c.drawString(x + 15, y - 28, f"Ans: {item['a']}")

    # 4. ส่วนท้าย (Footer)
    c.setFont(font_name, 9)
    c.setFillColor(colors.grey)
    c.drawCentredString(PAGE_W / 2, 40, f"Page {page_num} | Size: 8.5 x 11 in (US Letter) | Generated for Classroom Use")

def build_pdf_bytes(design_data: dict, pages_data: list, font_name: str = "Helvetica", 
                    border_style: str = "Double Classic", is_bw: bool = False, include_keys: bool = True) -> bytes:
    """รวมทุกหน้า + เฉลย เป็นไฟล์ PDF ไฟล์เดียว"""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    
    # 1. วาดหน้าใบงานทั้งหมด
    for p in pages_data:
        draw_single_page(c, design_data, p["questions"], p["page_num"], font_name, border_style, is_bw, is_answer_key=False)
        c.showPage()
        
    # 2. วาดหน้าเฉลย (เขียนทับหน้าเดิมทุกหน้า)
    if include_keys:
        for p in pages_data:
            draw_single_page(c, design_data, p["questions"], p["page_num"], font_name, border_style, is_bw, is_answer_key=True)
            c.showPage()
            
    c.save()
    buffer.seek(0)
    return buffer.getvalue()

def pdf_page_to_image(pdf_bytes: bytes, page_index: int = 0, dpi: int = 180) -> Image.Image:
    """แปลง PDF เป็นภาพ PNG ความละเอียดสูงสำหรับพรีวิว"""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc.load_page(page_index)
    pix = page.get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    return img
