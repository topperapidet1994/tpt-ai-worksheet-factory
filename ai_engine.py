import json
from google import genai
from google.genai import types

def get_client(api_key: str):
    return genai.Client(api_key=api_key)

def analyze_and_design_tpt(api_key: str, prompt_topic: str, grade: str, difficulty: str):
    """ให้ Gemini วิเคราะห์โจทย์ ออกแบบโครงสร้าง และเขียน SEO สำหรับ TPT"""
    client = get_client(api_key)
    
    system_prompt = """
    You are an expert Teachers Pay Teachers (TPT) Top Seller and Curriculum Designer.
    Analyze the user's request and design a complete worksheet blueprint in JSON format.
    """
    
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
    
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            temperature=0.7
        )
    )
    return json.loads(response.text)

def generate_bulk_pages(api_key: str, design_data: dict, total_pages: int, items_per_page: int = 12):
    """สร้างโจทย์เพิ่มสูงสุด 100 หน้า (แบ่งยิง API เป็นรอบเพื่อไม่ให้ติด Limit)"""
    client = get_client(api_key)
    all_pages = []
    
    # แบ่งสร้างทีละ 5 หน้าต่อ 1 Request เพื่อความเสถียรและไม่ซ้ำ
    batch_size = 5
    for start_page in range(1, total_pages + 1, batch_size):
        end_page = min(start_page + batch_size - 1, total_pages)
        num_in_batch = end_page - start_page + 1
        
        prompt = f"""
        Generate {num_in_batch} unique worksheet pages for:
        Title: {design_data['worksheet_header_title']}
        Instructions: {design_data['student_instructions']}
        Each page MUST have exactly {items_per_page} unique questions with answers.
        Do NOT repeat questions across pages.
        
        Return strictly a JSON array of pages:
        [
            {{
                "page_num": 1,
                "questions": [
                    {{"q": "...", "a": "..."}}
                ]
            }}
        ]
        """
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.8
            )
        )
        batch_data = json.loads(response.text)
        all_pages.extend(batch_data)
        
    return all_pages[:total_pages]
