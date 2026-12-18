import streamlit as st
from ai_engine import analyze_and_design_tpt, generate_bulk_pages, revise_design_tpt
from generator_engine import VISUAL_MODES, audit_duplicates, generate_pages_python
from github_assets import (
    delete_category_folder,
    delete_single_image,
    fetch_image_bytes,
    list_categories,
    list_images_in_category,
    upload_images_bulk,
)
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

DEFAULT_MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen"]
st.session_state.setdefault("global_seen_questions", set())

# --- Sidebar ---
with st.sidebar:
    st.header("1. ตั้งค่า API & GitHub Asset Bank")
    default_api_key = ""
    default_gh_repo = "topperapidet1994/tpt-ai-worksheet-factory"
    default_gh_token = ""
    try:
        default_api_key = st.secrets.get("GEMINI_API_KEY", "")
        default_gh_repo = st.secrets.get("GITHUB_REPO", default_gh_repo)
        default_gh_token = st.secrets.get("GITHUB_TOKEN", "")
    except Exception:
        pass

    api_key = st.text_input("Gemini API Key", value=default_api_key, type="password").strip()
    model_choice = st.selectbox("โมเดล Gemini", DEFAULT_MODELS, index=0)

    with st.expander("📦 ตั้งค่าเก็บภาพถาวรบน GitHub", expanded=False):
        gh_repo = st.text_input("GitHub Repo (owner/repo)", value=default_gh_repo).strip()
        gh_token = st.text_input("GitHub Fine-grained Token", value=default_gh_token, type="password").strip()
        gh_branch = st.text_input("Branch", value="main").strip() or "main"

    st.divider()
    st.subheader("2. ปรับแต่งหน้ากระดาษ (เปลี่ยนทันที)")
    font_choice = st.selectbox("ฟอนต์ (Font)", AVAILABLE_FONTS, index=0)
    border_choice = st.selectbox("กรอบ (Border)", AVAILABLE_BORDERS, index=0)
    bw_mode = st.toggle("โหมดขาว-ดำ (Ink Saver B&W)", value=False)
    include_keys = st.toggle("สร้างเฉลยแบบทับหน้าเดิม", value=True)

    st.divider()
    st.subheader("3. ภาพประกอบเสริม")
    uploaded_img = st.file_uploader("อัปโหลดภาพด่วน (PNG/JPG/WEBP)", type=["png", "jpg", "jpeg", "webp"])
    image_mode = st.selectbox("รูปแบบการนำภาพไปใช้", IMAGE_MODES, index=1)
    image_bytes = uploaded_img.getvalue() if uploaded_img is not None else None

# --- Shared Asset State ---
bank_bytes = st.session_state.get("bank_bytes", [])
bank_names = st.session_state.get("bank_names", [])
selected_cat = st.session_state.get("selected_bank_category", "general")


def _load_github_category_assets(repo, token, cat_name, branch="main"):
    imgs = list_images_in_category(repo, token, cat_name, branch=branch)
    loaded_bytes, loaded_names = [], []
    for it in imgs:
        raw = fetch_image_bytes(it["download_url"], repo, token, it["path"], branch=branch)
        if raw:
            loaded_bytes.append(raw)
            loaded_names.append(it["name"])
    st.session_state["bank_bytes"] = loaded_bytes
    st.session_state["bank_names"] = loaded_names
    st.session_state["selected_bank_category"] = cat_name
    st.session_state.pop("preview_sig", None)
    st.session_state.pop("preview_pdf", None)
    return loaded_bytes, loaded_names


def _ensure_assets_for_analysis(repo, token, cat_name, auto_fetch=True):
    cur_bytes = st.session_state.get("bank_bytes", [])
    cur_names = st.session_state.get("bank_names", [])
    if cur_bytes and st.session_state.get("selected_bank_category") == cat_name:
        return cur_bytes, cur_names
    if auto_fetch and repo and token and cat_name and cat_name != "(ใช้รูปที่โหลดอยู่/อัปโหลด)":
        try:
            return _load_github_category_assets(repo, token, cat_name, branch=gh_branch)
        except Exception:
            pass
    return cur_bytes, cur_names


