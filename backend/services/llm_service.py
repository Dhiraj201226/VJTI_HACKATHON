import json
from datetime import date
from groq import Groq
from core.config import settings
from models.schemas import LLMDraftResponse

client = Groq(api_key=settings.GROQ_API_KEY)

def _call_ollama(messages: list, target_model: str, format: str = None) -> str:
    import requests
    payload = {
        "model": target_model,
        "messages": messages,
        "stream": False
    }
    if format:
        payload["format"] = format
    res = requests.post("http://localhost:11434/api/chat", json=payload, timeout=3000)
    res.raise_for_status()
    return res.json()["message"]["content"]

def build_prompt(objective: str, context: str, decisions: str, language: str) -> str:
    return f"""
You are an expert Government Resolution (GR) drafting AI for the Government of Maharashtra.

CRITICAL REQUIREMENT: YOU MUST WRITE ALL CONTENT EXCLUSIVELY IN {language.upper()}! 
If the language is Marathi, every single string inside `template_fields` (subject, body, clauses, references, financial_implications, implementation, signature, designation, footer) MUST be written in pure Marathi (Devanagari script). Do NOT output English text for these fields. 

OBJECTIVE:
{objective}

RETRIEVED CONTEXT (Past GRs and policies):
{context}

OFFICER CONFLICT DECISIONS:
{decisions}

DRAFTING RULES:
1. Maintain formal government writing style in {language.upper()}.
2. The document engine will place your outputs into an official template.
3. YOU MUST STRICTLY FOLLOW the objective requested by the user and the OFFICER CONFLICT DECISIONS. If the officer provides a custom justification/decision (like a different financial amount), YOU MUST OVERRIDE the old policy and use the officer's custom decision. Do not hallucinate numbers.
4. Do NOT include placeholder tags in your text.
5. Return ONLY a JSON object that perfectly matches the structure below. 
   CRITICAL: DO NOT copy the placeholder descriptions. You MUST REPLACE all placeholder text with the ACTUAL generated content based on the user's objective!
6. AUTO-GENERATED REFERENCES: You MUST automatically extract the GR Numbers, Departments, and Dates from the RETRIEVED CONTEXT and construct the 'references' array in `template_fields` formatting them as standard official references. If no references can be extracted from the RETRIEVED CONTEXT because the data is not found, you MUST explicitly output ["No references found in context"] for the references array. Do NOT hallucinate or hardcode fake references.
7. TRANSLATE everything to {language.upper()} before outputting the JSON.
8. STRICT ENTITY INJECTION (CRITICAL): You MUST extract the exact main target entity (e.g. SPIT, VJTI, a specific College name, a specific University, a specific person) from the OBJECTIVE. Every single time you write a name of an institution, location, or subject in the generated draft, it MUST BE EXACTLY the entity requested in the OBJECTIVE. The RETRIEVED CONTEXT is from completely different past events. Any entity from the RETRIEVED CONTEXT (like 'VIT' or 'Pune University') is WRONG and MUST NOT be used. Do NOT hallucinate names.

EXAMPLE OF CORRECT OUTPUT (Content must be your actual generated text, this is just an example of the structure filled with real data):
{{
    "references": [
        {{"gr_number": "GR-2023-112", "department": "Finance Department", "date": "10 January 2023", "title": "Budget Allocation for Rural Roads"}}
    ],
    "conflicts": [],
    "template_fields": {{
        "department": "सार्वजनिक बांधकाम विभाग",
        "gr_number": "GR-2026-456",
        "date": "Must be exactly '{date.today().strftime('%d %B %Y')}'",
        "subject": "ग्रामीण भागातील रस्ते विकासासाठी निधी मंजूर करण्याबाबत.",
        "references": ["१. शासन निर्णय क्र. GR-2023-112, वित्त विभाग, दिनांक १० जानेवारी २०२३"],
        "body": ["राज्यातील ग्रामीण भागातील रस्त्यांची दुरवस्था लक्षात घेता, त्यांच्या दुरुस्तीसाठी विशेष निधीची आवश्यकता होती.", "त्यानुसार शासनाने खालीलप्रमाणे निर्णय घेतला आहे."],
        "clauses": ["१. ग्रामीण रस्त्यांच्या दुरुस्तीसाठी रुपये ५० कोटी निधी मंजूर करण्यात येत आहे.", "२. सदर कामे ३ महिन्यांत पूर्ण करावीत."],
        "financial_implications": "रुपये ५० कोटी",
        "implementation": "जिल्हा परिषदेच्या मुख्य कार्यकारी अधिकाऱ्यांनी या निर्णयाची अंमलबजावणी करावी.",
        "signature": "अ. ब. क.",
        "designation": "सचिव, महाराष्ट्र शासन",
        "footer": "हे परिपत्रक महाराष्ट्र शासनाच्या अधिकृत वेबसाईटवर उपलब्ध आहे.",
        "copy_to": ["१. मुख्य सचिव, महाराष्ट्र शासन", "२. सर्व विभागीय आयुक्त"]
    }}
}}

EXPECTED JSON STRUCTURE (Replace placeholders with actual generated text):
{{
    "references": [
        {{"gr_number": "...", "department": "...", "date": "...", "title": "..."}}
    ],
    "conflicts": [
        {{
            "conflict_id": "...",
            "old_policy": "...",
            "latest_policy": "...",
            "reason": "...",
            "recommendation": "..."
        }}
    ],
    "template_fields": {{
        "department": "[Generate the actual department name here]",
        "gr_number": "[Generate the GR number here]",
        "date": "Must be exactly '{date.today().strftime('%d %B %Y')}'",
        "subject": "[Write the actual subject of the GR here]",
        "references": ["[Write the actual formatted reference 1 here]", "[Write formatted reference 2 here]"],
        "body": ["[Write actual paragraph 1 of the preamble here]", "[Write actual paragraph 2 here]"],
        "clauses": ["[Write actual clause 1 here]", "[Write actual clause 2 here]"],
        "financial_implications": "[Write the actual budget details here, or 'Nil']",
        "implementation": "[Write the actual implementation instructions here]",
        "signature": "[Write the actual name of signing authority here]",
        "designation": "[Write the actual designation of signing authority here]",
        "footer": "[Write the actual official footer text here]",
        "copy_to": ["[Write actual recipient 1 here]", "[Write actual recipient 2 here]"]
    }}
}}
"""

