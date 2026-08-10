import os
import fitz  # PyMuPDF
import pytesseract
from PIL import Image
import io

PDF_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "mahGRs", "raw_pdfs"))
OUTPUT_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "mahGRs", "GR_combine", "scraped_grs_all.txt"))

# Ensure Tesseract is installed locally and this path is correct!
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

def process_pdfs():
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
    
    if not os.path.exists(PDF_DIR):
        print(f"Directory {PDF_DIR} does not exist. Please run scraper.py first.")
        return
        
    pdf_files = [f for f in os.listdir(PDF_DIR) if f.endswith('.pdf')]
    print(f"Found {len(pdf_files)} PDFs to process via Tesseract...")
    
    with open(OUTPUT_FILE, "w", encoding="utf-8") as outfile:
        for idx, pdf_name in enumerate(pdf_files, 1):
            pdf_path = os.path.join(PDF_DIR, pdf_name)
            try:
                doc = fitz.open(pdf_path)
                full_text = ""
                
                print(f"Processing ({idx}/{len(pdf_files)}): {pdf_name}")
                
                for page in doc:
                    pix = page.get_pixmap()
                    img_bytes = pix.tobytes("png")
                    img = Image.open(io.BytesIO(img_bytes))
                    
                    # Run Tesseract with Marathi and English support
                    page_text = pytesseract.image_to_string(img, lang='mar+eng')
                    full_text += page_text + "\n"
                
                # Format exactly like our existing ingest pipeline expects
                outfile.write("=" * 100 + "\n")
                outfile.write(f"GR No. : SCRAPED-{idx}\n")
                # We mark it as 'Scraped GR' for the department, which will force the AI classifier to run
                # during ingest.py and automatically assign it to one of the 33 official departments!
                outfile.write(f"Department : Unknown (Requires AI Classification)\n")
                outfile.write(f"Source File : {pdf_name}\n")
                outfile.write("=" * 100 + "\n\n")
                outfile.write(full_text.strip())
                outfile.write("\n\n\n\n\n")
                
            except Exception as e:
                print(f"Failed to OCR {pdf_name}: {e}")
                
    print(f"\nAll PDFs OCR'd! Text saved to: {OUTPUT_FILE}")
    print("You can now point the config.py DATASET_PATH to this file and hit /api/rag/ingest!")

if __name__ == "__main__":
    process_pdfs()
