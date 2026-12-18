import streamlit as st
from ai_engine import analyze_and_design_tpt, generate_bulk_pages
from pdf_engine import build_pdf_bytes, pdf_page_to_image

st.set_page_config(page_title="AI TPT Worksheet Factory", page_icon="📄", layout="wide")
st.title("📄 AI Worksheet Factory (8.5x11\" US Letter)")

# --- Sidebar: ตั้งค่า ---
with st.sidebar:
    st.header("1. ตั้งค่า API & การออกแบบ")
    api_key = st.text_input("Gemini API Key", type="password")
    
    st.divider()
    st.subheader("รูปแบบกระดาษ (ปรับได้ทันที)")
    font_choice = st.selectbox("เลือกฟอนต์ (Font)", ["Helvetica", "Times-Roman", "Courier"])
    border_choice = st.selectbox("เลือกกรอบ (Border)", ["Double Classic", "Dashed Doodle", "Corner Dots", "Minimal None"])
    bw_mode = st.toggle("โหมดขาว-ดำ (Ink Saver B&W)", value=False)
    include_keys = st.toggle("สร้างเฉลยแบบทับหน้าเดิม", value=True)

# --- Main Area: แบ่ง 3 แท็บครบจบ ---
tab1, tab2, tab3 = st.tabs(["🧠 1. ออกแบบด้วย Gemini & TPT SEO", "🖼️ 2. พรีวิวคมชัด (Sample)", "🚀 3. สร้าง 100 หน้า & Export PDF"])

with tab1:
    col1, col2, col3 = st.columns(3)
    topic = col1.text_input("เรื่องที่จะออกข้อสอบ", "2-Digit Addition without Regrouping")
    grade = col2.selectbox("ระดับชั้น", ["Kindergarten", "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5"])
    difficulty = col3.selectbox("ความยาก", ["Easy / Beginner", "Medium / Standard", "Challenging"])

    if st.button("✨ ให้ Gemini ออกแบบโจทย์ตัวอย่าง + วิเคราะห์ TPT", type="primary"):
        if not api_key:
            st.error("กรุณาใส่ Gemini API Key ในแถบด้านซ้ายก่อนครับ")
        else:
            with st.spinner("Gemini กำลังวิเคราะห์โจทย์และเขียน TPT SEO..."):
                design = analyze_and_design_tpt(api_key, topic, grade, difficulty)
                st.session_state["design"] = design
                st.success("ออกแบบเสร็จสมบูรณ์!")

    if "design" in st.session_state:
        d = st.session_state["design"]
        st.subheader("📌 ข้อมูลสำหรับลงขายบน Teachers Pay Teachers (TPT)")
        st.text_input("TPT Title (ชื่อเรื่อง)", d["tpt_title"])
        st.text_input("Subtitle (คำโปรยรอง)", d["tpt_subtitle"])
        st.text_area("Product Description (คำอธิบายสินค้า)", d["tpt_description"], height=200)
        st.info(f"🎨 **คำแนะนำสไตล์ใบงานจาก AI:** {d['recommended_style']}")

with tab2:
    if "design" not in st.session_state:
        st.warning("กรุณากดออกแบบในแท็บที่ 1 ก่อนครับ")
    else:
        d = st.session_state["design"]
        sample_page = [{"page_num": 1, "questions": d["sample_questions"]}]
        
        sample_pdf = build_pdf_bytes(d, sample_page, font_choice, border_choice, bw_mode, include_keys=True)
        
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            st.caption("📄 ตัวอย่างใบงาน (หน้าโจทย์)")
            st.image(pdf_page_to_image(sample_pdf, page_index=0), use_container_width=True)
        with col_p2:
            st.caption("🔑 ตัวอย่างเฉลย (เขียนทับหน้าเดิม)")
            st.image(pdf_page_to_image(sample_pdf, page_index=1), use_container_width=True)

with tab3:
    if "design" not in st.session_state:
        st.warning("กรุณากดออกแบบในแท็บที่ 1 ก่อนครับ")
    else:
        target_pages = st.slider("จำนวนหน้าที่ต้องการสร้างเพิ่ม (ไม่รวมหน้าเฉลย)", min_value=1, max_value=100, value=10)
        
        if st.button(f"🏭 สร้างใบงานชุดเต็ม {target_pages} หน้า + เฉลย"):
            with st.spinner(f"กำลังให้ Gemini สร้างโจทย์ {target_pages} หน้า (ไม่ซ้ำกัน)..."):
                all_pages = generate_bulk_pages(api_key, st.session_state["design"], target_pages)
                full_pdf = build_pdf_bytes(
                    st.session_state["design"], all_pages,
                    font_choice, border_choice, bw_mode, include_keys
                )
                st.session_state["full_pdf"] = full_pdf
                st.success(f"สร้างไฟล์ PDF ขนาด 8.5x11\" จำนวน {target_pages * (2 if include_keys else 1)} หน้า สำเร็จ!")

        if "full_pdf" in st.session_state:
            st.download_button(
                label="⬇️ ดาวน์โหลดไฟล์ PDF พร้อมใช้งาน / ลงขาย TPT",
                data=st.session_state["full_pdf"],
                file_name="TPT_Worksheet_Pack_8.5x11.pdf",
                mime="application/pdf",
                type="primary"
            )
