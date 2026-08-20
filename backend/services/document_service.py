import os
import fitz  # PyMuPDF
from models.schemas import LLMDraftResponse
import typst

OUTPUT_DIR = "./data/output"
os.makedirs(OUTPUT_DIR, exist_ok=True)
import shutil
if os.path.exists("./data/logo.png") and not os.path.exists(os.path.join(OUTPUT_DIR, "logo.png")):
    shutil.copy("./data/logo.png", os.path.join(OUTPUT_DIR, "logo.png"))

def generate_documents(json_data: LLMDraftResponse):
    fields = json_data.template_fields
    
    # Detect language by checking for Devanagari characters in the subject
    is_marathi = any('\u0900' <= c <= '\u097F' for c in (fields.subject or ""))

    # Translations based on language
    t_gov = "महाराष्ट्र शासन" if is_marathi else "GOVERNMENT OF MAHARASHTRA"
    t_gr_no = "शासन परिपत्रक क्रमांक :" if is_marathi else "Government Resolution No.:"
    t_date = "दिनांक :" if is_marathi else "Date:"
    t_ref = "संदर्भ :" if is_marathi else "Reference :"
    t_res = "शासन परिपत्रक :" if is_marathi else "Resolution :"
    t_order = "महाराष्ट्राचे राज्यपाल यांच्या आदेशानुसार व नावाने," if is_marathi else "By order and in the name of the Governor of Maharashtra,"
    t_copy = "प्रत," if is_marathi else "Copy To,"
    t_page = "पृष्ठ" if is_marathi else "Page"
    t_of = "पैकी" if is_marathi else "of"
    t_financial = "आर्थिक भार :" if is_marathi else "Financial Implications:"
    t_implementation = "अंमलबजावणी :" if is_marathi else "Implementation:"
    t_address_typst = "हुतात्मा राजगुरू चौक, मादाम कामा रोड, \\\n  मंत्रालय, मुंबई-४०० ०३२ \\" if is_marathi else "Hutatma Rajguru Chowk, Madam Cama Road, \\\n  Mantralaya, Mumbai-400 032 \\"
    t_address_docx = "हुतात्मा राजगुरू चौक, मादाम कामा रोड, मंत्रालय, मुंबई-४०० ०३२\n" if is_marathi else "Hutatma Rajguru Chowk, Madam Cama Road, Mantralaya, Mumbai-400 032\n"
    t_sig_date = "दिनांक :" if is_marathi else "Date:"
    t_sig_prefix = "डिजिटल स्वाक्षरी :" if is_marathi else "Digitally signed by"

    def to_marathi_date(date_str):
        if not date_str: return ""
        date_str = str(date_str)
        if not is_marathi: return date_str
        months = {
            "January": "जानेवारी", "February": "फेब्रुवारी", "March": "मार्च", 
            "April": "एप्रिल", "May": "मे", "June": "जून", 
            "July": "जुलै", "August": "ऑगस्ट", "September": "सप्टेंबर", 
            "October": "ऑक्टोबर", "November": "नोव्हेंबर", "December": "डिसेंबर"
        }
        digits = {"0": "०", "1": "१", "2": "२", "3": "३", "4": "४", 
                  "5": "५", "6": "६", "7": "७", "8": "८", "9": "९"}
        for eng, mar in months.items():
            date_str = date_str.replace(eng, mar)
        for e, m in digits.items():
            date_str = date_str.replace(e, m)
        return date_str
        
    date_formatted = to_marathi_date(fields.date)

    
    copy_to_list = fields.copy_to if hasattr(fields, 'copy_to') and fields.copy_to else []
    first_copy = copy_to_list[0] if len(copy_to_list) > 0 else ""
    rest_copy = "\n\n".join([f"  {i+2}) {c}" for i, c in enumerate(copy_to_list[1:])]) if len(copy_to_list) > 1 else ""

    if is_marathi:
        # Convert English digits to Marathi across all major text fields automatically
        digits = {"0": "०", "1": "१", "2": "२", "3": "३", "4": "४", 
                  "5": "५", "6": "६", "7": "७", "8": "८", "9": "९"}
        def m_digits(text):
            if not text: return text
            t = str(text)
            for e, m in digits.items(): t = t.replace(e, m)
            return t
        
        fields.subject = m_digits(fields.subject)
        fields.gr_number = m_digits(fields.gr_number)
        fields.financial_implications = m_digits(fields.financial_implications)
        fields.implementation = m_digits(fields.implementation)
        if hasattr(fields, 'body') and fields.body: fields.body = [m_digits(b) for b in fields.body]
        if hasattr(fields, 'clauses') and fields.clauses: fields.clauses = [m_digits(c) for c in fields.clauses]

    # Python 3.10 compatibility: Do not use backslashes in f-string expression blocks.
    def ensure_list(val):
        if isinstance(val, list): return val
        if val is None: return []
        return [str(val)]
        
    ref_list = ensure_list(fields.references)
    if is_marathi:
        ref_list = ["कोणताही संदर्भ उपलब्ध नाही" if "no references found" in str(r).lower() else r for r in ref_list]
    fields.references = ref_list  # Update the original object so DOCX generation uses it too
    ref_str = "\n\n".join(ref_list)
    body_str = "\n\n".join(ensure_list(fields.body))
    clauses_str = "\n\n".join(ensure_list(fields.clauses))

    # Escape typst special characters roughly
    def escape_typst(text):
        if not text: return ""
        return str(text).replace("#", "\\#").replace("$", "\\$")

    # Build Typst string matching the LaTeX template
    typst_code = f"""
#set page(
  paper: "a4",
  margin: (top: 15mm, bottom: 20mm, left: 20mm, right: 20mm),
  numbering: "1",
)
#set text(font: "Mangal", size: 11pt, fallback: true)

// Centered Logo
#align(center)[
  #image("logo.png", width: 2cm)
]

#v(0.5em)

// Right aligned subject block
#align(right)[
  #box(width: 50%, align(left)[
    #set text(weight: "bold")
    {escape_typst(fields.subject)}
  ])
]

#v(0.5em)

// Centered Government / Department Header
#align(center)[
  #text(size: 16pt, weight: "bold")[{t_gov}] \\
  #v(0.2em)
  #text(size: 12pt, weight: "bold")[{escape_typst(fields.department)}] \\
  #v(0.2em)
  #text(weight: "bold")[{t_gr_no} {escape_typst(fields.gr_number)}] \\
  #v(0.2em)
  {t_address_typst}
  #text(weight: "bold")[{t_date} {escape_typst(date_formatted)}]
]

#v(0.5em)
#box([
  #underline[#text(weight: "bold")[{t_ref}]]
  #h(0.5em) {escape_typst(ref_str)}
])

#v(1em)
#text(weight: "bold")[{t_res}]

#v(0.5em)
#h(2em) {escape_typst(body_str)}

#v(0.8em)
{escape_typst(clauses_str)}

#v(1em)
*{t_financial}* {escape_typst(fields.financial_implications)}

#v(1em)
*{t_implementation}* {escape_typst(fields.implementation)}

#v(1em)
#align(center)[
  {t_order}
]

#v(0.5em)

#align(right)[
  #box(width: 40%, align(left)[
    #text(size: 8pt)[
      {t_sig_prefix} {escape_typst(fields.signature)} \\
      {t_sig_date} {escape_typst(date_formatted)} \\
    ]
    #v(0.5em)
    #h(2em) #text(weight: "bold")[({escape_typst(fields.signature)})] \\
    #h(1.5em) #text(weight: "bold")[{escape_typst(fields.designation)}]
  ])
]

#v(1em)
#text(weight: "bold")[{t_copy}] \\
#h(1.5em) 1) {escape_typst(first_copy)}

#v(2em)
#text(weight: "bold")[{t_gr_no} {escape_typst(fields.gr_number)}]
#v(0.3em)
#line(length: 100%, stroke: 1.5pt)
#v(1em)

{escape_typst(rest_copy)}
"""
    
    gr_num_safe = str(fields.gr_number).replace('/', '_') if fields.gr_number else "Draft"
    base_name = f"GR_{gr_num_safe}"
    typst_path = os.path.join(OUTPUT_DIR, f"{base_name}.typ")
    pdf_path = os.path.join(OUTPUT_DIR, f"{base_name}.pdf")
    docx_path = os.path.join(OUTPUT_DIR, f"{base_name}.docx") # We'll just fake docx for now since typst doesn't output docx easily, or create a simple one later if needed. But the PDF is what matters.
    
    with open(typst_path, "w", encoding="utf-8") as f:
        f.write(typst_code)
        
    try:
        typst.compile(typst_path, output=pdf_path)
    except Exception as e:
        print("Typst compile error:", e)
        # Fallback to fpdf or similar if it fails, but typst should work perfectly
        
    # Generate a real DOCX
    from docx import Document
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    
    doc = Document()
    
    # Set default font to Mangal for Marathi Unicode support
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Mangal'
    
    # Header
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(t_gov)
    run.bold = True
    run.font.size = Pt(16)
    
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(str(fields.department))
    run.bold = True
    run.font.size = Pt(12)
    
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"{t_gr_no} {str(fields.gr_number)}\n")
    run.bold = True
    p.add_run(t_address_docx)
    run = p.add_run(f"{t_date} {date_formatted}")
    run.bold = True
    
    # Subject
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run(str(fields.subject))
    run.bold = True
    
    # Reference
    if fields.references:
        p = doc.add_paragraph(t_ref)
        p.runs[0].bold = True
        for ref in ensure_list(fields.references):
            doc.add_paragraph(str(ref))
            
    # Resolution
    p = doc.add_paragraph(t_res)
    p.runs[0].bold = True
    
    for b in ensure_list(fields.body):
        doc.add_paragraph(str(b))
        
    for c in ensure_list(fields.clauses):
        doc.add_paragraph(str(c))
        
    if fields.financial_implications:
        p = doc.add_paragraph(f"{t_financial} ")
        p.runs[0].bold = True
        p.add_run(str(fields.financial_implications))
        
    if fields.implementation:
        p = doc.add_paragraph(f"{t_implementation} ")
        p.runs[0].bold = True
        p.add_run(str(fields.implementation))
        
    doc.add_paragraph()
    
    # Order
    p = doc.add_paragraph(t_order)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    # Signature
    p = doc.add_paragraph(f"{t_sig_prefix} {str(fields.signature)}\n{t_sig_date} {date_formatted}\n\n({str(fields.signature)})\n{str(fields.designation)}")
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    
    # Copy To
    if copy_to_list:
        p = doc.add_paragraph(t_copy)
        p.runs[0].bold = True
        for i, copy in enumerate(copy_to_list):
            doc.add_paragraph(f"{i+1}) {str(copy)}")
            
    doc.save(docx_path)
    return docx_path, pdf_path

