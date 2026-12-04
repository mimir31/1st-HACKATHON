import os
from PIL import Image, ImageDraw, ImageFont

def generate_sample_form():
    # Size like a standard A4 page at 96 DPI: 800 x 1100
    width = 800
    height = 1100
    img = Image.new('RGB', (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    
    # Try loading Arial font
    try:
        font_title = ImageFont.truetype("arial.ttf", 24)
        font_header = ImageFont.truetype("arial.ttf", 16)
        font_body = ImageFont.truetype("arial.ttf", 14)
    except IOError:
        font_title = font_header = font_body = ImageFont.load_default()
        
    # Draw border
    draw.rectangle([(20, 20), (width - 20, height - 20)], outline=(100, 116, 139), width=3)
    draw.rectangle([(25, 25), (width - 25, height - 25)], outline=(226, 232, 240), width=1)
    
    # Title
    draw.text((40, 50), "GOVERNMENT OF NATIONAL CAPITAL TERRITORY", fill=(15, 23, 42), font=font_header)
    draw.text((40, 75), "SCHOLARSHIP & FINANCIAL ASSISTANCE FORM", fill=(29, 78, 216), font=font_title)
    draw.line([(40, 115), (width - 40, 115)], fill=(29, 78, 216), width=2)
    
    # Instructions
    draw.text((40, 130), "Instructions: Please fill out all fields in BLOCK LETTERS. Supporting credentials", fill=(100, 116, 139), font=font_body)
    draw.text((40, 150), "(Aadhaar Card, PAN Card) must be linked to verify the information.", fill=(100, 116, 139), font=font_body)
    
    # Fields section
    draw.text((40, 200), "PERSONAL DETAILS", fill=(29, 78, 216), font=font_header)
    draw.line([(40, 225), (250, 225)], fill=(29, 78, 216), width=1)
    
    # Fields mapping: (label, y_pos)
    fields = [
        ("Full Name", 250),
        ("Date of Birth", 310),
        ("Aadhaar Number", 370),
        ("PAN Number", 430),
        ("Email Address", 490),
        ("Phone Number", 550),
        ("Residential Address", 610)
    ]
    
    for label, y in fields:
        draw.text((40, y), f"{label}:", fill=(15, 23, 42), font=font_body)
        # Draw input box
        if label == "Residential Address":
            draw.rectangle([(200, y - 5), (width - 50, y + 60)], outline=(203, 213, 225), width=1)
        else:
            draw.rectangle([(200, y - 5), (width - 50, y + 25)], outline=(203, 213, 225), width=1)
            
    # Footer info
    draw.text((40, height - 80), "Applicant Signature: _________________________", fill=(71, 85, 105), font=font_body)
    draw.text((width - 300, height - 80), "Date: _____ / _____ / _________", fill=(71, 85, 105), font=font_body)
    
    # Save directory
    os.makedirs("../frontend/public/samples", exist_ok=True)
    img.save("../frontend/public/samples/sample_form.png")
    print("Generated sample_form.png successfully.")

def generate_sample_docs():
    os.makedirs("../frontend/public/samples", exist_ok=True)
    
    aadhaar_content = (
        "GOVERNMENT OF INDIA\n"
        "UNIQUE IDENTIFICATION AUTHORITY OF INDIA (UIDAI)\n"
        "Aadhaar Card Copy\n"
        "---------------------------------------\n"
        "Aadhaar Number: 4521 8963 1254\n"
        "Name: Vedant Sharma\n"
        "Date of Birth: 15/08/2004\n"
        "Gender: Male\n"
        "Address: 404, Green Meadows, Sector 15, Navi Mumbai, Maharashtra - 400614\n"
    )
    
    pan_content = (
        "INCOME TAX DEPARTMENT\n"
        "GOVERNMENT OF INDIA\n"
        "Permanent Account Number Card (PAN)\n"
        "---------------------------------------\n"
        "PAN Number: ABCDE1234F\n"
        "Name: Vedant Sharma\n"
        "Father's Name: Rajendra Sharma\n"
        "Date of Birth: 15/08/2004\n"
    )
    
    with open("../frontend/public/samples/sample_aadhaar.txt", "w", encoding="utf-8") as f:
        f.write(aadhaar_content)
        
    with open("../frontend/public/samples/sample_pan.txt", "w", encoding="utf-8") as f:
        f.write(pan_content)
        
    print("Generated sample supporting document text files successfully.")

if __name__ == "__main__":
    generate_sample_form()
    generate_sample_docs()
