import os
from fastapi import APIRouter, HTTPException, UploadFile, File
from models.schemas import JarvisRequest, JarvisResponse, OfficerDecision
from services.llm_service import jarvis_detect_intent, jarvis_auto_resolve_conflicts, generate_gr_json
from rag.search import search_pipeline
from services.conflict_service import detect_conflicts
from services.document_service import generate_documents
import traceback
from datetime import date

router = APIRouter()

def get_qdrant_results_as_dict(objective: str, top_k: int = 3):
    search_response = search_pipeline(objective, top_k=top_k)
    docs = []
    metas = []
    scores = []
    for res in search_response.results:
        docs.append(res.text)
        scores.append(res.score)
        metas.append({
            "gr_number": res.gr_no,
            "department": res.department,
            "date": "2023-01-01", 
            "policy_area": res.department 
        })
    return {"documents": [docs], "metadatas": [metas], "scores": [scores]}

@router.post("/execute", response_model=JarvisResponse)
def execute_jarvis(request: JarvisRequest):
    is_marathi = (request.language and request.language.lower() == 'marathi')
    
    actions_prefix = []
    if is_marathi:
        from services.llm_service import translate_text
        try:
            actions_prefix.append("Marathi mode active. Translating prompt to English for internal analysis...")
            request.prompt = translate_text(request.prompt, "English", provider=request.llm_provider, model=request.llm_model)
        except Exception as e:
            actions_prefix.append(f"Translation to English failed: {e}")
            
    response = _execute_jarvis_internal(request)
    
    if is_marathi and response.text_response:
        from services.llm_service import translate_text
        try:
            response.actions_summary.append("Translating response back to Marathi...")
            response.text_response = translate_text(response.text_response, "Marathi", provider=request.llm_provider, model=request.llm_model)
        except Exception as e:
            response.actions_summary.append(f"Translation to Marathi failed: {e}")
            
    response.actions_summary = actions_prefix + response.actions_summary
    return response