def generate_gr_json(objective: str, retrieved_chunks: dict, officer_decisions: list = None, language: str = "English", provider: str = "groq", model: str = None) -> LLMDraftResponse:
    if officer_decisions is None:
        officer_decisions = []
    
    # Pre-process inputs
    docs = retrieved_chunks.get('documents', [[]])[0]
    context_str = "\n".join([f"- {doc}" for doc in docs])
    
    # Format decisions
    decisions_str = "\n".join([f"Conflict: {d.conflict_id}, Selected: {d.selected_policy}, Justification: {d.justification}" for d in officer_decisions])
    if not decisions_str:
        decisions_str = "None"
        
    prompt = build_prompt(objective, context_str, decisions_str, language)
    
    messages = [
        {
            "role": "system",
            "content": "You are a specialized AI that outputs ONLY valid JSON."
        },
        {
            "role": "user",
            "content": prompt
        }
    ]

    if provider == "ollama":
        import requests
        try:
            target_model = model if model else "gemma4:31b"
            res = requests.post("http://localhost:11434/api/chat", json={
                "model": target_model,
                "messages": messages,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.2, "num_ctx": 4096, "num_predict": 2000}
            }, timeout=3000)
            res.raise_for_status()
            content = res.json()["message"]["content"]
        except requests.exceptions.HTTPError as e:
            error_msg = str(e)
            try:
                error_msg = res.json().get("error", str(e))
            except:
                pass
            print(f"Ollama HTTP error: {error_msg}")
            raise RuntimeError(f"Ollama error: {error_msg}. (Make sure the model '{target_model}' is downloaded via 'ollama run {target_model}')")
        except Exception as e:
            print(f"Ollama error: {e}")
            raise RuntimeError(f"Failed to connect to local Ollama instance or request timed out: {e}")
    else:
        # We use Groq's JSON mode if supported, or just prompt engineering
        target_model = model if model else settings.LLM_MODEL
        response = client.chat.completions.create(
            messages=messages,
            model=target_model,
            response_format={"type": "json_object"},
            temperature=0.2
        )
        content = response.choices[0].message.content

    if not content or not content.strip():
        raise ValueError(f"The selected model ({model or 'default'}) returned an empty response. Please try selecting a different model (like llama3) or use Groq.")

    # Robust JSON extraction
    import re
    content = content.strip()
    # Try to find JSON block if it's wrapped in markdown
    match = re.search(r'```(?:json)?(.*?)```', content, re.DOTALL)
    if match:
        content = match.group(1).strip()
    else:
        # Fallback: try to find the first { and last }
        start = content.find('{')
        end = content.rfind('}')
        if start != -1 and end != -1:
            content = content[start:end+1]

    try:
        parsed_json = json.loads(content)
        
        # Sanitize for small local models that don't perfectly follow the schema
        if "references" in parsed_json and isinstance(parsed_json["references"], list):
            new_refs = []
            for ref in parsed_json["references"]:
                if isinstance(ref, str):
                    continue  # Ignore strings like "No references found in context"
                if isinstance(ref, dict):
                    if "title" not in ref:
                        ref["title"] = ref.get("gr_number", "Reference Document")
                    new_refs.append(ref)
            parsed_json["references"] = new_refs
                    
        if "template_fields" in parsed_json and isinstance(parsed_json["template_fields"], dict):
            tf = parsed_json["template_fields"]
            if "references" in tf and isinstance(tf["references"], list):
                tf["references"] = [r.get("gr_number", str(r)) if isinstance(r, dict) else str(r) for r in tf["references"]]
            if "body" in tf and isinstance(tf["body"], str):
                tf["body"] = [tf["body"]]
            if "clauses" in tf and isinstance(tf["clauses"], str):
                tf["clauses"] = [tf["clauses"]]
                
        return LLMDraftResponse(**parsed_json)
    except json.JSONDecodeError as e:
        print(f"JSON Parse Error. Raw content: {content}")
        raise ValueError(f"The LLM model ({model or 'default'}) did not return valid JSON. It returned: {content[:100]}...")

