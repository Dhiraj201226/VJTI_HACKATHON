import uuid
from typing import List, Dict, Any
from models.schemas import Conflict
from core.config import settings
from groq import Groq
import json

client = Groq(api_key=settings.GROQ_API_KEY)

def detect_conflicts(retrieved_chunks: Dict[str, Any], objective: str, provider: str = "groq", model: str = None) -> List[Conflict]:
    """
    Analyzes retrieved chunks for actual semantic conflicts against the user's objective using LLM reasoning.
    Finds overlapping or contradictory policies from the Qdrant DB.
    """
    docs = retrieved_chunks.get('documents', [[]])[0]
    
    if not docs:
        return []
        
    context_str = "\n---\n".join(docs)
    
    prompt = f"""
    You are an AI assisting the Maharashtra Government.
    Review the following retrieved policies/GRs for any contradictions, overlaps, or conflicts against the user's PROPOSED NEW DRAFT OBJECTIVE.
    
    CRITICAL INSTRUCTION:
    1. DO NOT perform any legal or constitutional checks. Focus EXCLUSIVELY on administrative policy conflicts or financial overlaps.
    2. STRICT ENTITY AND TOPIC MATCHING (CRITICAL): If the Proposed New Draft Objective is about a completely different institution, project, or topic than the Retrieved Existing Policies, there is NO CONFLICT. For example, converting 'SPIT' or 'COEP' to a university has NOTHING to do with 'VIT' purchasing organic waste convertors, or Electoral Literacy Boards under SVEEP. In such cases, you MUST return an empty list `[]`.
    3. Do NOT hallucinate conflicts between unrelated topics just because they were retrieved.
    4. IF YOU ARE UNSURE, OR IF THE TOPICS ARE ONLY LOOSELY RELATED, ASSUME NO CONFLICT AND RETURN AN EMPTY LIST `[]`.
    5. A CONFLICT ONLY EXISTS IF BOTH THE PROPOSED OBJECTIVE AND THE EXISTING POLICY REFER TO THE EXACT SAME SUBJECT OR INSTITUTION, AND THEIR DIRECTIONS EXPLICITLY CONTRADICT.
    
    Proposed New Draft Objective:
    {objective}
    
    Retrieved Existing Policies (Context):
    {context_str}
    
    If the proposed objective administratively contradicts or overrides the existing policies, return a JSON list of them.
    If no administrative policy conflicts, return an empty conflicts list.
    
    Output exactly in this JSON format:
    {{
      "conflicts": [
        {{
          "conflict_id": "unique string id",
          "old_policy": "Description of policy A",
          "latest_policy": "Description of policy B",
          "reason": "Why they administratively conflict (no legal reasoning)",
          "recommendation": "How the officer should resolve this"
        }}
      ]
    }}
    """
    
    messages = [
        {"role": "system", "content": "You output JSON only."},
        {"role": "user", "content": prompt}
    ]
    
    try:
        if provider == "ollama":
            import requests
            target_model = model if model else "gemma4:31b"
            res = requests.post("http://localhost:11434/api/chat", json={
                "model": target_model,
                "messages": messages,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.1, "num_ctx": 4096}
            }, timeout=3000)
            res.raise_for_status()
            content = res.json()["message"]["content"]
        else:
            target_model = model if model else settings.LLM_MODEL
            response = client.chat.completions.create(
                messages=messages,
                model=target_model,
                response_format={"type": "json_object"},
                temperature=0.1
            )
            content = response.choices[0].message.content
            
        if not content or not content.strip():
            print(f"Conflict detection error: The selected model ({model or 'default'}) returned an empty response.")
            return []

        # Robust JSON extraction
        import re
        content = content.strip()
        match = re.search(r'```(?:json)?(.*?)```', content, re.DOTALL)
        if match:
            content = match.group(1).strip()
        else:
            start = content.find('{')
            end = content.rfind('}')
            if start != -1 and end != -1:
                content = content[start:end+1]
            
        try:
            data = json.loads(content)
            conflicts = data if isinstance(data, list) else data.get("conflicts", [])
            
            # Fallback score if embedding fails
            scores_list = retrieved_chunks.get("scores", [[]])[0]
            max_score = max(scores_list) if scores_list else 0.0
            fallback_score = int(max_score * 100)
            
            conflicts_obj = [Conflict(**c) for c in conflicts]
            
            try:
                from rag.embedder import get_embedding
                for c in conflicts_obj:
                    emb1 = get_embedding(c.old_policy)
                    emb2 = get_embedding(c.latest_policy)
                    
                    # Compute pure cosine similarity
                    dot = sum(a * b for a, b in zip(emb1, emb2))
                    norm1 = sum(a * a for a in emb1) ** 0.5
                    norm2 = sum(b * b for b in emb2) ** 0.5
                    
                    if norm1 > 0 and norm2 > 0:
                        sim = dot / (norm1 * norm2)
                        c.similarity_score = int(abs(sim) * 100)
                    else:
                        c.similarity_score = fallback_score
            except Exception as embed_err:
                print(f"Embedding failed for conflict score: {embed_err}")
                for c in conflicts_obj:
                    c.similarity_score = fallback_score
                    
            # Filter out low-similarity conflicts (Threshold: 50%)
            filtered_conflicts = [c for c in conflicts_obj if c.similarity_score >= 50]
            
            return filtered_conflicts
        except Exception as e:
            print(f"Conflict detection error: {e}. Raw content: {content[:100]}")
            return []
            
    except Exception as e:
        print(f"Conflict detection error: {e}")
        return []
