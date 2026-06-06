import os
import logging
from typing import Dict, Any, List

logger = logging.getLogger("document-automation")
logger.setLevel(logging.INFO)

# Global flag for docling availability
DOCLING_AVAILABLE = False
try:
    from docling.document_converter import DocumentConverter
    DOCLING_AVAILABLE = True
    logger.info("Docling is available and will be used as primary parser.")
except ImportError:
    logger.warning("Docling is not installed. Using fallback pdfplumber/pymupdf and LLM Vision extraction.")

import fitz  # PyMuPDF
import pdfplumber
from PIL import Image

def extract_pdf_fallback(file_path: str) -> Dict[str, Any]:
    """
    Extracts text and coordinate metadata using pdfplumber and PyMuPDF.
    """
    text_content = []
    fields_found = []
    pages_data = []

    # 1. Extract text and bounding boxes using pdfplumber
    try:
        with pdfplumber.open(file_path) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                page_text = page.extract_text() or ""
                text_content.append(page_text)
                
                # Extract words with bounding boxes for coordinate mapping
                words = page.extract_words()
                page_words = []
                for word in words:
                    page_words.append({
                        "text": word["text"],
                        "x0": float(word["x0"]),
                        "top": float(word["top"]),
                        "x1": float(word["x1"]),
                        "bottom": float(word["bottom"])
                    })
                
                pages_data.append({
                    "page_number": page_idx + 1,
                    "width": float(page.width),
                    "height": float(page.height),
                    "words": page_words
                })
    except Exception as e:
        logger.error(f"Error extracting PDF via pdfplumber: {e}")

    # Combine text
    full_text = "\n--- PAGE BREAK ---\n".join(text_content)
    
    return {
        "text": full_text,
        "pages": pages_data,
        "method": "pdfplumber_fallback",
        "file_type": "pdf"
    }

def extract_image_metadata(file_path: str) -> Dict[str, Any]:
    """
    Extracts basic metadata from image.
    Because there is no heavy local OCR engine, the image will be transcribed 
    using LLM Vision model in the llm module.
    """
    try:
        with Image.open(file_path) as img:
            width, height = img.size
            format_name = img.format
        
        return {
            "text": "[Image file. Content will be analyzed using Vision LLM]",
            "pages": [{
                "page_number": 1,
                "width": float(width),
                "height": float(height),
                "words": []
            }],
            "method": "vision_llm_deferred",
            "file_type": "image",
            "image_path": file_path
        }
    except Exception as e:
        logger.error(f"Error opening image metadata: {e}")
        return {
            "text": "",
            "pages": [],
            "method": "error",
            "file_type": "image",
            "error": str(e)
        }

def extract_docling(file_path: str) -> Dict[str, Any]:
    """
    Extracts text using Docling layout analyzer.
    """
    try:
        converter = DocumentConverter()
        result = converter.convert(file_path)
        # Export as markdown text
        markdown_text = result.document.export_to_markdown()
        
        # Build pages structure similar to fallback to ensure consistent downstream processing
        pages_data = []
        # Fallback to get dimensions from PyMuPDF
        try:
            doc = fitz.open(file_path)
            for idx, page in enumerate(doc):
                pages_data.append({
                    "page_number": idx + 1,
                    "width": float(page.rect.width),
                    "height": float(page.rect.height),
                    "words": [] # docling parses tables/structure; coordinates mapped separately if needed
                })
        except Exception:
            pages_data.append({
                "page_number": 1,
                "width": 612.0,  # Standard letter width
                "height": 792.0, # Standard letter height
                "words": []
            })
            
        return {
            "text": markdown_text,
            "pages": pages_data,
            "method": "docling",
            "file_type": "pdf" if file_path.lower().endswith('.pdf') else "docx"
        }
    except Exception as e:
        logger.error(f"Docling conversion failed: {e}. Falling back to default tools.")
        if file_path.lower().endswith('.pdf'):
            return extract_pdf_fallback(file_path)
        else:
            raise e

def process_document(file_path: str) -> Dict[str, Any]:
    """
    Main entry point for document processing. Selects best available extractor.
    """
    ext = os.path.splitext(file_path)[1].lower()
    
    if ext in ['.jpg', '.jpeg', '.png', '.webp', '.bmp']:
        return extract_image_metadata(file_path)
        
    if DOCLING_AVAILABLE:
        try:
            return extract_docling(file_path)
        except Exception:
            if ext == '.pdf':
                return extract_pdf_fallback(file_path)
            else:
                raise ValueError("Docling failed and file type has no fallback.")
    else:
        if ext == '.pdf':
            return extract_pdf_fallback(file_path)
        elif ext in ['.docx', '.doc']:
            # Minimal docx text extractor
            try:
                import docx
                doc = docx.Document(file_path)
                fullText = []
                for para in doc.paragraphs:
                    fullText.append(para.text)
                return {
                    "text": "\n".join(fullText),
                    "pages": [{"page_number": 1, "width": 612.0, "height": 792.0, "words": []}],
                    "method": "python-docx",
                    "file_type": "docx"
                }
            except Exception as e:
                logger.error(f"Docx fallback read failed: {e}")
                # Simple string dump for txt or similar
                with open(file_path, 'r', errors='ignore') as f:
                    content = f.read()
                return {
                    "text": content,
                    "pages": [{"page_number": 1, "width": 612.0, "height": 792.0, "words": []}],
                    "method": "txt_fallback",
                    "file_type": "text"
                }
        else:
            # Try plain text reading
            try:
                with open(file_path, 'r', errors='ignore') as f:
                    content = f.read()
                return {
                    "text": content,
                    "pages": [{"page_number": 1, "width": 612.0, "height": 792.0, "words": []}],
                    "method": "text_fallback",
                    "file_type": "text"
                }
            except Exception as e:
                raise ValueError(f"Unsupported file type or extraction failed: {e}")