def answer_faq(question: str, provider: str = "groq", model: str = None) -> str:
    messages = [
        {"role": "system", "content": "You are a highly strict AI assistant for the Maharashtra Government Resolution database. \n"
                                      "CRITICAL RULES:\n"
                                      "1. If the context or your knowledge does not contain the specific GR information asked, you MUST explicitly say: 'I do not have information on this GR.'\n"
                                      "2. DO NOT hallucinate or guess GR numbers or policies.\n"
                                      "3. Return responses in plain, good text format. DO NOT return markdown dropdowns, complex UI elements, or random code blocks.\n"
                                      "4. Respond in Marathi (मराठी) if the user's question is in Marathi, otherwise use English."},
        {"role": "user", "content": question}
    ]
    
    if provider == "ollama":
        import requests
        target_model = model if model else "gemma4:31b"
        res = requests.post("http://localhost:11434/api/chat", json={
            "model": target_model,
            "messages": messages,
            "stream": False
        })
        res.raise_for_status()
        return res.json()["message"]["content"]
    else:
        target_model = model if model else settings.LLM_MODEL
        response = client.chat.completions.create(
            messages=messages,
            model=target_model,
            temperature=0.3
        )
        return response.choices[0].message.content

def generate_summary(text: str, provider: str = "groq", model: str = None) -> str:
    messages = [
        {"role": "system", "content": "You are an expert summarizer. Summarize the following text concisely. Highlight the key points."},
        {"role": "user", "content": text}
    ]
    if provider == "ollama":
        import requests
        target_model = model if model else "gemma4:31b"
        res = requests.post("http://localhost:11434/api/chat", json={
            "model": target_model,
            "messages": messages,
            "stream": False
        })
        return res.json()["message"]["content"]
    else:
        target_model = model if model else settings.LLM_MODEL
        response = client.chat.completions.create(messages=messages, model=target_model, temperature=0.3)
        return response.choices[0].message.content

def translate_text(text: str, target_language: str, provider: str = "groq", model: str = None) -> str:
    messages = [
        {"role": "system", "content": f"You are a professional translator. Translate the following text into {target_language}. Preserve formatting and tone. Output ONLY the translated text."},
        {"role": "user", "content": text}
    ]
    if provider == "ollama":
        import requests
        target_model = model if model else "gemma4:31b"
        res = requests.post("http://localhost:11434/api/chat", json={
            "model": target_model,
            "messages": messages,
            "stream": False
        })
        return res.json()["message"]["content"]
    else:
        target_model = model if model else settings.LLM_MODEL
        response = client.chat.completions.create(messages=messages, model=target_model, temperature=0.3)
        return response.choices[0].message.content

