import streamlit as st
from ai_engine import analyze_and_design_tpt, generate_bulk_pages, revise_design_tpt
from generator_engine import generate_pages_python
from pdf_engine import build_pdf_bytes, pdf_page_to_image

st.set_page_config(page_title="AI TPT Worksheet Factory", page_icon="📄", layout="wide")
st.title("📄 AI Worksheet Factory (8.5x11\" US Letter)")

DEFAULT_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]

# --- Sidebar: ตั้งค่า ---
with st.sidebar:
    st.header("1. ตั้งค่า API & การออกแบบ")
    default_api_key = ""
    try:
        default_api_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        default_api_key = ""

    api_key = st.text_input("Gemini API Key", value=default_api_key, type="password").strip()
    model_choice = st.selectbox("โมเดล Gemini (Free Tier)", DEFAULT_MODELS, index=0)

    st.divider()
    st.subheader("รูปแบบกระดาษ (ปรับได้ทันที)")
    font_choice = st.selectbox("เลือกฟอนต์ (Font)", ["Helvetica", "Times-Roman", "Courier"])
    border_choice = st.selectbox("เลือกกรอบ (Border)", ["Double Classic", "Dashed Doodle", "Corner Dots", "Minimal None"])
    bw_mode = st.toggle("โหมดขาว-ดำ (Ink Saver B&W)", value=False)
    include_keys = st.toggle("สร้างเฉลยแบบทับหน้าเดิม", value=True)

# --- Main Area: แบ่ง 3 แท็บครบจบ ---
tab1, tab2, tab3 = st.tabs([
    "🧠 1. ออกแบบด้วย Gemini & TPT SEO",
    "🖼️ 2. พรีวิวคมชัด (Sample)",
    "🚀 3. สร้าง 100 หน้า & Export PDF",
])

with tab1:
    col1, col2, col3 = st.columns(3)
    topic = col1.text_input("เรื่องที่จะออกข้อสอบ", "2-Digit Addition without Regrouping")
    grade = col2.selectbox("ระดับชั้น", ["Kindergarten", "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5"])
    difficulty = col3.selectbox("ความยาก", ["Easy / Beginner", "Medium / Standard", "Challenging"])

    if st.button("✨ ให้ Gemini ออกแบบโจทย์ตัวอย่าง + วิเคราะห์ TPT", type="primary"):
        if not api_key:
            st.error("กรุณาใส่ Gemini API Key ในแถบด้านซ้ายก่อนครับ")
        else:
            try:
                status_box = st.empty()
                with st.spinner("Gemini กำลังวิเคราะห์โจทย์และเขียน TPT SEO..."):
                    design = analyze_and_design_tpt(
                        api_key,
                        topic,
                        grade,
                        difficulty,
                        model=model_choice,
                        status_callback=lambda msg: status_box.caption(msg),
                    )
                    status_box.empty()
                    st.session_state["design"] = design
                    st.session_state.pop("full_pdf", None)
                    st.success("ออกแบบเสร็จสมบูรณ์!")
            except Exception as e:
                st.error(f"เกิดข้อผิดพลาดจาก Gemini API: {e}")

    if "design" in st.session_state:
        d = st.session_state["design"]
        st.subheader("📌 ข้อมูลสำหรับลงขายบน Teachers Pay Teachers (TPT)")
        st.text_input("TPT Title (ชื่อเรื่อง)", d.get("tpt_title", ""))
        st.text_input("Subtitle (คำโปรยรอง)", d.get("tpt_subtitle", ""))
        st.text_area("Product Description (คำอธิบายสินค้า)", d.get("tpt_description", ""), height=200)
        st.info(f"🎨 **คำแนะนำสไตล์ใบงานจาก AI:** {d.get('recommended_style', '')}")

        st.divider()
        st.subheader("✏️ โหมดแก้ไขด้วย Gemini")
        edit_note = st.text_input(
            "คำสั่งแก้ไข",
            placeholder="เช่น เปลี่ยนเป็นโจทย์แบบมีการทด และปรับชื่อ TPT ให้เน้น Grade 2",
        )
        if st.button("🔄 แก้ไขแบบร่างด้วย Gemini"):
            if not api_key:
                st.error("กรุณาใส่ Gemini API Key ในแถบด้านซ้ายก่อนครับ")
            elif not edit_note.strip():
                st.warning("กรุณาพิมพ์คำสั่งแก้ไขก่อนครับ")
            else:
                try:
                    status_box = st.empty()
                    with st.spinner("Gemini กำลังแก้ไขแบบร่าง..."):
                        revised = revise_design_tpt(
                            api_key,
                            d,
                            edit_note.strip(),
                            model=model_choice,
                            status_callback=lambda msg: status_box.caption(msg),
                        )
                        status_box.empty()
                        st.session_state["design"] = revised
                        st.session_state.pop("full_pdf", None)
                        st.success("แก้ไขแบบร่างเรียบร้อย!")
                        st.rerun()
                except Exception as e:
                    st.error(f"แก้ไขไม่สำเร็จ: {e}")

