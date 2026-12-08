
import os

from pathlib import Path

import chromadb

from dotenv import load_dotenv
from google import genai
from google.genai import types


# ==========================================
# 1. CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[2]

load_dotenv(BASE_DIR / ".env")

CHROMA_DIR = BASE_DIR / "data" / "chroma_db"

EMBEDDING_MODEL = "gemini-embedding-001"

OUTPUT_DIMENSIONALITY = 768

COLLECTION_NAME = "optisigns_knowledge"

TOP_K = 5


# ==========================================
# 2. GEMINI RETRIEVAL SERVICE
# ==========================================

class GeminiRetrievalService:

    def __init__(self):

        # Get Gemini API Key
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY not found in .env"
            )

        # Initialize Gemini client
        self.client = genai.Client(
            api_key=api_key
        )

        # Initialize ChromaDB
        self.chroma_client = chromadb.PersistentClient(
            path=str(CHROMA_DIR)
        )

        # Get existing collection
        self.collection = (
            self.chroma_client.get_collection(
                name=COLLECTION_NAME
            )
        )

        print("Gemini Retrieval initialized!")
        print("Total vectors:", self.collection.count())


    # ======================================
    # 3. GENERATE QUESTION EMBEDDING
    # ======================================

    def generate_query_embedding(self, question: str):

        response = self.client.models.embed_content(

            model=EMBEDDING_MODEL,

            contents=question,

            config=types.EmbedContentConfig(

                task_type="RETRIEVAL_QUERY",

                output_dimensionality=OUTPUT_DIMENSIONALITY

            )

        )

        if not response.embeddings:
            raise RuntimeError(
                "Gemini did not return query embedding"
            )

        return response.embeddings[0].values


    # ======================================
    # 4. SEARCH RELEVANT DOCUMENTS
    # ======================================

    def search(self, question: str, top_k: int = TOP_K):

        if not question or not question.strip():
            raise ValueError(
                "Question cannot be empty"
            )

        print("\nGenerating question embedding...")

        query_embedding = self.generate_query_embedding(
            question
        )

        print("Searching ChromaDB...")

        results = self.collection.query(

            query_embeddings=[query_embedding],

            n_results=min(
                top_k,
                self.collection.count()
            ),

            include=[
                "documents",
                "metadatas",
                "distances"
            ]

        )

        documents = results["documents"][0]

        metadatas = results["metadatas"][0]

        distances = results["distances"][0]

        retrieved_documents = []

        for document, metadata, distance in zip(
            documents,
            metadatas,
            distances
        ):

            retrieved_documents.append({

                "content": document,

                "source": metadata.get("source", "Unknown"),

                "title": metadata.get("title", "Unknown"),

                "chunk_index": metadata.get("chunk_index", -1),

                "distance": distance

            })

        return retrieved_documents


# ==========================================
# 5. APPLICATION ENTRY POINT
# ==========================================

if __name__ == "__main__":

    service = GeminiRetrievalService()

    question = "How can I restore deleted content?"

    results = service.search(question)

    print("\n========== RETRIEVAL RESULTS ==========")

    for index, item in enumerate(results, start=1):

        print(f"\n--- Result {index} ---")

        print("Source:", item["source"])

        print("Chunk:", item["chunk_index"])

        print("Distance:", item["distance"])

        print("\nContent:")

        print(item["content"])

    print("\nTotal results:", len(results))
