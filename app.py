import streamlit as st
from ai_engine import analyze_and_design_tpt, generate_bulk_pages, revise_design_tpt
from generator_engine import audit_duplicates, generate_pages_python
from pdf_engine import (
    AVAILABLE_BORDERS,
    AVAILABLE_FONTS,
    IMAGE_MODES,
    build_pdf_bytes,
    pdf_page_count,
    pdf_page_to_image,
)

st.set_page_config(page_title="AI TPT Worksheet Factory", page_icon="📄", layout="wide")
st.title("📄 AI Worksheet Factory (8.5x11\" US Letter)")

DEFAULT_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]

# --- Sidebar: ตั้งค่า ---
with st.sidebar:
    st.header("1. ตั้งค่า API & โมเดล")
    default_api_key = ""
    try:
        default_api_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        default_api_key = ""

    api_key = st.text_input("Gemini API Key", value=default_api_key, type="password").strip()
    model_choice = st.selectbox("โมเดล Gemini (Free Tier)", DEFAULT_MODELS, index=0)

    st.divider()
    st.subheader("2. ปรับแต่งหน้ากระดาษ (เปลี่ยนทันที)")
    font_choice = st.selectbox("ฟอนต์ (Font)", AVAILABLE_FONTS, index=0)
    border_choice = st.selectbox("กรอบ (Border)", AVAILABLE_BORDERS, index=0)
    bw_mode = st.toggle("โหมดขาว-ดำ (Ink Saver B&W)", value=False)
    include_keys = st.toggle("สร้างเฉลยแบบทับหน้าเดิม", value=True)

    st.divider()
    st.subheader("3. อัปโหลดภาพนำไปใช้จริง")
    uploaded_img = st.file_uploader("อัปโหลดภาพ (PNG/JPG)", type=["png", "jpg", "jpeg"])
    image_mode = st.selectbox("รูปแบบการนำภาพไปใช้", IMAGE_MODES, index=1)
    image_bytes = uploaded_img.getvalue() if uploaded_img is not None else None

# --- Main Area ---
tab1, tab2, tab3 = st.tabs([
    "🧠 1. ออกแบบด้วย Gemini & TPT SEO",
    "🖼️ 2. พรีวิวทุกหน้า (คมชัด)",
    "🚀 3. สร้าง 100 หน้า & Export PDF",
])