def _execute_jarvis_internal(request: JarvisRequest):
    actions_summary = []
    try:
        context = request.context or {}
        
        # ---------------------------------------------------------
        # STATE MACHINE: Resume AWAITING_CONFLICT_RESOLUTION
        # ---------------------------------------------------------
        if context.get("status") == "AWAITING_CONFLICT_RESOLUTION":
            actions_summary.append("Processing user decision on legal conflicts...")
            objective = context.get("objective")
            results = context.get("retrieved_chunks")
            language = context.get("language", "Marathi")
            department = context.get("department")
            
            # Use the user's prompt (their decision) to guide the auto_resolver
            from services.llm_service import jarvis_auto_resolve_conflicts
            conflicts_data = context.get("conflicts", [])
            
            class DummyConflict:
                def __init__(self, c_id, old, latest, reason):
                    self.conflict_id = c_id
                    self.old_policy = old
                    self.latest_policy = latest
                    self.reason = reason
            
            reconstructed_conflicts = [DummyConflict(c['id'], c['old'], c['latest'], c['reason']) for c in conflicts_data]
            
            # The prompt is the user's explicit instruction on how to resolve it
            decision_prompt = f"Objective: {objective}\nUser Decision: {request.prompt}"
            auto_resolutions = jarvis_auto_resolve_conflicts(reconstructed_conflicts, decision_prompt, provider=request.llm_provider, model=request.llm_model)
            
            officer_decisions = []
            for res in auto_resolutions:
                officer_decisions.append(OfficerDecision(
                    conflict_id=res.get("conflict_id", ""),
                    selected_policy=res.get("selected_policy", ""),
                    justification=res.get("justification", "")
                ))
                actions_summary.append(f"Applied decision for conflict {res.get('conflict_id', '')[:8]}")
                
            actions_summary.append("Drafting final Government Resolution...")
            json_response = generate_gr_json(
                objective=objective, 
                retrieved_chunks=results, 
                officer_decisions=officer_decisions, 
                language=language, 
                provider=request.llm_provider, 
                model=request.llm_model
            )
            
            json_response.template_fields.date = date.today().strftime('%d %B %Y')
            actions_summary.append("Compiling PDF and DOCX formats...")
            docx_path, pdf_path = generate_documents(json_response)
            pdf_url = f"http://localhost:8080/api/download/{os.path.basename(pdf_path)}"
            
            # Clear context and save draft to context for AMEND mode
            return JarvisResponse(
                intent="DRAFT",
                final_pdf_url=pdf_url,
                actions_summary=actions_summary,
                context={"status": "DRAFT_COMPLETED", "last_draft": json_response.model_dump()}
            )
            
        # ---------------------------------------------------------
        # STANDARD ROUTER (Fresh Request)
        # ---------------------------------------------------------
        if request.prompt == "VALIDATE_CONSTITUTION":
            intent = "VALIDATE_CONSTITUTION"
            extracted_query = "Validate Constitution"
            actions_summary.append("Intent detected: VALIDATE_CONSTITUTION")
        elif request.prompt == "FORWARD_TO_DEPUTY":
            intent = "FORWARD_TO_DEPUTY"
            extracted_query = "Forward Draft"
            actions_summary.append("Intent detected: FORWARD_TO_DEPUTY")
        else:
            actions_summary.append("Analyzing prompt intent and parameters...")
            intent_data = jarvis_detect_intent(
                request.prompt, 
                provider=request.llm_provider, 
                model=request.llm_model, 
                conversation_history=request.conversation_history,
                uploaded_document_text=context.get("uploaded_document_text")
            )
            intent = intent_data.get("intent", "CHAT")
            extracted_query = intent_data.get("extracted_query", request.prompt)
        
        # If user asks to edit an uploaded document but hasn't generated a draft yet, treat it as drafting a new GR from the document.
        if intent == "AMEND" and (not context or context.get("status") != "DRAFT_COMPLETED") and context.get("uploaded_document_text"):
            intent = "DRAFT"
            actions_summary.append("Treating document edit request as new DRAFT based on upload.")
            
        search_query = extracted_query
        
        # Inject the uploaded document into the query so the downstream LLM sees it
        if context.get("uploaded_document_text") and intent in ["DRAFT", "SEARCH_SUMMARIZE"]:
            extracted_query += f"\n\n[USER ATTACHED DOCUMENT]:\n{context.get('uploaded_document_text')[:3000]}"
            
        actions_summary.append(f"Intent detected: {intent}")
        
        if intent == "SEARCH_SUMMARIZE":
            actions_summary.append(f"Searching database for: '{search_query}'...")
            results = get_qdrant_results_as_dict(search_query, top_k=3)
            actions_summary.append("Generating synthesis...")
            from services.llm_service import generate_summary
            combined_text = "\n\n".join(results["documents"][0]) if results["documents"] else ""
            if not combined_text.strip():
                final_text = "I could not find any relevant Government Resolutions for your query."
            else:
                final_text = generate_summary(f"User Query: {extracted_query}\n\nContext:\n{combined_text}", provider=request.llm_provider, model=request.llm_model)
            return JarvisResponse(intent=intent, text_response=final_text, actions_summary=actions_summary)
            
        elif intent == "DRAFT":
            actions_summary.append("Parsing parameters for drafting...")
            
            # Carry forward previous objective if the current prompt is just a short clarification
            current_extracted_query = intent_data.get("extracted_query", request.prompt)
            if context.get("objective") and len(current_extracted_query.split()) < 5:
                extracted_query = context.get("objective")
            else:
                extracted_query = current_extracted_query
                
            # Update context state
            context["objective"] = extracted_query
            context["department"] = intent_data.get("department") or context.get("department")
            
            missing_fields = []
            if len(context["objective"].split()) < 5:
                missing_fields.append("objective_details")
            if not context.get("department"):
                missing_fields.append("department")
                
            if missing_fields:
                actions_summary.append(f"Missing context parameters: {missing_fields}. Prompting user.")
                missing_str = ", ".join(missing_fields).replace("_", " ").title()
                msg = f"I can definitely draft this Government Resolution for you. However, to ensure it is accurate, could you please provide the following details: **{missing_str}**? (Any supporting documents or references would also be helpful)."
                return JarvisResponse(intent="CHAT", text_response=msg, actions_summary=actions_summary, missing_fields=missing_fields, context=context)
                
            search_query = intent_data.get("search_query", extracted_query)
            department = context.get("department", "General Administration")
            priority = intent_data.get("priority", "Standard")
            language = request.language if request.language else intent_data.get("language", "Marathi")
            actions_summary.append(f"Parameters extracted -> Dept: {department}, Priority: {priority}, Lang: {language}")
            
            actions_summary.append(f"Retrieving legal precedents for '{search_query}'...")
            results = get_qdrant_results_as_dict(search_query, top_k=3)
            
            actions_summary.append("Checking for policy conflicts...")
            
            # Prevent hallucinated conflicts from low-relevance documents
            max_score = max(results.get("scores", [[]])[0]) if results.get("scores", [[]])[0] else 0.0
            if max_score > 0.65:
                conflicts = detect_conflicts(results, search_query, provider=request.llm_provider, model=request.llm_model)
            else:
                conflicts = []
            
            if conflicts:
                actions_summary.append(f"Detected {len(conflicts)} conflict(s). Pausing for user decision.")
                from services.llm_service import jarvis_explain_conflicts
                explanation = jarvis_explain_conflicts(conflicts, search_query, provider=request.llm_provider, model=request.llm_model)
                
                # Save state so we can resume
                pending_conflicts = [{"id": c.conflict_id, "old": c.old_policy, "latest": c.latest_policy, "reason": c.reason, "similarity_score": getattr(c, 'similarity_score', 0)} for c in conflicts]
                new_context = {
                    "status": "AWAITING_CONFLICT_RESOLUTION",
                    "objective": extracted_query,
                    "retrieved_chunks": results,
                    "language": language,
                    "department": department,
                    "conflicts": pending_conflicts
                }
                conflict_options = [
                    {"label": "Accept Old Policy", "value": "I want to follow the old policy limits."},
                    {"label": "Override with New Policy", "value": "Override the old policy and enforce my new request."}
                ]
                return JarvisResponse(
                    intent="CONFLICT_DETECTED", 
                    text_response=explanation, 
                    actions_summary=actions_summary, 
                    context=new_context,
                    conflict_options=conflict_options
                )
            
            actions_summary.append("No conflicts detected.")
            actions_summary.append("Drafting final Government Resolution...")
            json_response = generate_gr_json(
                objective=extracted_query, 
                retrieved_chunks=results, 
                officer_decisions=[], 
                language=language, 
                provider=request.llm_provider, 
                model=request.llm_model
            )
            json_response.template_fields.date = date.today().strftime('%d %B %Y')
            actions_summary.append("Compiling PDF and DOCX formats...")
            docx_path, pdf_path = generate_documents(json_response)
            
            # Save to Database
            from db.database import SessionLocal
            from db.models import GeneratedGR
            import hashlib
            import json
            
            db = SessionLocal()
            gr_id = None
            try:
                sha256 = hashlib.sha256()
                with open(pdf_path, 'rb') as f:
                    while chunk := f.read(8192):
                        sha256.update(chunk)
                initial_hash = sha256.hexdigest()
                fields = json_response.template_fields
                new_gr = GeneratedGR(
                    gr_number=fields.gr_number,
                    department=fields.department,
                    subject=fields.subject,
                    date=fields.date,
                    docx_path=docx_path,
                    pdf_path=pdf_path,
                    status="PENDING_DS_REVIEW",
                    priority="High",
                    conflict_score=0,
                    desk_officer_notes="Draft generated by Jarvis",
                    draft_json=json.dumps(json_response.dict()),
                    current_hash=initial_hash,
                    desk_officer_hash=initial_hash
                )
                db.add(new_gr)
                db.commit()
                db.refresh(new_gr)
                gr_id = new_gr.id
            except Exception as e:
                print(f"Jarvis DB Error: {e}")
                db.rollback()
            finally:
                db.close()
                
            pdf_url = f"http://localhost:8080/api/download/{os.path.basename(pdf_path)}"
            return JarvisResponse(intent=intent, final_pdf_url=pdf_url, actions_summary=actions_summary, context={"status": "DRAFT_COMPLETED", "gr_id": gr_id, "last_draft": json_response.model_dump()})
            
        elif intent == "AMEND":
            if not context or context.get("status") != "DRAFT_COMPLETED":
                return JarvisResponse(intent="CHAT", text_response="There is no active draft to amend. Please generate one first.", actions_summary=actions_summary)
            
            actions_summary.append(f"Applying amendments: '{extracted_query}'...")
            from services.llm_service import jarvis_amend_draft
            from models.schemas import LLMDraftResponse
            
            amended_json_dict = jarvis_amend_draft(context["last_draft"], extracted_query, provider=request.llm_provider, model=request.llm_model)
            amended_json = LLMDraftResponse(**amended_json_dict)
            amended_json.template_fields.date = date.today().strftime('%d %B %Y')
            
            actions_summary.append("Re-compiling PDF and DOCX formats...")
            docx_path, pdf_path = generate_documents(amended_json)
            
            # Save to Database
            from db.database import SessionLocal
            from db.models import GeneratedGR
            import hashlib
            import json
            
            db = SessionLocal()
            gr_id = None
            try:
                sha256 = hashlib.sha256()
                with open(pdf_path, 'rb') as f:
                    while chunk := f.read(8192):
                        sha256.update(chunk)
                initial_hash = sha256.hexdigest()
                fields = amended_json.template_fields
                new_gr = GeneratedGR(
                    gr_number=fields.gr_number,
                    department=fields.department,
                    subject=fields.subject,
                    date=fields.date,
                    docx_path=docx_path,
                    pdf_path=pdf_path,
                    status="PENDING_DS_REVIEW",
                    priority="High",
                    conflict_score=0,
                    desk_officer_notes="Draft amended by Jarvis",
                    draft_json=json.dumps(amended_json.dict()),
                    current_hash=initial_hash,
                    desk_officer_hash=initial_hash
                )
                db.add(new_gr)
                db.commit()
                db.refresh(new_gr)
                gr_id = new_gr.id
            except Exception as e:
                print(f"Jarvis DB Error: {e}")
                db.rollback()
            finally:
                db.close()
            
            pdf_url = f"http://localhost:8080/api/download/{os.path.basename(pdf_path)}"
            return JarvisResponse(intent="DRAFT", final_pdf_url=pdf_url, actions_summary=actions_summary, context={"status": "DRAFT_COMPLETED", "gr_id": gr_id, "last_draft": amended_json.model_dump()})
            
        elif intent == "SUBMIT":
            if not context or context.get("status") != "DRAFT_COMPLETED":
                return JarvisResponse(intent="CHAT", text_response="There is no active draft to submit for the Final Seal.", actions_summary=actions_summary)
            
            actions_summary.append("Verifying Secretary level authorization...")
            if context.get("user_role") != "Secretary":
                actions_summary.append("Authorization Failed: Role is not Secretary.")
                return JarvisResponse(intent="CHAT", text_response="Unauthorized. The Final Seal can only be applied by an authorized Secretary. Please login with the appropriate credentials.", actions_summary=actions_summary)
            
            actions_summary.append("Applying Final Seal to Government Resolution...")
            
            last_draft = context["last_draft"]
            gr_text = f"Government Resolution\nDepartment: {last_draft.get('department', '')}\nDecisions:\n"
            for dec in last_draft.get('decisions', []):
                if isinstance(dec, dict):
                    gr_text += f"- {dec.get('title', '')}: {dec.get('description', '')}\n"
                
            from rag.qdrant_client import client as q_client
            from rag.embeddings import get_embedding
            import uuid
            
            actions_summary.append("Ingesting into Qdrant policy database...")
            try:
                emb = get_embedding(gr_text)
                q_client.upsert(
                    collection_name="government_resolutions",
                    points=[{
                        "id": str(uuid.uuid4()),
                        "vector": emb,
                        "payload": {
                            "text": gr_text,
                            "gr_no": "NEW-SEALED-" + str(uuid.uuid4())[:8],
                            "department": last_draft.get('department', 'General'),
                        }
                    }]
                )
                actions_summary.append("Successfully ingested.")
            except Exception as e:
                actions_summary.append(f"Ingestion warning: {str(e)}")
                
            return JarvisResponse(
                intent="CHAT", 
                text_response="The Government Resolution has received the Final Secretary Seal and is now officially active in the policy database.", 
                actions_summary=actions_summary,
                context={}
            )
        elif intent == "VALIDATE_CONSTITUTION":
            if not context or context.get("status") != "DRAFT_COMPLETED":
                return JarvisResponse(intent="CHAT", text_response="There is no active draft to validate.", actions_summary=actions_summary)
            
            actions_summary.append("Running Constitutional Validity Check via RAG on Constitution database...")
            from services.legal_service import check_constitutional_validity
            validation_result = check_constitutional_validity(context["last_draft"], request.llm_provider, request.llm_model)
            
            is_valid = validation_result.get("is_valid", False)
            recommendation = validation_result.get("recommendation", "No specific recommendations.")
            analysis = validation_result.get("analysis", "No detailed analysis provided.")
            violations = validation_result.get("violations", [])
            
            status_str = "✅ CONSTITUTIONALLY VALID" if is_valid else "❌ INVALID (Violates Constitution)"
            viol_str = f"**Violations**: {', '.join(violations)}\n\n" if violations else ""
            
            response_text = f"**Constitutional Check Result**: {status_str}\n\n{viol_str}**Analysis**:\n{analysis}\n\n**Recommendation**:\n{recommendation}"
            
            return JarvisResponse(intent="CHAT", text_response=response_text, actions_summary=actions_summary, context=context)

        elif intent == "FORWARD_TO_DEPUTY":
            if not context or context.get("status") != "DRAFT_COMPLETED":
                return JarvisResponse(intent="CHAT", text_response="There is no active draft to forward.", actions_summary=actions_summary)
            
            actions_summary.append("Saving draft to central database...")
            
            from db.database import SessionLocal
            from db.models import GeneratedGR
            import hashlib, json
            
            db = SessionLocal()
            try:
                last_draft = context["last_draft"]
                template_fields = last_draft.get("template_fields", {})
                
                # Mock a hash for the db
                initial_hash = hashlib.sha256(json.dumps(last_draft).encode()).hexdigest()
                
                new_gr = GeneratedGR(
                    gr_number=template_fields.get("gr_number", "NEW"),
                    department=template_fields.get("department", "General"),
                    subject=template_fields.get("subject", "Draft"),
                    date=date.today().strftime('%d %B %Y'),
                    status="PENDING_DS_REVIEW",
                    draft_json=json.dumps(last_draft),
                    current_hash=initial_hash,
                    desk_officer_hash=initial_hash
                )
                db.add(new_gr)
                db.commit()
                actions_summary.append("Draft successfully forwarded to Deputy Secretary's Approval Queue.")
            except Exception as e:
                actions_summary.append(f"Error saving draft: {str(e)}")
            finally:
                db.close()
                
            return JarvisResponse(intent="CHAT", text_response="Success! The draft has been securely forwarded to the Deputy Secretary's Approval Queue.", actions_summary=actions_summary, context={})

        elif intent in ["CHAT", "SEARCH_SUMMARIZE"]:
            actions_summary.append("Processing conversational query...")
            from services.llm_service import jarvis_general_chat
            chat_response = jarvis_general_chat(
                prompt=request.prompt,
                context_text=context.get("uploaded_document_text"),
                history=request.conversation_history,
                provider=request.llm_provider,
                model=request.llm_model
            )
            return JarvisResponse(intent=intent, text_response=chat_response, actions_summary=actions_summary)
            
        else:
            return JarvisResponse(intent=intent, text_response=f"Intent {intent} is not fully supported yet.", actions_summary=actions_summary)
            
    except Exception as e:
        actions_summary.append(f"CRITICAL ERROR: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail={"message": str(e), "actions": actions_summary})

@router.post("/upload")
async def jarvis_upload(file: UploadFile = File(...)):
    """Extracts text from uploaded PDF files for JARVIS multi-modal context."""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
        
    try:
        import fitz  # PyMuPDF
        from io import BytesIO
        
        pdf_bytes = await file.read()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        
        extracted_text = ""
        for page in doc:
            extracted_text += page.get_text() + "\n"
            
        # Clean up text
        extracted_text = " ".join(extracted_text.split())
        
        # If very little text was found, assume it's a scanned PDF and attempt OCR
        if len(extracted_text) < 50:
            print("Low text content detected. Attempting OCR fallback...")
            try:
                from pdf2image import convert_from_bytes
                import pytesseract
                
                images = convert_from_bytes(pdf_bytes)
                ocr_text = ""
                for img in images:
                    ocr_text += pytesseract.image_to_string(img) + "\n"
                
                if len(ocr_text.strip()) > 10:
                    extracted_text = " ".join(ocr_text.split())
            except Exception as ocr_e:
                print(f"OCR Fallback failed (Tesseract may not be installed): {ocr_e}")
                # We just gracefully fallback to returning whatever fitz found (even if empty)
        
        return {"filename": file.filename, "text": extracted_text}
    except Exception as e:
        import traceback
        print(f"PDF Upload Error: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to process PDF: {str(e)}")