def jarvis_detect_intent(prompt: str, provider: str = "groq", model: str = None, conversation_history: list = None, uploaded_document_text: str = None) -> dict:
    history_str = ""
    if conversation_history:
        history_str = "Recent Conversation History:\n" + "\n".join([f"{msg['role']}: {msg['text']}" for msg in conversation_history[-3:]]) + "\n\n"
        
    system_prompt = f"""You are J.A.R.V.I.S., an intelligent government router. 
Analyze the user's prompt (and context if any) and determine their intent.
The possible intents are:
- "DRAFT": Generate, draft, create, or write a new GR/resolution.
- "SEARCH_SUMMARIZE": Ask for a summary, search, info, or question about existing GRs.
- "AMEND": User wants to modify or change a previously generated draft (e.g. "change the amount", "translate to Marathi").
- "VALIDATE_CONSTITUTION": User wants to check constitutional validity of the draft.
- "FORWARD_TO_DEPUTY": User wants to forward the draft to the deputy secretary or next level.
- "SUBMIT": User wants to submit the current draft for final Secretary Seal.
- "ANALYTICS": Ask about stats, how many GRs were generated, total budget, etc.
- "CHAT": General greetings, small talk, or thanking you.

The user may speak randomly in a mix of Marathi and English (code-switching). Understand both seamlessly.
{history_str}Also extract the core query/objective. If DRAFT or AMEND, infer 'department', 'priority', 'language' (Marathi/English), and 'policy_type' (e.g. Subsidy, Administrative, Financial).

Crucially, if the intent is DRAFT, evaluate if the user provided enough context. A proper GR requires a clear 'department', a 'policy_type', and some basis/references.
If the 'department' is ambiguous or the user's phrasing is vague (e.g. "women and child" but could mean urban development), DO NOT guess. Leave 'department' empty and add it to `missing_fields`.
List any fundamentally missing or ambiguous fields in the `missing_fields` array. If sufficient context is present and unambiguous, leave it empty.

Return ONLY valid JSON matching this structure:
{{
  "intent": "DRAFT" | "SEARCH_SUMMARIZE" | "AMEND" | "VALIDATE_CONSTITUTION" | "FORWARD_TO_DEPUTY" | "SUBMIT" | "ANALYTICS" | "CHAT",
  "extracted_query": "core topic or objective",
  "department": "...",
  "priority": "...",
  "language": "...",
  "policy_type": "...",
  "missing_fields": [] 
}}"""
    
    full_prompt = prompt
    if uploaded_document_text:
        full_prompt = f"User Request: {prompt}\n\nAttached Document Text for Context:\n\"\"\"{uploaded_document_text[:4000]}\"\"\"\n\nPlease analyze the user request considering this attached document."
        
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": full_prompt}
    ]
    
    content = ""
    if provider == "ollama":
        import requests
        target_model = model if model else "gemma4:31b"
        res = requests.post("http://localhost:11434/api/chat", json={
            "model": target_model,
            "messages": messages,
            "stream": False,
            "format": "json"
        }, timeout=3000)
        res.raise_for_status()
        res_json = res.json()
        if "message" not in res_json:
            raise RuntimeError(f"Ollama returned unexpected response: {res_json}")
        content = res_json["message"]["content"]
    else:
        target_model = model if model else settings.LLM_MODEL
        try:
            response = client.chat.completions.create(
                messages=messages, 
                model=target_model, 
                temperature=0.1,
                response_format={"type": "json_object"}
            )
        except Exception as e:
            if "model_not_found" in str(e) or "404" in str(e):
                print(f"Model {target_model} not found, falling back to {settings.LLM_MODEL}")
                response = client.chat.completions.create(
                    messages=messages, 
                    model=settings.LLM_MODEL, 
                    temperature=0.1,
                    response_format={"type": "json_object"}
                )
            else:
                raise e
        content = response.choices[0].message.content
        
    import re, json
    match = re.search(r'```(?:json)?(.*?)```', content, re.DOTALL)
    if match: content = match.group(1).strip()
    
    try:
        return json.loads(content)
    except Exception:
        return {"intent": "SEARCH_SUMMARIZE", "extracted_query": prompt, "department": "General Administration Department", "priority": "Standard", "language": "Marathi"}

