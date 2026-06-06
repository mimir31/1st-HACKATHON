import os
import uuid
import shutil
import logging
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Import our custom modules
from ocr import process_document
from llm import analyze_form_schema, match_supporting_data_with_fields
from pdf_manager import overlay_values_on_pdf, overlay_values_on_image

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("document-automation")

app = FastAPI(title="AI-Powered Government Document Automation API")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For hackathon, allow all. In production, restrict to frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Base directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
OUTPUT_DIR = os.path.join(DATA_DIR, "outputs")
STATIC_DIR = os.path.join(DATA_DIR, "static")

# Ensure directories exist
for folder in [UPLOAD_DIR, OUTPUT_DIR, STATIC_DIR]:
    os.makedirs(folder, exist_ok=True)

# Mount static files to serve form page images
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Keep track of active session files (in memory, for hackathon demo simplicity)
# Schema: { session_id: { "original_file": path, "file_type": "pdf" | "image", "pages": [...] } }
sessions_db = {}

class FillFormRequest(BaseModel):
    fields: List[Dict[str, Any]]
    supporting_docs: List[Dict[str, Any]]

class GeneratePDFRequest(BaseModel):
    session_id: str
    fields: List[Dict[str, Any]]
    coords: Optional[List[Dict[str, Any]]] = None

@app.get("/")
def read_root():
    return {"message": "AI-Powered Government Document Automation Backend Active"}

@app.post("/upload-form")
async def upload_form(file: UploadFile = File(...)):
    """
    Receives the initial empty form file, processes OCR, renders pages to images for the UI preview.
    """
    session_id = str(uuid.uuid4())
    file_ext = os.path.splitext(file.filename)[1].lower()
    
    if file_ext not in [".pdf", ".png", ".jpg", ".jpeg", ".webp"]:
        raise HTTPException(status_code=400, detail="Unsupported file format. Please upload PDF or Image.")
        
    filename = f"{session_id}_original{file_ext}"
    file_path = os.path.join(UPLOAD_DIR, filename)
    
    # Save the file
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        logger.error(f"Failed to save uploaded file: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")

    # Extract text content
    try:
        ocr_result = process_document(file_path)
    except Exception as e:
        logger.error(f"OCR extraction failed: {e}")
        raise HTTPException(status_code=500, detail=f"OCR processing failed: {str(e)}")
        
    # Analyze form fields and required documents with Groq LLM
    analysis = analyze_form_schema(ocr_result)
    
    # Generate image previews of the pages so frontend can show them in canvas overlay
    pages_images = []
    file_type = "pdf" if file_ext == ".pdf" else "image"
    
    try:
        if file_type == "pdf":
            import fitz
            doc = fitz.open(file_path)
            for page_idx in range(len(doc)):
                page = doc[page_idx]
                pix = page.get_pixmap(dpi=150)
                image_filename = f"{session_id}_page_{page_idx}.jpg"
                image_path = os.path.join(STATIC_DIR, image_filename)
                pix.save(image_path)
                pages_images.append({
                    "page_index": page_idx + 1,
                    "url": f"/static/{image_filename}",
                    "width": float(page.rect.width),
                    "height": float(page.rect.height)
                })
            doc.close()
        else:
            # It's an image, copy it directly to static folder as page 1
            image_filename = f"{session_id}_page_0{file_ext}"
            image_path = os.path.join(STATIC_DIR, image_filename)
            shutil.copy(file_path, image_path)
            
            from PIL import Image as PILImage
            with PILImage.open(file_path) as img:
                width, height = img.size
                
            pages_images.append({
                "page_index": 1,
                "url": f"/static/{image_filename}",
                "width": float(width),
                "height": float(height)
            })
    except Exception as e:
        logger.error(f"Failed to render preview images: {e}")
        # Non-blocking: we still have the layout info

    # Store in memory DB
    sessions_db[session_id] = {
        "original_file": file_path,
        "file_type": file_type,
        "pages": pages_images,
        "fields": analysis.get("fields", [])
    }
    
    return {
        "session_id": session_id,
        "form_title": analysis.get("form_title", "Uploaded Application Form"),
        "required_supporting_docs": analysis.get("required_supporting_docs", []),
        "fields": analysis.get("fields", []),
        "pages": pages_images,
        "file_type": file_type
    }

@app.post("/upload-supporting-docs")
async def upload_supporting_docs(
    session_id: str = Form(...),
    files: List[UploadFile] = File(...)
):
    """
    Receives supporting documents, extracts text content from each.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded.")
        
    extracted_docs = []
    
    for file in files:
        file_ext = os.path.splitext(file.filename)[1].lower()
        doc_id = str(uuid.uuid4())
        filename = f"{session_id}_doc_{doc_id}{file_ext}"
        file_path = os.path.join(UPLOAD_DIR, filename)
        
        try:
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
                
            # Process OCR
            ocr_result = process_document(file_path)
            
            extracted_docs.append({
                "name": file.filename,
                "text": ocr_result.get("text", ""),
                "file_type": file_ext
            })
        except Exception as e:
            logger.error(f"Failed to process supporting doc {file.filename}: {e}")
            # Continue with other files if one fails
            
    return {"supporting_docs_data": extracted_docs}

@app.post("/fill-form")
async def fill_form(request: FillFormRequest):
    """
    Fills the empty form fields by matching them against text from supporting documents using Groq LLM.
    """
    try:
        filled_fields = match_supporting_data_with_fields(request.fields, request.supporting_docs)
        return {"fields": filled_fields}
    except Exception as e:
        logger.error(f"Form filling failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fill form fields: {str(e)}")

@app.post("/generate-pdf")
async def generate_pdf(request: GeneratePDFRequest):
    """
    Generates a filled PDF by overlaying text onto the original template layout.
    """
    session_id = request.session_id
    if session_id not in sessions_db:
        raise HTTPException(status_code=404, detail="Session not found. Please upload the form again.")
        
    session_data = sessions_db[session_id]
    original_path = session_data["original_file"]
    file_type = session_data["file_type"]
    
    output_filename = f"{session_id}_filled.pdf"
    output_path = os.path.join(OUTPUT_DIR, output_filename)
    
    try:
        if file_type == "pdf":
            overlay_values_on_pdf(
                original_pdf_path=original_path,
                output_pdf_path=output_path,
                fields=request.fields,
                user_coords=request.coords
            )
        else:
            overlay_values_on_image(
                original_image_path=original_path,
                output_pdf_path=output_path,
                fields=request.fields,
                user_coords=request.coords
            )
            
        return {
            "download_url": f"/download-pdf/{session_id}",
            "filename": "filled_application.pdf"
        }
    except Exception as e:
        logger.error(f"PDF generation failed: {e}")
        raise HTTPException(status_code=500, detail=f"Error generating filled PDF: {str(e)}")

@app.get("/download-pdf/{session_id}")
async def download_pdf(session_id: str):
    """
    Serves the filled PDF download.
    """
    output_filename = f"{session_id}_filled.pdf"
    output_path = os.path.join(OUTPUT_DIR, output_filename)
    
    if not os.path.exists(output_path):
        raise HTTPException(status_code=404, detail="Filled PDF file not found. Please generate it first.")
        
    return FileResponse(
        path=output_path,
        media_type="application/pdf",
        filename="filled_application.pdf"
    )

if __name__ == "__main__":
    import uvicorn
    # Set host/port
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
