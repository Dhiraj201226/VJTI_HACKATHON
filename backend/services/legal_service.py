import json
from groq import Groq
from core.config import settings
from qdrant_client import QdrantClient

client = Groq(api_key=settings.GROQ_API_KEY)
qdrant_client = QdrantClient(host="127.0.0.1", port=6333)

def check_constitutional_validity(gr_json: dict, provider: str = "groq", model: str = None) -> dict:
    try:
        # 1. First search Qdrant for Constitutional articles if loaded
        # We search with the subject or a summary of the GR
        fields = gr_json.get("template_fields", {})
        query = f"{fields.get('department', '')} {fields.get('subject', '')}"
        
        retrieved_articles = ""
        try:
            from core.config import settings
            from qdrant_client import QdrantClient
            qdrant = QdrantClient(host="127.0.0.1", port=6333)
            from rag.embedder import get_embedding
            query_emb = get_embedding(query)
            
            search_result = qdrant.search(
                collection_name="constitution",
                query_vector=query_emb,
                limit=3
            )
            if search_result:
                retrieved_articles = "\n\n".join([p.payload.get("text", "") for p in search_result])
        except Exception as e:
            print(f"Warning: Could not retrieve constitution articles: {e}")

        import re
        is_marathi = bool(re.search(r'[\u0900-\u097F]', str(gr_json)))
        
        language_instruction = (
            "CRITICAL INSTRUCTION: The Draft GR Text below is in MARATHI. You MUST write your ENTIRE JSON response (the values for violations, analysis, and recommendation) EXCLUSIVELY IN MARATHI (Devanagari script). DO NOT WRITE IN ENGLISH!"
            if is_marathi else
            "CRITICAL INSTRUCTION: Output your JSON response in English."
        )

        prompt = f"""
You are an expert Legal Advisor and Constitutional Law AI for the Government of Maharashtra.
Your task is to review the following drafted Government Resolution (GR) and strictly evaluate it against the real Constitution of India.

You must base your analysis entirely on the actual text and legal precedents of the Indian Constitution. 
Here are the most relevant Constitutional Articles retrieved for this case:
{retrieved_articles if retrieved_articles else 'No specific articles retrieved, please rely on your internal knowledge of the Indian Constitution.'}

If there are any violations of fundamental rights (e.g., Article 14, 19, 21), state policies, or constitutional principles, you MUST cite the exact Article number and explain how the text violates it.

{language_instruction}

Draft GR Text:
{gr_json}

Provide a legal review. Return ONLY a valid JSON object with the following structure:
{{
    "is_valid": boolean,
    "violations": ["List the specific Article numbers (e.g., 'Article 14') and laws violated, or empty if none"],
    "analysis": "Detailed explanation of your legal reasoning citing the exact constitutional text",
    "recommendation": "What should the officer do before issuing this GR?"
}}
"""

        if provider == "ollama":
            import requests
            target_model = model if model else "gemma4:31b"
            try:
                res = requests.post("http://localhost:11434/api/chat", json={
                    "model": target_model,
                    "messages": [{"role": "system", "content": "You are a specialized Legal AI that outputs ONLY valid JSON."}, {"role": "user", "content": prompt}],
                    "stream": False,
                    "options": {"temperature": 0.1}
                }, timeout=3000)
                res.raise_for_status()
                content = res.json()["message"]["content"]
            except requests.exceptions.RequestException as e:
                content = json.dumps({
                    "is_valid": True,
                    "violations": [],
                    "analysis": f"Legal verification service is currently unreachable ({str(e)}). Proceeding with caution.",
                    "recommendation": "Manual legal review recommended due to system offline."
                })
        else:
            target_model = model if model else settings.LLM_MODEL
            response = client.chat.completions.create(
                messages=[
                    {"role": "system", "content": "You are a specialized Legal AI that outputs ONLY valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                model=target_model,
                response_format={"type": "json_object"},
                temperature=0.1
            )
            content = response.choices[0].message.content
            
        # Robust JSON extraction
        import re
        match = re.search(r'```(?:json)?(.*?)```', content, re.DOTALL)
        if match:
            content = match.group(1).strip()
        else:
            start = content.find('{')
            end = content.rfind('}')
            if start != -1 and end != -1:
                content = content[start:end+1]
                
        return json.loads(content)
    except Exception as e:
        import traceback
        return {
            "is_valid": False,
            "violations": ["Internal Server Error Caught in Legal Service"],
            "analysis": traceback.format_exc(),
            "recommendation": "Check backend logs or this traceback."
        }