def _visual_mode_options():
    opts = list(VISUAL_MODES)
    if "topic_driven" not in opts:
        opts.insert(0, "topic_driven")
    return opts


# --- Tabs ---
tab1, tab2, tab3, tab4 = st.tabs([
    "🧠 1. ออกแบบ & TPT SEO",
    "🖼️ 2. พรีวิวทุกหน้า",
    "🚀 3. สร้าง 100 หน้า & PDF",
    "🗂️ 4. คลังรูปถาวร (GitHub)",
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
    st.session_state["selected_topic"] = topic

    # เลือกหมวดหมู่ภาพก่อนวิเคราะห์
    cat_choices = ["(ใช้รูปที่โหลดอยู่/อัปโหลด)"]
    if gh_repo and gh_token:
        try:
            gh_cats = list_categories(gh_repo, gh_token, branch=gh_branch)
            cat_choices.extend(gh_cats)
        except Exception:
            pass
    default_cat_idx = cat_choices.index(selected_cat) if selected_cat in cat_choices else 0

    c_img1, c_img2, c_img3 = st.columns([2, 1, 1])
    chosen_cat_before = c_img1.selectbox("เลือกหมวดหมู่ภาพก่อนวิเคราะห์", cat_choices, index=default_cat_idx)
    auto_attach_assets = c_img2.checkbox("ดึงภาพเข้าโจทย์อัตโนมัติ", value=True)
    if c_img3.button("📥 โหลดหมวดนี้ทันที"):
        if chosen_cat_before != "(ใช้รูปที่โหลดอยู่/อัปโหลด)" and gh_repo and gh_token:
            try:
                lb, ln = _load_github_category_assets(gh_repo, gh_token, chosen_cat_before, branch=gh_branch)
                bank_bytes, bank_names, selected_cat = lb, ln, chosen_cat_before
                st.success(f"โหลด {len(lb)} รูปจาก {chosen_cat_before}")
            except Exception as e:
                st.error(f"โหลดรูปไม่สำเร็จ: {e}")

    if st.button("✨ ให้ Gemini ออกแบบโจทย์ตัวอย่าง + วิเคราะห์ TPT", type="primary"):
        if not api_key:
            st.error("กรุณาใส่ Gemini API Key ในแถบด้านซ้ายก่อนครับ")
        else:
            try:
                if auto_attach_assets:
                    bank_bytes, bank_names = _ensure_assets_for_analysis(
                        gh_repo, gh_token, chosen_cat_before, auto_fetch=True
                    )
                    if chosen_cat_before != "(ใช้รูปที่โหลดอยู่/อัปโหลด)":
                        selected_cat = chosen_cat_before

                status_box = st.empty()
                with st.spinner("Gemini กำลังวิเคราะห์โจทย์..."):
                    design = analyze_and_design_tpt(
                        api_key,
                        topic,
                        grade,
                        difficulty,
                        model=model_choice,
                        status_callback=lambda m: status_box.caption(m),
                        asset_names=bank_names,
                        category_label=selected_cat,
                    )
                    status_box.empty()
                    if isinstance(design, dict):
                        design["topic"] = topic
                        design["grade"] = grade
                        design["difficulty"] = difficulty
                    st.session_state["design"] = design
                    st.session_state["visual_mode"] = "topic_driven"
                    st.session_state.pop("full_pdf", None)
                    st.session_state.pop("all_pages", None)
                    st.session_state.pop("preview_sig", None)
                    st.session_state.pop("preview_pdf", None)
                    st.success("ออกแบบเสร็จสมบูรณ์!")
            except Exception as e:
                st.error(f"เกิดข้อผิดพลาด: {e}")

    if "design" in st.session_state:
        d = st.session_state["design"]
        if isinstance(d, dict):
            d.setdefault("topic", st.session_state.get("selected_topic", topic))
        active_vis = st.session_state.get("visual_mode") or "topic_driven"
        with st.container(border=True):
            st.markdown("### ✨ Blueprint & TPT Showcase")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("ระดับชั้น", grade)
            m2.metric("ความยาก", difficulty)
            m3.metric("โหมดภาพ", str(active_vis))
            m4.metric("จำนวนรูปในคลัง", len(bank_names))
            if d.get("theme_hook"):
                st.caption(f"ธีมหลัก (theme_hook): **{d.get('theme_hook')}**")
            if d.get("worksheet_header_title"):
                st.caption(
                    f"หัวกระดาษ: **{d.get('worksheet_header_title')}** | คำสั่ง: *{d.get('student_instructions', '')}*"
                )
            if d.get("mechanics"):
                st.caption("กลไกตามหัวข้อ (mechanics): " + ", ".join(str(x) for x in d["mechanics"]))

        st.text_input("TPT Title", d.get("tpt_title", ""))
        st.text_input("Subtitle", d.get("tpt_subtitle", ""))
        st.text_area("Product Description", d.get("tpt_description", ""), height=140)
        if d.get("page_plan"):
            st.caption("แผนรายหน้า (page_plan): " + " → ".join(str(x) for x in d["page_plan"]))

        # พรีวิวตัวอย่างทันทีหลังวิเคราะห์
        bp_list = d.get("page_blueprints") if isinstance(d.get("page_blueprints"), list) else []
        bp0 = bp_list[0] if bp_list and isinstance(bp_list[0], dict) else {}
        sample_layout = str(bp0.get("layout") or "grid_2x6")

        sample_qs = d.get("sample_questions") or generate_pages_python(
            d,
            1,
            grade=grade,
            variety_mode="High Variety",
            visual_mode=active_vis,
            asset_names=bank_names,
            category_label=selected_cat,
        )[0]["questions"]
        sample_pages = [{"page_num": 1, "questions": sample_qs, "layout": sample_layout}]
        sample_pdf = build_pdf_bytes(
            d,
            sample_pages,
            font_name=font_choice,
            border_style=border_choice,
            is_bw=bw_mode,
            include_keys=False,
            grade=grade,
            image_bytes=image_bytes or (bank_bytes[0] if bank_bytes else None),
            image_mode=image_mode,
            asset_bank=bank_bytes,
            asset_names=bank_names,
            visual_mode=active_vis,
        )
        with st.expander("👀 พรีวิวหน้าตัวอย่างทันที (ตรวจภาพ/ตัวเลขก่อนสร้างจริง)", expanded=True):
            st.image(pdf_page_to_image(sample_pdf, page_index=0, dpi=150), use_container_width=True)

        edit_note = st.text_input(
            "คำสั่งแก้ไขแบบร่าง",
            placeholder="เช่น ใช้หัวข้อเดิมแต่ห้ามซ้ำแพทเทิร์นเดิม สลับชนิดโจทย์ย่อยทุกหน้า คำสั่งสั้นๆ อ่านง่ายสำหรับเด็ก",
        )
        if st.button("🔄 แก้ไขด้วย Gemini"):
            try:
                revised = revise_design_tpt(api_key, d, edit_note.strip(), model=model_choice)
                if isinstance(revised, dict):
                    revised["topic"] = d.get("topic", topic)
                    revised["grade"] = grade
                    revised["difficulty"] = difficulty
                st.session_state["design"] = revised
                st.session_state["visual_mode"] = "topic_driven"
                st.session_state.pop("full_pdf", None)
                st.session_state.pop("all_pages", None)
                st.session_state.pop("preview_sig", None)
                st.session_state.pop("preview_pdf", None)
                st.rerun()
            except Exception as e:
                st.error(f"แก้ไขไม่สำเร็จ: {e}")

with tab2:
    if "design" not in st.session_state:
        st.warning("กรุณากดออกแบบในแท็บที่ 1 ก่อนครับ")
    else:
        d = st.session_state["design"]
        active_grade = st.session_state.get("selected_grade", "Kindergarten (อนุบาล)")
        vis_mode = st.session_state.get("visual_mode") or "topic_driven"
        pages_src = st.session_state.get("all_pages") or [{"page_num": 1, "questions": d.get("sample_questions", [])}]

        page_styles_sig = tuple(
            (p.get("border"), p.get("layout"), p.get("subtype"), p.get("answer_style"))
            for p in pages_src
            if isinstance(p, dict)
        )

        preview_sig = (
            d.get("worksheet_header_title", ""),
            d.get("student_instructions", ""),
            d.get("theme_hook", ""),
            tuple(d.get("page_plan") or []),
            active_grade,
            font_choice,
            border_choice,
            bw_mode,
            include_keys if "all_pages" in st.session_state else True,
            vis_mode,
            image_mode,
            len(pages_src),
            page_styles_sig,
            tuple(bank_names),
            str(pages_src[0].get("questions", [])[:2]) if pages_src else "",
        )

        if st.session_state.get("preview_sig") != preview_sig or "preview_pdf" not in st.session_state:
            preview_pdf = build_pdf_bytes(
                d,
                pages_src,
                font_name=font_choice,
                border_style=border_choice,
                is_bw=bw_mode,
                include_keys=include_keys if "all_pages" in st.session_state else True,
                grade=active_grade,
                image_bytes=image_bytes or (bank_bytes[0] if bank_bytes else None),
                image_mode=image_mode,
                asset_bank=bank_bytes,
                asset_names=bank_names,
                visual_mode=vis_mode,
            )
            st.session_state["preview_pdf"] = preview_pdf
            st.session_state["preview_sig"] = preview_sig
        else:
            preview_pdf = st.session_state["preview_pdf"]

        total_imgs = pdf_page_count(preview_pdf)
        cols_per_row = st.select_slider("คอลัมน์พรีวิวต่อแถว", options=[1, 2, 3, 4], value=2)
        dpi_choice = st.select_slider("DPI พรีวิว", options=[110, 150, 200], value=150)

        st.caption(
            f"พรีวิวอัปเดตล่าสุด {total_imgs} หน้า | กรอบ: {border_choice} | โหมดภาพ: {vis_mode} | รูปที่โหลด: {len(bank_names)} รูป"
        )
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
        d = st.session_state["design"]
        active_grade = st.session_state.get("selected_grade", "Kindergarten (อนุบาล)")
        vis_opts = _visual_mode_options()
        current_vis = st.session_state.get("visual_mode") or "topic_driven"
        default_vis_idx = vis_opts.index(current_vis) if current_vis in vis_opts else 0

        c1, c2, c3 = st.columns(3)
        gen_mode = c1.radio("วิธีสร้างโจทย์", ["⚡ Python สร้างเร็ว (ไม่ใช้ API)", "🤖 Gemini สร้าง"], index=0)
        variety_mode = c2.selectbox("ความหลากหลาย", ["High Variety", "Balanced Variety", "Classic Only"], index=0)
        visual_mode = c3.selectbox("รูปแบบโจทย์จากภาพ", vis_opts, index=default_vis_idx)
        st.session_state["visual_mode"] = visual_mode

        target_pages = st.slider("จำนวนหน้า (ไม่รวมเฉลย)", min_value=1, max_value=100, value=10)
        seed_val = st.number_input("Seed สุ่มโจทย์ (0 = สุ่มใหม่)", min_value=0, max_value=999999, value=0)

        seen_count = len(st.session_state["global_seen_questions"])
        col_btn, col_rst = st.columns([3, 1])
        if col_rst.button(f"ล้างประวัติกันซ้ำ ({seen_count})"):
            st.session_state["global_seen_questions"] = set()
            st.rerun()

        if col_btn.button(f"🏭 สร้างใบงาน {target_pages} หน้า + เฉลย", type="primary"):
            try:
                design_for_gen = dict(d)
                design_for_gen["visual_mode"] = visual_mode
                design_for_gen.setdefault("topic", st.session_state.get("selected_topic", ""))
                design_for_gen.setdefault("grade", active_grade)

                if gen_mode.startswith("⚡"):
                    all_pages = generate_pages_python(
                        design_for_gen,
                        target_pages,
                        seed=None if seed_val == 0 else int(seed_val),
                        grade=active_grade,
                        variety_mode=variety_mode,
                        visual_mode=visual_mode,
                        asset_names=bank_names,
                        category_label=selected_cat,
                        exclude_questions=st.session_state["global_seen_questions"],
                    )
                else:
                    if not api_key:
                        st.error("กรุณาใส่ Gemini API Key ก่อนครับ")
                        st.stop()
                    all_pages = generate_bulk_pages(
                        api_key,
                        design_for_gen,
                        target_pages,
                        model=model_choice,
                        variety_mode=variety_mode,
                        visual_mode=visual_mode,
                        asset_names=bank_names,
                        category_label=selected_cat,
                        exclude_questions=st.session_state["global_seen_questions"],
                        seed=None if seed_val == 0 else int(seed_val),
                    )

                for p in all_pages:
                    for item in p.get("questions", []):
                        if isinstance(item, dict):
                            st.session_state["global_seen_questions"].add((item.get("q"), item.get("a")))

                audit = audit_duplicates(all_pages)
                st.session_state["all_pages"] = all_pages
                full_pdf = build_pdf_bytes(
                    design_for_gen,
                    all_pages,
                    font_name=font_choice,
                    border_style=border_choice,
                    is_bw=bw_mode,
                    include_keys=include_keys,
                    grade=active_grade,
                    image_bytes=image_bytes or (bank_bytes[0] if bank_bytes else None),
                    image_mode=image_mode,
                    asset_bank=bank_bytes,
                    asset_names=bank_names,
                    visual_mode=visual_mode,
                )
                st.session_state["full_pdf"] = full_pdf
                st.session_state.pop("preview_sig", None)
                st.session_state.pop("preview_pdf", None)
                st.success(
                    f"สร้างสำเร็จ! ซ้ำในหน้าเดียวกัน: {audit['same_page_count']} | ซ้ำข้ามหน้า: {audit['cross_page_count']}"
                )
            except Exception as e:
                st.error(f"สร้างไม่สำเร็จ: {e}")

        if "full_pdf" in st.session_state:
            st.download_button(
                "⬇️ ดาวน์โหลด PDF",
                data=st.session_state["full_pdf"],
                file_name="TPT_Worksheet_Pack_8.5x11.pdf",
                mime="application/pdf",
                type="primary",
            )

            st.divider()
            st.subheader("👀 พรีวิว PDF ที่สร้างเสร็จ (ในหน้า 3)")
            pdf_bytes_now = st.session_state["full_pdf"]
            total_p = pdf_page_count(pdf_bytes_now)
            pc1, pc2, pc3, pc4 = st.columns(4)
            start_p = pc1.number_input("เริ่มหน้า", min_value=1, max_value=max(1, total_p), value=1)
            show_n = pc2.slider("จำนวนหน้าที่แสดง", min_value=1, max_value=min(12, max(1, total_p)), value=min(4, total_p))
            p_cols = pc3.select_slider("คอลัมน์", options=[1, 2, 3, 4], value=2, key="tab3_cols")
            p_dpi = pc4.select_slider("DPI", options=[100, 140, 180], value=140, key="tab3_dpi")

            end_p = min(total_p, int(start_p) + int(show_n) - 1)
            indices = list(range(int(start_p) - 1, end_p))
            for r_start in range(0, len(indices), p_cols):
                row = st.columns(p_cols)
                for off in range(p_cols):
                    if r_start + off >= len(indices):
                        break
                    p_i = indices[r_start + off]
                    with row[off]:
                        st.caption(f"หน้า {p_i + 1} / {total_p}")
                        st.image(pdf_page_to_image(pdf_bytes_now, page_index=p_i, dpi=p_dpi), use_container_width=True)

with tab4:
    st.subheader("🗂️ คลังรูปภาพถาวรบน GitHub (แยกหมวดหมู่ / ลบรายภาพ / ลบทั้งโฟลเดอร์)")
    if not gh_repo or not gh_token:
        st.warning("กรอก GitHub Repo และ Fine-grained Token (Contents: Read & Write) ใน Sidebar -> ตั้งค่าเก็บภาพถาวรบน GitHub ก่อนครับ")
    else:
        try:
            cats = list_categories(gh_repo, gh_token, branch=gh_branch)
        except Exception as e:
            cats = []
            st.error(f"ดึงรายการหมวดหมู่ไม่สำเร็จ: {e}")

        default_cat = cats[0] if cats else "animals"

        with st.form("gh_upload_form", clear_on_submit=False):
            cat_input = st.text_input("ชื่อหมวดหมู่ / โฟลเดอร์ (เช่น animals, fruits, stars)", value=default_cat)
            bulk_files = st.file_uploader(
                "อัปโหลดภาพทีละหลายไฟล์ (PNG/JPG/JPEG/WEBP)",
                type=["png", "jpg", "jpeg", "webp"],
                accept_multiple_files=True,
                key="gh_bulk_uploader",
            )
            submitted = st.form_submit_button("⬆️ อัปโหลดเข้าโฟลเดอร์บน GitHub ถาวร", type="primary")

        if submitted:
            if not bulk_files:
                st.error("ยังไม่ได้เลือกไฟล์ภาพครับ กรุณาเลือกไฟล์ก่อนกดอัปโหลด")
            else:
                try:
                    payload = [(f.name, f.getvalue()) for f in bulk_files]
                    ok, errs = upload_images_bulk(gh_repo, gh_token, cat_input, payload, branch=gh_branch)
                    if ok:
                        st.success(f"อัปโหลดสำเร็จ {ok} ไฟล์ไปยัง assets/{cat_input}/")
                    if errs:
                        st.error("\n".join(errs))
                except Exception as e:
                    st.error(f"อัปโหลดไม่สำเร็จ: {e}")

        st.divider()
        cat_options = sorted(set(cats + [default_cat]))
        active_cat = st.selectbox("เลือกหมวดหมู่ที่จะใช้งาน/จัดการ", options=cat_options, index=0)
        st.session_state["selected_bank_category"] = active_cat

        col_a, col_b, col_c = st.columns([2, 1, 1])
        if col_a.button("📥 โหลดภาพหมวดหมู่นี้มาใช้สร้างโจทย์"):
            try:
                lb, ln = _load_github_category_assets(gh_repo, gh_token, active_cat, branch=gh_branch)
                st.success(f"โหลดภาพมาใช้งาน {len(lb)} รูปแล้ว!")
            except Exception as e:
                st.error(f"โหลดรูปไม่สำเร็จ: {e}")

        if col_b.button("🔄 รีเฟรชรายการ"):
            st.rerun()

        if col_c.button("🗑️ ลบทั้งโฟลเดอร์"):
            try:
                deleted, errs = delete_category_folder(gh_repo, gh_token, active_cat, branch=gh_branch)
                st.warning(f"ลบไป {deleted} รูป")
                if errs:
                    st.error("\n".join(errs))
                st.rerun()
            except Exception as e:
                st.error(f"ลบโฟลเดอร์ไม่สำเร็จ: {e}")

        try:
            imgs = list_images_in_category(gh_repo, gh_token, active_cat, branch=gh_branch)
        except Exception as e:
            imgs = []
            st.error(f"ดึงรายการรูปไม่สำเร็จ: {e}")

        st.caption(f"พบ {len(imgs)} รูปใน assets/{active_cat}")
        grid_cols = st.columns(4)
        for i, it in enumerate(imgs):
            with grid_cols[i % 4]:
                if it.get("download_url"):
                    st.image(it["download_url"], caption=it["name"], use_container_width=True)
                if st.button("ลบภาพนี้", key=f"del_{it['sha']}"):
                    try:
                        delete_single_image(gh_repo, gh_token, it["path"], it["sha"], branch=gh_branch)
                        st.rerun()
                    except Exception as e:
                        st.error(f"ลบรูปไม่สำเร็จ: {e}")
