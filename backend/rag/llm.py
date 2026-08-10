import os
import requests
from groq import Groq
from config import settings
from .search import search_pipeline

# Change this to "ollama" if you want to use the local model
PROVIDER = "groq"
groq_client = Groq(api_key=settings.GROQ_API_KEY)

def generate_answer(query: str, top_k: int = 2, history: list = None, language: str = "English"):
    if history is None:
        history = []

    # 1. Retrieve context
    search_response = search_pipeline(query, top_k=top_k)
    
    # Print scores for debugging
    try:
        print(f"--- QUERY: {query} ---")
        for res in search_response.results:
            print(f"GR {res.gr_no} Score: {res.score}")
        print("------------------------")
    except UnicodeEncodeError:
        print("--- QUERY: [Marathi Text] ---")

    # Filter by confidence score threshold (e.g., lower to 0.55 to be safe, adjust as needed)
    filtered_results = [res for res in search_response.results if res.score >= 0.55]

    # 2. Build context string
    context_str = ""
    if not filtered_results:
        context_str = "No specific GRs matched the query. If the user is asking a conversational question, answer it. If they are asking for legal info, state that no GRs were found."
    else:
        for res in filtered_results:
            context_str += f"GR Number {res.gr_no} (Dept: {res.department}):\n{res.text}\n\n"

    # 3. Build system prompt
    system_prompt = f"""You are an expert AI assistant for the Maharashtra Government.
You have access to the following retrieved Government Resolutions (GRs):

{context_str}

Instructions:
1. For legal or policy questions, answer strictly using the provided GR text and cite the GR number.
2. If the user asks a legal/policy question and the answer is not in the GR text, say "I don't have enough information from the available GRs to answer this."
3. If the user asks a conversational question, or asks to summarize the chat/history, you MUST answer it using the chat history provided. Do not blindly say you don't have information if they are just asking for a summary of the chat.
4. Keep the answer professional, conversational, and concise.
"""

    # 4. Construct messages
    messages = [{"role": "system", "content": system_prompt}]
    
    # Add history
    for msg in history:
        messages.append({"role": msg.role, "content": msg.content})
        
    messages.append({"role": "user", "content": query})

    # 5. Call LLM
    try:
        import re
        is_marathi = bool(re.search(r'[\u0900-\u097F]', query))
        
        # ALWAYS translate prompt to english for better model comprehension if it's in Marathi
        if is_marathi:
            from services.llm_service import translate_text
            try:
                translated_prompt = translate_text(query, "English", provider="groq", model=settings.GROQ_MODEL)
                messages[-1]["content"] = translated_prompt
            except Exception as e:
                print(f"Translation error: {e}")
                
        if PROVIDER == "ollama":
            try:
                res = requests.post("http://localhost:11434/api/chat", json={
                    "model": settings.LLM_MODEL or "gemma4:31b",
                    "messages": messages,
                    "stream": False,
                    "options": {"temperature": 0.3, "num_predict": 256, "num_ctx": 2048, "num_thread": 8}
                }, timeout=3000)
                res.raise_for_status()
                answer = res.json()["message"]["content"]
            except requests.exceptions.HTTPError as e:
                error_msg = str(e)
                try:
                    error_msg = res.json().get("error", str(e))
                except:
                    pass
                raise RuntimeError(f"Ollama error: {error_msg}. (Make sure the model is downloaded)")
        else:
            response = groq_client.chat.completions.create(
                messages=messages,
                model=settings.GROQ_MODEL,
                temperature=0.3,
                max_tokens=1024,
            )
            answer = response.choices[0].message.content
            
        # Translate based on the user's explicitly requested language toggle
        if language == "Marathi":
            from services.llm_service import translate_text
            try:
                answer = translate_text(answer, "Marathi", provider="groq", model=settings.GROQ_MODEL)
            except Exception as e:
                print(f"Translation error: {e}")
                
    except Exception as e:
        answer = f"Error generating response: {str(e)}"
    
    # Group sources by GR number to avoid duplicates in the UI
    unique_sources = {}
    for res in filtered_results:
        if res.gr_no not in unique_sources:
            unique_sources[res.gr_no] = {
                "gr_no": res.gr_no,
                "department": res.department,
                "score": res.score,
                "source_file": res.source_file,
                "text": res.text
            }
        else:
            unique_sources[res.gr_no]["text"] += f"\n\n[...]\n\n{res.text}"

    return {
        "answer": answer,
        "sources": list(unique_sources.values())
    }
