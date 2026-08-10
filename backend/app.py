from config import settings
from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from rag.models import SearchRequest, SearchResponse, ChatRequest, ChatResponse
from rag.search import search_pipeline
from rag.ingest import ingest_pipeline
from rag.qdrant_db import client
from rag.llm import generate_answer
from api.routes import router as api_router
from api.jarvis_routes import router as jarvis_router
from db.database import engine
from db import models

# Create database tables
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.PROJECT_NAME)
app.include_router(api_router, prefix="/api")
app.include_router(jarvis_router, prefix="/api/jarvis")

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174", "http://localhost:5175", "http://127.0.0.1:5173", "http://127.0.0.1:5174", "*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/ingest")
def trigger_ingestion(background_tasks: BackgroundTasks):
    background_tasks.add_task(ingest_pipeline)
    return {"message": "Ingestion started in the background."}


@app.get("/qdrant-status")
def qdrant_status():
    info = client.get_collection(settings.COLLECTION_NAME)
    return {
        "collection": settings.COLLECTION_NAME,
        "points": info.points_count
    }


@app.post("/search", response_model=SearchResponse)
def search_grs(request: SearchRequest):
    return search_pipeline(request.query)


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    return generate_answer(request.query, request.top_k, request.history, request.language)