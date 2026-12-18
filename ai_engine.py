import json
import time
from google import genai
from google.genai import errors, types

DEFAULT_MODELS = [
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]


def get_client(api_key: str) -> genai.Client:
    cleaned_key = (api_key or "").strip()
    if not cleaned_key:
        raise ValueError("ยังไม่ได้กรอก Gemini API Key")
    return genai.Client(api_key=cleaned_key)


def _generate_json(
    client: genai.Client,
    contents: str,
    system_instruction: str | None = None,
    temperature: float = 0.7,
    model: str | None = None,
    max_retries_per_model: int = 3,
):
    if model:
        models_to_try = [model] + [m for m in DEFAULT_MODELS if m != model]
    else:
        models_to_try = list(DEFAULT_MODELS)

    last_error = None
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        temperature=temperature,
    )

    for m in models_to_try:
        for attempt in range(max_retries_per_model):
            try:
                response = client.models.generate_content(
                    model=m,
                    contents=contents,
                    config=config,
                )
                return json.loads(response.text)
            except errors.APIError as e:
                last_error = e
                if e.code in (401, 403):
                    raise RuntimeError(f"Gemini API Error ({e.code}) on {m}: {e.message}") from e

                if e.code in (503, 429, 500) and attempt < max_retries_per_model - 1:
                    time.sleep(1.5 * (2 ** attempt))
                    continue
                break

    if last_error is not None:
        raise RuntimeError(f"Gemini API Error ({last_error.code}): {last_error.message}") from last_error
    raise RuntimeError("ไม่สามารถเรียกใช้งาน Gemini API ได้")


def analyze_and_design_tpt(
    api_key: str,
    prompt_topic: str,
    grade: str,
    difficulty: str,
    model: str | None = None,
):
    """ให้ Gemini วิเคราะห์โจทย์ ออกแบบโครงสร้าง และเขียน SEO สำหรับ TPT"""
    client = get_client(api_key)

    system_prompt = (
        "You are an expert Teachers Pay Teachers (TPT) Top Seller and Curriculum Designer. "
        "Analyze the user's request and design a complete worksheet blueprint in JSON format."
    )

    user_prompt = f"""
    Design a worksheet pack for:
    - Topic: {prompt_topic}
    - Grade Level: {grade}
    - Difficulty: {difficulty}

    Return strictly a JSON object with these exact keys:
    {{
        "tpt_title": "Catchy SEO Title (max 80 chars, include grade & keywords)",
        "tpt_subtitle": "Engaging subtitle highlighting benefits & page count",
        "tpt_description": "Full TPT product description (with bullet points, What's Included, Standards)",
        "recommended_style": "Description of layout, header, and border style",
        "worksheet_header_title": "Short title printed at the top of the worksheet",
        "student_instructions": "Clear 1-sentence instruction for students",
        "sample_questions": [
            {{"q": "Question text or math problem (e.g., 12 + 5 = ___)", "a": "Answer (e.g., 17)"}}
        ]
    }}
    Include 12 sample_questions suitable for 1 page.
    """

    return _generate_json(
        client=client,
        contents=user_prompt,
        system_instruction=system_prompt,
        temperature=0.7,
        model=model,
    )


def revise_design_tpt(
    api_key: str,
    design_data: dict,
    edit_instruction: str,
    model: str | None = None,
):
    """โหมดแก้ไข: ปรับชื่อ TPT, คำอธิบาย, คำชี้แจง หรือชุดโจทย์ตัวอย่างตามคำสั่ง"""
    client = get_client(api_key)

    prompt = f"""
    Revise the following worksheet blueprint according to the user's edit instruction.
    Keep the exact same JSON schema and preserve parts that are not requested to change.

    Edit instruction:
    {edit_instruction}

    Current JSON:
    {json.dumps(design_data, ensure_ascii=False)}
    """

    return _generate_json(
        client=client,
        contents=prompt,
        temperature=0.6,
        model=model,
    )


def revise_page_questions(
    api_key: str,
    design_data: dict,
    questions: list,
    edit_instruction: str,
    model: str | None = None,
):
    """โหมดแก้ไขเฉพาะชุดโจทย์/เฉลยของหน้า"""
    client = get_client(api_key)

    prompt = f"""
    Revise this worksheet page's questions and answers according to the edit instruction.
    Title: {design_data.get('worksheet_header_title', '')}
    Edit instruction: {edit_instruction}

    Return strictly a JSON array of objects with keys "q" and "a":
    {json.dumps(questions, ensure_ascii=False)}
    """

    return _generate_json(
        client=client,
        contents=prompt,
        temperature=0.6,
        model=model,
    )


def generate_bulk_pages(
    api_key: str,
    design_data: dict,
    total_pages: int,
    items_per_page: int = 12,
    model: str | None = None,
    sleep_seconds: float = 1.5,
):
    """สร้างโจทย์เพิ่มสูงสุด 100 หน้า (แบ่งยิง API เป็นรอบเพื่อลดโอกาสติด Limit)"""
    client = get_client(api_key)
    all_pages = []

    batch_size = 5
    for start_page in range(1, total_pages + 1, batch_size):
        end_page = min(start_page + batch_size - 1, total_pages)
        num_in_batch = end_page - start_page + 1

        prompt = f"""
        Generate {num_in_batch} unique worksheet pages (numbered {start_page} to {end_page}) for:
        Title: {design_data['worksheet_header_title']}
        Instructions: {design_data['student_instructions']}
        Each page MUST have exactly {items_per_page} unique questions with answers.
        Do NOT repeat questions across pages.

        Return strictly a JSON array of pages:
        [
            {{
                "page_num": {start_page},
                "questions": [
                    {{"q": "...", "a": "..."}}
                ]
            }}
        ]
        """
        batch_data = _generate_json(
            client=client,
            contents=prompt,
            temperature=0.8,
            model=model,
        )
        for i, page in enumerate(batch_data):
            page["page_num"] = start_page + i
        all_pages.extend(batch_data)

        if end_page < total_pages and sleep_seconds > 0:
            time.sleep(sleep_seconds)

    return all_pages[:total_pages]