with tab1:
    col1, col2, col3 = st.columns(3)
    topic = col1.text_input("เรื่องที่จะออกข้อสอบ", "Subtraction within 20")
    grade = col2.selectbox(
        "ระดับชั้น",
        ["Kindergarten (อนุบาล)", "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5"],
        index=0,
    )
    difficulty = col3.selectbox("ความยาก", ["Easy / Beginner", "Medium / Standard", "Challenging"])
    st.session_state["selected_grade"] = grade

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
                    st.session_state.pop("all_pages", None)
                    st.success("ออกแบบเสร็จสมบูรณ์!")
            except Exception as e:
                st.error(f"เกิดข้อผิดพลาดจาก Gemini API: {e}")

    if "design" in st.session_state:
        d = st.session_state["design"]
        st.subheader("📌 ข้อมูลสำหรับลงขายบน Teachers Pay Teachers (TPT)")
        st.text_input("TPT Title (ชื่อเรื่อง)", d.get("tpt_title", ""))
        st.text_input("Subtitle (คำโปรยรอง)", d.get("tpt_subtitle", ""))
        st.text_area("Product Description (คำอธิบายสินค้า)", d.get("tpt_description", ""), height=180)
        st.info(f"🎨 **คำแนะนำสไตล์ใบงานจาก AI:** {d.get('recommended_style', '')}")

        st.divider()
        st.subheader("✏️ โหมดแก้ไขด้วย Gemini")
        edit_note = st.text_input(
            "คำสั่งแก้ไข",
            placeholder="เช่น ปรับคำสั่งให้สั้นกระชับสำหรับอนุบาล และเปลี่ยนหัวข้อเป็น My Subtraction Practice",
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
        active_grade = st.session_state.get("selected_grade", "Kindergarten (อนุบาล)")

        # Build preview PDF: use full_pdf if generated, otherwise sample page + key
        if "all_pages" in st.session_state and st.session_state["all_pages"]:
            preview_pdf = build_pdf_bytes(
                d,
                st.session_state["all_pages"],
                font_name=font_choice,
                border_style=border_choice,
                is_bw=bw_mode,
                include_keys=include_keys,
                grade=active_grade,
                image_bytes=image_bytes,
                image_mode=image_mode,
            )
            st.session_state["full_pdf"] = preview_pdf
            source_label = "ชุดเต็มที่สร้างไว้"
        else:
            sample_page = [{"page_num": 1, "questions": d.get("sample_questions", [])}]
            preview_pdf = build_pdf_bytes(
                d,
                sample_page,
                font_name=font_choice,
                border_style=border_choice,
                is_bw=bw_mode,
                include_keys=True,
                grade=active_grade,
                image_bytes=image_bytes,
                image_mode=image_mode,
            )
            source_label = "หน้าตัวอย่าง + เฉลย"

        total_imgs = pdf_page_count(preview_pdf)
        st.caption(f"พรีวิวทั้งหมด {total_imgs} หน้า ({source_label}) | ฟอนต์: {font_choice} | กรอบ: {border_choice}")

        cols_per_row = st.select_slider("จำนวนคอลัมน์พรีวิวต่อแถว", options=[1, 2, 3, 4], value=2)
        dpi_choice = st.select_slider("ความคมชัดพรีวิว (DPI)", options=[110, 150, 200], value=150)

        # Render all pages in clean grid
        for start_idx in range(0, total_imgs, cols_per_row):
            row_cols = st.columns(cols_per_row)
            for offset in range(cols_per_row):
                page_idx = start_idx + offset
                if page_idx >= total_imgs:
                    break
                with row_cols[offset]:
                    st.caption(f"หน้า {page_idx + 1}")
                    st.image(pdf_page_to_image(preview_pdf, page_index=page_idx, dpi=dpi_choice), use_container_width=True)

with tab3:
    if "design" not in st.session_state:
        st.warning("กรุณากดออกแบบในแท็บที่ 1 ก่อนครับ")
    else:
        active_grade = st.session_state.get("selected_grade", "Kindergarten (อนุบาล)")
        c1, c2 = st.columns(2)
        gen_mode = c1.radio(
            "เลือกวิธีสร้างโจทย์",
            [
                "⚡ Python สร้างเร็ว (แนะนำ 1-100 หน้า ไม่ใช้ API)",
                "🤖 Gemini สร้าง (เหมาะกับโจทย์ภาษา/บรรยาย ช้ากว่า)",
            ],
            index=0,
        )
        variety_mode = c2.selectbox(
            "ความหลากหลายของโจทย์ (โหมด Python)",
            ["Balanced Variety", "High Variety", "Classic Only"],
            index=0,
        )

        target_pages = st.slider("จำนวนหน้าที่ต้องการสร้างเพิ่ม (ไม่รวมหน้าเฉลย)", min_value=1, max_value=100, value=10)
        seed_val = st.number_input("Seed สุ่มโจทย์ (0 = สุ่มใหม่ทุกครั้ง)", min_value=0, max_value=999999, value=0)

        if st.button(f"🏭 สร้างใบงานชุดเต็ม {target_pages} หน้า + เฉลย", type="primary"):
            try:
                if gen_mode.startswith("⚡"):
                    with st.spinner(f"Python กำลังสร้างโจทย์ {target_pages} หน้า..."):
                        seed = None if seed_val == 0 else int(seed_val)
                        all_pages = generate_pages_python(
                            st.session_state["design"],
                            target_pages,
                            seed=seed,
                            grade=active_grade,
                            variety_mode=variety_mode,
                        )
                else:
                    if not api_key:
                        st.error("กรุณาใส่ Gemini API Key ในแถบด้านซ้ายก่อนครับ")
                        st.stop()
                    status_box = st.empty()
                    with st.spinner(f"กำลังให้ Gemini สร้างโจทย์ {target_pages} หน้า..."):
                        all_pages = generate_bulk_pages(
                            api_key,
                            st.session_state["design"],
                            target_pages,
                            model=model_choice,
                            status_callback=lambda msg: status_box.caption(msg),
                        )
                    status_box.empty()

                audit = audit_duplicates(all_pages)
                st.session_state["all_pages"] = all_pages
                st.session_state["audit"] = audit

                full_pdf = build_pdf_bytes(
                    st.session_state["design"],
                    all_pages,
                    font_name=font_choice,
                    border_style=border_choice,
                    is_bw=bw_mode,
                    include_keys=include_keys,
                    grade=active_grade,
                    image_bytes=image_bytes,
                    image_mode=image_mode,
                )
                st.session_state["full_pdf"] = full_pdf
                total_pdf_pages = len(all_pages) * (2 if include_keys else 1)
                st.success(f"สร้างไฟล์ PDF ขนาด 8.5x11\" จำนวน {total_pdf_pages} หน้า สำเร็จ!")

                if audit["same_page_count"] == 0:
                    st.info(f"✅ ตรวจซ้ำในหน้าเดียวกัน: 0 ข้อซ้ำ (ผ่าน!) | ซ้ำข้ามหน้า: {audit['cross_page_count']} ข้อ")
                else:
                    st.error(f"⚠️ พบข้อซ้ำในหน้าเดียวกัน: {audit['same_page_count']} ข้อ")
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
e(it["download_url"], caption=it["name"], use_container_width=True)
                if st.button("ลบภาพนี้", key=f"del_{it['sha']}"):
                    delete_single_image(gh_repo, gh_token, it["path"], it["sha"], branch=gh_branch)
                    st.rerun()
