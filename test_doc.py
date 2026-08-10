import sys
sys.path.append('backend')
from models.schemas import LLMDraftResponse, TemplateFields
from services.document_service import generate_documents

json_data = LLMDraftResponse(
    template_fields=TemplateFields(
        department="Education",
        gr_number="1234",
        date="2026-08-02",
        subject="Test",
        references=["Ref 1", "Ref 2"],
        body=["Body 1", "Body 2"],
        clauses=["Clause 1"],
        financial_implications="None",
        implementation="None",
        signature="Signed",
        designation="Officer",
        footer="Footer",
        copy_to=["Copy 1"]
    ),
    references=[],
    conflicts=[]
)

try:
    docx, pdf = generate_documents(json_data)
    print("Success:", docx, pdf)
except Exception as e:
    import traceback
    traceback.print_exc()
