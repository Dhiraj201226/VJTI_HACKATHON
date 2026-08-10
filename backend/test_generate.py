import sys
import traceback
from api.routes import generate_draft
from models.schemas import GenerateRequest

try:
    req = GenerateRequest(objective="test", llm_provider="ollama", llm_model="gemma4:31b")
    generate_draft(req)
except Exception as e:
    traceback.print_exc()
