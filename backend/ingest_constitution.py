import fitz
import uuid
import sys
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, VectorParams, Distance
from rag.embedder import get_embedding

print("Connecting to Qdrant...")
qdrant = QdrantClient('127.0.0.1', port=6333)

print("Reading PDF...")
doc = fitz.open('../mahGRs/constitution_both.pdf')
text = ""
for page in doc:
    text += page.get_text()

print(f"Extracted {len(text)} characters.")
chunk_size = 1000
overlap = 200
step = chunk_size - overlap
chunks = [text[i:i+chunk_size] for i in range(0, len(text), step)]
total_chunks = len(chunks)

collection_name = 'constitution'
try:
    collection_info = qdrant.get_collection(collection_name)
    existing_points = collection_info.points_count
    print(f"Found existing collection with {existing_points} chunks. Resuming from here...")
except Exception:
    print(f"Creating new collection {collection_name}...")
    existing_points = 0
    qdrant.recreate_collection(
        collection_name=collection_name, 
        vectors_config=VectorParams(size=1024, distance=Distance.COSINE)
    )

print("Starting embedding process...")
batch_size = 20
points = []

# Skip chunks that were already successfully ingested
chunks_to_process = chunks[existing_points:]

for i, chunk in enumerate(chunks_to_process):
    actual_index = existing_points + i
    vector = get_embedding(chunk)
    point = PointStruct(
        id=str(uuid.uuid4()), 
        vector=vector, 
        payload={'text': chunk, 'source': 'constitution_both.pdf'}
    )
    points.append(point)
    
    if len(points) >= batch_size or actual_index == total_chunks - 1:
        qdrant.upload_points(collection_name='constitution', points=points)
        points = []
    
    percentage = ((actual_index + 1) / total_chunks) * 100
    print(f"Progress: {percentage:.2f}% ({actual_index + 1}/{total_chunks} chunks embedded)", flush=True)

print("Embedding complete!")
