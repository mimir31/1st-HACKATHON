import os
import logging
import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageFont
from typing import List, Dict, Any

logger = logging.getLogger("document-automation")

def overlay_values_on_pdf(
    original_pdf_path: str,
    output_pdf_path: str,
    fields: List[Dict[str, Any]],
    user_coords: List[Dict[str, Any]] = None
) -> str:
    """
    Overlays text values onto a PDF document.
    - If user_coords is provided (from the React frontend drag-and-drop / overlay coordinate editor),
      it draws the text at the specified page coordinates.
    - Otherwise, it searches the PDF for matching labels using PyMuPDF and overlays the text 
      to the right of the matching label's bounding box.
    """
    try:
        doc = fitz.open(original_pdf_path)
    except Exception as e:
        logger.error(f"Failed to open original PDF: {e}")
        raise ValueError(f"Could not open PDF file: {e}")

    # Create a mapping of field ID/label to coordinate overrides if provided
    coord_map = {}
    if user_coords:
        for item in user_coords:
            coord_map[item.get("id")] = item

    for field in fields:
        field_id = field.get("id")
        label = field.get("label")
        value = field.get("value")
        
        if value is None or value == "":
            continue
            
        value_str = str(value)
        
        # 1. Use manual coordinate placement if available
        if field_id in coord_map:
            coord = coord_map[field_id]
            page_num = coord.get("page", 1) - 1 # 1-indexed to 0-indexed
            x = coord.get("x", 0)
            y = coord.get("y", 0)
            
            if 0 <= page_num < len(doc):
                page = doc[page_num]
                # Overlay at coordinates
                page.insert_text(
                    fitz.Point(x, y),
                    value_str,
                    fontsize=11,
                    fontname="helv",
                    color=(0, 0, 0.8) # Blue color for filled text to stand out
                )
            continue
            
        # 2. Automated placement: Search page by page for the label
        # e.g., "Full Name:" or "Name"
        placed = False
        search_terms = [f"{label}:", label]
        
        for page_idx, page in enumerate(doc):
            for term in search_terms:
                rects = page.search_for(term)
                if rects:
                    # Target the first occurrence
                    rect = rects[0]
                    # Insert text to the right of the label
                    # We add an offset to avoid overlapping the label
                    x = rect.x1 + 8
                    y = rect.y1 - 2 # Align with bottom line of text
                    
                    page.insert_text(
                        fitz.Point(x, y),
                        value_str,
                        fontsize=10,
                        fontname="helv",
                        color=(0, 0.2, 0.6) # Sleek blue color
                    )
                    placed = True
                    break
            if placed:
                break
                
        # If automated placement could not find the label, log it
        if not placed:
            logger.info(f"Could not automatically locate position for field '{label}'. Value not overlaid.")
            
    # Save the modified document
    try:
        doc.save(output_pdf_path)
        doc.close()
        return output_pdf_path
    except Exception as e:
        logger.error(f"Error saving overlaid PDF: {e}")
        raise e

def overlay_values_on_image(
    original_image_path: str,
    output_pdf_path: str,
    fields: List[Dict[str, Any]],
    user_coords: List[Dict[str, Any]] = None
) -> str:
    """
    Overlays text values on an image (JPEG/PNG) and saves the output as a PDF file.
    """
    try:
        img = Image.open(original_image_path)
        # Convert to RGB if it is RGBA (since PDF doesn't support alpha channel in standard save)
        if img.mode != 'RGB':
            img = img.convert('RGB')
    except Exception as e:
        logger.error(f"Failed to open original image: {e}")
        raise ValueError(f"Could not open image file: {e}")
        
    draw = ImageDraw.Draw(img)
    
    # Try loading a system font, fallback to default
    try:
        # Standard TrueType font on Windows
        font = ImageFont.truetype("arial.ttf", 14)
    except IOError:
        font = ImageFont.load_default()
        
    coord_map = {}
    if user_coords:
        for item in user_coords:
            coord_map[item.get("id")] = item
            
    for field in fields:
        field_id = field.get("id")
        value = field.get("value")
        
        if value is None or value == "":
            continue
            
        value_str = str(value)
        
        if field_id in coord_map:
            coord = coord_map[field_id]
            x = coord.get("x", 0)
            y = coord.get("y", 0)
            
            # Draw on image
            draw.text((x, y), value_str, fill=(0, 50, 200), font=font)
        else:
            # For images, there is no text layout to search, so we rely on user coordinates
            logger.info(f"Field '{field.get('label')}' value not drawn (no coordinates provided for image form).")
            
    # Save image directly as a PDF page
    try:
        img.save(output_pdf_path, "PDF", resolution=100.0)
        return output_pdf_path
    except Exception as e:
        logger.error(f"Failed to save image as PDF: {e}")
        raise e