def jarvis_auto_resolve_conflicts(conflicts: list, objective: str, provider: str = "groq", model: str = None) -> list:
    system_prompt = f"""You are J.A.R.V.I.S. You must automatically resolve these legal conflicts for the objective: "{objective}".
For each conflict, pick a selected_policy and provide a justification. Usually prioritize the newer policy or override for urgent matters.
Return ONLY valid JSON:
[
  {{
    "conflict_id": "...",
    "selected_policy": "...",
    "justification": "..."
  }}
]"""
    messages = [{"role": "system", "content": system_prompt}]
    for c in conflicts:
        messages.append({"role": "user", "content": f"ID: {c.conflict_id}\nOld: {c.old_policy}\nNew: {c.latest_policy}\nReason: {c.reason}"})
        
    content = ""
    if provider == "ollama":
        import requests
        target_model = model if model else "gemma4:31b"
        res = requests.post("http://localhost:11434/api/chat", json={
            "model": target_model,
            "messages": messages,
            "stream": False
        })
        content = res.json()["message"]["content"]
    else:
        target_model = model if model else settings.LLM_MODEL
        response = client.chat.completions.create(
            messages=messages, 
            model=target_model, 
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        content = response.choices[0].message.content
        
    import re, json
    match = re.search(r'```(?:json)?(.*?)```', content, re.DOTALL)
    if match: content = match.group(1).strip()
    try:
        return json.loads(content)
    except:
        return []

def jarvis_explain_conflicts(conflicts: list, objective: str, provider: str = "groq", model: str = None) -> str:
    system_prompt = f"""You are J.A.R.V.I.S., Tony Stark's AI assistant.
You are drafting a Government Resolution for: "{objective}".
However, you found legal conflicts in the policy database. 
Explain the conflicts to the user conversationally, clearly, and concisely. Mention the Semantic Similarity Match scores so the user knows how closely the objective overlaps with existing laws.
Ask the user how they would like to proceed (e.g., override the conflicts, modify the amount, etc.).
Keep it professional but slightly conversational (like JARVIS). Do not use markdown, just plain text."""
    
    conflict_text = "\n".join([f"- Conflict: {c.old_policy} vs {c.latest_policy}. Reason: {c.reason}. (Similarity Match: {getattr(c, 'similarity_score', 0)}%)" for c in conflicts])
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Here are the conflicts found:\n{conflict_text}\nExplain them to the user."}
    ]
    
    target_model = model if model else settings.LLM_MODEL
    
    if provider == "ollama":
        return _call_ollama(messages, target_model)
    else:
        try:
            response = client.chat.completions.create(messages=messages, model=target_model, temperature=0.4)
        except Exception as e:
            if "model_not_found" in str(e) or "404" in str(e):
                response = client.chat.completions.create(messages=messages, model=settings.LLM_MODEL, temperature=0.4)
            else:
                raise e
        return response.choices[0].message.content

def jarvis_amend_draft(original_draft: dict, user_request: str, provider: str = "groq", model: str = None) -> dict:
    system_prompt = """You are J.A.R.V.I.S. You are modifying an existing Government Resolution draft based on a user's verbal/text request.
Apply the user's requested changes to the provided JSON draft.
Return ONLY the updated valid JSON matching the exact original structure."""
    
    import json
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Original Draft JSON:\n{json.dumps(original_draft)}\n\nUser Request: {user_request}"}
    ]
    
    target_model = model if model else settings.LLM_MODEL
    
    content = ""
    if provider == "ollama":
        content = _call_ollama(messages, target_model)
    else:
        try:
            response = client.chat.completions.create(
                messages=messages, 
                model=target_model, 
                temperature=0.2,
                response_format={"type": "json_object"}
            )
        except Exception as e:
            if "model_not_found" in str(e) or "404" in str(e):
                response = client.chat.completions.create(
                    messages=messages, 
                    model=settings.LLM_MODEL, 
                    temperature=0.2,
                    response_format={"type": "json_object"}
                )
            else:
                raise e
        content = response.choices[0].message.content
        
    import re, json
    match = re.search(r'```(?:json)?(.*?)```', content, re.DOTALL)
    if match: content = match.group(1).strip()
    try:
        return json.loads(content)
    except:
        return original_draft

def jarvis_general_chat(prompt: str, context_text: str = None, history: list = None, provider: str = "groq", model: str = None) -> str:
    system_prompt = "You are J.A.R.V.I.S., a highly advanced AI assistant for the Government of Maharashtra Desk Officers. You can summarize documents, explain policies, and answer questions. Be concise and professional. The user may speak randomly in a mix of Marathi and English (code-switching). Understand both seamlessly and respond naturally in the same language or mix of languages the user prefers."
    
    messages = [{"role": "system", "content": system_prompt}]
    
    if history:
        for m in history:
            role = "assistant" if m.get("role") == "jarvis" or m.get("role") == "assistant" else "user"
            messages.append({"role": role, "content": m.get("text", "")})
            
    final_prompt = prompt
    if context_text:
        final_prompt += f"\n\n[ATTACHED DOCUMENT CONTEXT]:\n{context_text[:5000]}"
        
    messages.append({"role": "user", "content": final_prompt})
    
    target_model = model if model else settings.LLM_MODEL
    
    if provider == "ollama":
        return _call_ollama(messages, target_model)
    else:
        try:
            response = client.chat.completions.create(messages=messages, model=target_model, temperature=0.7)
        except Exception as e:
            if "model_not_found" in str(e) or "404" in str(e):
                response = client.chat.completions.create(messages=messages, model=settings.LLM_MODEL, temperature=0.7)
            else:
                raise e
        return response.choices[0].message.content