with tab2:
    if "design" not in st.session_state:
        st.warning("กรุณากดออกแบบในแท็บที่ 1 ก่อนครับ")
    else:
        d = st.session_state["design"]
        sample_page = [{"page_num": 1, "questions": d.get("sample_questions", [])}]

        try:
            sample_pdf = build_pdf_bytes(d, sample_page, font_choice, border_choice, bw_mode, include_keys=True)

            col_p1, col_p2 = st.columns(2)
            with col_p1:
                st.caption("📄 ตัวอย่างใบงาน (หน้าโจทย์)")
                st.image(pdf_page_to_image(sample_pdf, page_index=0), use_container_width=True)
            with col_p2:
                st.caption("🔑 ตัวอย่างเฉลย (เขียนทับหน้าเดิม)")
                st.image(pdf_page_to_image(sample_pdf, page_index=1), use_container_width=True)
        except Exception as e:
            st.error(f"ไม่สามารถสร้างภาพพรีวิวได้: {e}")

with tab3:
    if "design" not in st.session_state:
        st.warning("กรุณากดออกแบบในแท็บที่ 1 ก่อนครับ")
    else:
        gen_mode = st.radio(
            "เลือกวิธีสร้างโจทย์",
            [
                "⚡ Python สร้างเร็ว (แนะนำสำหรับคณิต 1-100 หน้า ไม่ใช้ API)",
                "🤖 Gemini สร้าง (เหมาะกับโจทย์ภาษา/บรรยาย ช้ากว่า)",
            ],
            index=0,
        )
        target_pages = st.slider("จำนวนหน้าที่ต้องการสร้างเพิ่ม (ไม่รวมหน้าเฉลย)", min_value=1, max_value=100, value=10)

        if st.button(f"🏭 สร้างใบงานชุดเต็ม {target_pages} หน้า + เฉลย"):
            try:
                if gen_mode.startswith("⚡"):
                    with st.spinner(f"Python กำลังสร้างโจทย์ {target_pages} หน้า..."):
                        all_pages = generate_pages_python(st.session_state["design"], target_pages)
                else:
                    if not api_key:
                        st.error("กรุณาใส่ Gemini API Key ในแถบด้านซ้ายก่อนครับ")
                        st.stop()
                    status_box = st.empty()
                    with st.spinner(f"กำลังให้ Gemini สร้างโจทย์ {target_pages} หน้า (ไม่ซ้ำกัน)..."):
                        all_pages = generate_bulk_pages(
                            api_key,
                            st.session_state["design"],
                            target_pages,
                            model=model_choice,
                            status_callback=lambda msg: status_box.caption(msg),
                        )
                    status_box.empty()

                full_pdf = build_pdf_bytes(
                    st.session_state["design"],
                    all_pages,
                    font_choice,
                    border_choice,
                    bw_mode,
                    include_keys,
                )
                st.session_state["full_pdf"] = full_pdf
                total_pdf_pages = len(all_pages) * (2 if include_keys else 1)
                st.success(f"สร้างไฟล์ PDF ขนาด 8.5x11\" จำนวน {total_pdf_pages} หน้า สำเร็จ!")
            except Exception as e:
                st.error(f"สร้างชุดใบงานไม่สำเร็จ: {e}")

        if "full_pdf" in st.session_state:
            st.download_button(
                label="⬇️ ดาวน์โหลดไฟล์ PDF พร้อมใช้งาน / ลงขาย TPT",
                data=st.session_state["full_pdf"],
                file_name="TPT_Worksheet_Pack_8.5x11.pdf",
                mime="application/pdf",
                type="primary",
            )