import qrcode
import hashlib

import socket

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "localhost"

def stamp_qr_and_hash(pdf_path: str, gr_id: int) -> str:
    local_ip = get_local_ip()
    verification_url = f"http://{local_ip}:5173/verify?id={gr_id}"
    
    qr = qrcode.QRCode(version=1, box_size=5, border=2)
    qr.add_data(verification_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    
    qr_path = os.path.join(OUTPUT_DIR, f"qr_{gr_id}.png")
    img.save(qr_path)
    
    pdf = fitz.open(pdf_path)
    page = pdf[0]
    
    rect = fitz.Rect(480, 720, 560, 800)
    page.insert_image(rect, filename=qr_path)
    
    t_scan = "पडताळणीसाठी स्कॅन करा" if '\u0900' <= list(pdf.get_page_text(0))[0] <= '\u097F' else "Scan to Verify" # rough language guess
    
    text_rect = fitz.Rect(470, 805, 570, 820)
    try:
        page.insert_textbox(text_rect, t_scan, fontsize=8, fontname="mangal", fontfile="C:/Windows/Fonts/mangal.ttf", align=fitz.TEXT_ALIGN_CENTER)
    except:
        page.insert_textbox(text_rect, t_scan, fontsize=8, fontname="helv", align=fitz.TEXT_ALIGN_CENTER)
    
    pdf.save(pdf.name, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
    pdf.close()
    
    sha256 = hashlib.sha256()
    with open(pdf_path, 'rb') as f:
        while chunk := f.read(8192):
            sha256.update(chunk)
            
    if os.path.exists(qr_path):
        os.remove(qr_path)
        
    return sha256.hexdigest()

