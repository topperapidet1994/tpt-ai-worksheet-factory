import json
import time
from google import genai
from google.genai import errors, types

DEFAULT_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]


def get_client(api_key: str) -> genai.Client:
    cleaned_key = (api_key or "").strip()
    if not cleaned_key:
        raise ValueError("ยังไม่ได้กรอก Gemini API Key")
    return genai.Client(api_key=cleaned_key, http_options={"timeout": 25000})


def _generate_json(
    client: genai.Client,
    contents: str,
    system_instruction: str | None = None,
    temperature: float = 0.7,
    model: str | None = None,
    max_retries_per_model: int = 1,
    status_callback=None,
):
    models_to_try = ([model] + [m for m in DEFAULT_MODELS if m != model]) if model else list(DEFAULT_MODELS)
    last_error = None

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        temperature=temperature,
    )

    for m in models_to_try:
        for attempt in range(max_retries_per_model):
            if status_callback:
                status_callback(f"กำลังเรียก {m} (รอบ {attempt + 1})...")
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
                    time.sleep(1.0)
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
    status_callback=None,
):
    client = get_client(api_key)
    system_prompt = (
        "You are an expert Teachers Pay Teachers (TPT) Top Seller and Curriculum Designer. "
        "Return compact JSON only."
    )
    user_prompt = f"""
    Design a worksheet pack for Topic: {prompt_topic}, Grade: {grade}, Difficulty: {difficulty}.
    Keys: tpt_title, tpt_subtitle, tpt_description, recommended_style,
    worksheet_header_title, student_instructions, sample_questions (12 items of {{"q":"...","a":"..."}}).
    """
    return _generate_json(
        client=client,
        contents=user_prompt,
        system_instruction=system_prompt,
        temperature=0.7,
        model=model,
        status_callback=status_callback,
    )


def revise_design_tpt(api_key: str, design_data: dict, edit_instruction: str, model: str | None = None, status_callback=None):
    client = get_client(api_key)
    prompt = f"Revise JSON per instruction: {edit_instruction}\nJSON: {json.dumps(design_data, ensure_ascii=False)}"
    return _generate_json(client=client, contents=prompt, temperature=0.6, model=model, status_callback=status_callback)


def generate_bulk_pages(
    api_key: str,
    design_data: dict,
    total_pages: int,
    items_per_page: int = 12,
    model: str | None = None,
    sleep_seconds: float = 0.5,
    status_callback=None,
):
    client = get_client(api_key)
    all_pages = []
    batch_size = 5

    for start_page in range(1, total_pages + 1, batch_size):
        end_page = min(start_page + batch_size - 1, total_pages)
        num_in_batch = end_page - start_page + 1
        if status_callback:
            status_callback(f"กำลังสร้างหน้า {start_page}-{end_page} / {total_pages}...")

        prompt = f"""
        Generate {num_in_batch} unique worksheet pages ({start_page}..{end_page}) for "{design_data['worksheet_header_title']}".
        Each page has {items_per_page} items of {{"q":"...","a":"..."}}. Return JSON array only.
        """
        batch_data = _generate_json(client=client, contents=prompt, temperature=0.8, model=model, status_callback=status_callback)
        for i, page in enumerate(batch_data):
            page["page_num"] = start_page + i
        all_pages.extend(batch_data)

        if end_page < total_pages and sleep_seconds > 0:
            time.sleep(sleep_seconds)

    return all_pages[:total_pages]
