import os
import json
import base64
import logging
from typing import List, Dict, Any
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("document-automation")

# Initialize client
def get_groq_client():
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        logger.warning("GROQ_API_KEY environment variable is not set. LLM requests will fail.")
        # Return a dummy client or none, raise error inside functions if called
    return Groq(api_key=api_key)

def encode_image(image_path: str) -> str:
    """Encode local image to base64 string."""
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

def analyze_form_schema(ocr_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyzes an empty form's OCR text or image layout using Groq.
    Identifies the fields to fill and the supporting documents required.
    """
    client = get_groq_client()
    
    file_type = ocr_data.get("file_type", "pdf")
    method = ocr_data.get("method", "")
    
    system_prompt = (
        "You are an expert document analysis AI. Your task is to analyze the provided empty application form "
        "and output a structured JSON schema representing the fields that need to be filled in this form, "
        "along with the list of supporting documents required to complete the form (e.g. Aadhaar Card, PAN Card, Photo, Utility Bill, etc.).\n\n"
        "Return a JSON object with EXACTLY the following structure:\n"
        "{\n"
        "  \"form_title\": \"Name of the form\",\n"
        "  \"required_supporting_docs\": [\"Document 1 Name\", \"Document 2 Name\"],\n"
        "  \"fields\": [\n"
        "    {\n"
        "      \"id\": \"field_id_snake_case\",\n"
        "      \"label\": \"Field Label as it appears (e.g. First Name)\",\n"
        "      \"description\": \"Helpful description of what this field asks for\",\n"
        "      \"type\": \"text | date | number | select\",\n"
        "      \"options\": [], // only if type is select\n"
        "      \"value\": null\n"
        "    }\n"
        "  ]\n"
        "}\n\n"
        "Only output valid JSON. Do not include markdown formatting or reasoning."
    )
    
    user_prompt = f"Analyze this form content extracted via {method}:\n\n{ocr_data.get('text', '')}"
    
    try:
        # Use vision model if it's an image
        if file_type == "image" or method == "vision_llm_deferred":
            image_path = ocr_data.get("image_path")
            if not image_path or not os.path.exists(image_path):
                raise ValueError("Image path not found for vision analysis.")
                
            base64_image = encode_image(image_path)
            
            response = client.chat.completions.create(
                model="meta-llama/llama-4-scout-17b-16e-instruct",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Analyze the image of this empty form and identify its title, required fields, and what supporting documents would be needed to fill it out."},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
        else:
            # Text based model
            response = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
        result_text = response.choices[0].message.content
        return json.loads(result_text)
        
    except Exception as e:
        logger.error(f"Error analyzing form with Groq: {e}")
        # Return fallback mock schema
        return {
            "form_title": "Form Analysis Failed",
            "required_supporting_docs": ["Aadhaar Card", "PAN Card"],
            "fields": [
                {"id": "full_name", "label": "Full Name", "description": "Full name of the applicant", "type": "text", "value": None},
                {"id": "date_of_birth", "label": "Date of Birth", "description": "Date of birth (DD/MM/YYYY)", "type": "date", "value": None},
                {"id": "id_number", "label": "Identity Number", "description": "Aadhaar or PAN Card number", "type": "text", "value": None}
            ],
            "error": str(e)
        }

def match_supporting_data_with_fields(form_fields: List[Dict[str, Any]], supporting_docs_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Takes empty form fields and extracted content of supporting documents.
    Uses Groq LLM to extract matched values for empty fields.
    """
    client = get_groq_client()
    
    system_prompt = (
        "You are an expert document processing assistant. You will be given a list of form fields that need to be filled "
        "and the text contents of several uploaded supporting documents (like identity cards, certificates, etc.).\n\n"
        "Your task is to extract information from the supporting documents and map them to the corresponding form fields.\n"
        "Return a JSON list representing the fields with their filled 'value' attribute populated. Do not alter the field 'id', 'label', 'description' or 'type'.\n\n"
        "Only output valid JSON in the format of an array of objects:\n"
        "[\n"
        "  {\n"
        "    \"id\": \"field_id\",\n"
        "    \"label\": \"field_label\",\n"
        "    \"description\": \"field_description\",\n"
        "    \"type\": \"field_type\",\n"
        "    \"value\": \"Extracted Value\"\n"
        "  }\n"
        "]"
    )
    
    # Format the data for the LLM
    docs_summary = ""
    for idx, doc in enumerate(supporting_docs_data):
        docs_summary += f"\n--- Supporting Document {idx+1}: {doc.get('name', 'Unnamed')} ---\n"
        docs_summary += f"Content: {doc.get('text', '')}\n"
        
    user_prompt = (
        f"Here are the form fields to fill:\n{json.dumps(form_fields, indent=2)}\n\n"
        f"Here is the text extracted from the uploaded supporting documents:\n{docs_summary}\n\n"
        f"Please extract the relevant details and fill in the values."
    )
    
    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        
        result_text = response.choices[0].message.content
        result_json = json.loads(result_text)
        
        # Groq might return {"fields": [...]} or just the array directly. Normalize it:
        if isinstance(result_json, dict):
            if "fields" in result_json:
                return result_json["fields"]
            elif "data" in result_json:
                return result_json["data"]
            else:
                # Return the keys in a list
                return list(result_json.values())
        return result_json
        
    except Exception as e:
        logger.error(f"Error matching supporting data: {e}")
        return form_fields
