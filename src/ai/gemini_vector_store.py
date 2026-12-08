import os
import re
import time

from pathlib import Path

import chromadb

from dotenv import load_dotenv
from google import genai
from google.genai import types


# ==========================================
# 1. CONFIGURATION
# ==========================================

# Project root directory
BASE_DIR = Path(__file__).resolve().parents[2]

# Load environment variables
load_dotenv(BASE_DIR / ".env")

# Markdown source directory
MARKDOWN_DIR = BASE_DIR / "data" / "markdown"

# ChromaDB persistent storage
CHROMA_DIR = BASE_DIR / "data" / "chroma_db"

# Gemini embedding model
EMBEDDING_MODEL = "gemini-embedding-001"

# Vector dimensions
OUTPUT_DIMENSIONALITY = 768

# Chunk configuration
CHUNK_SIZE = 3000
CHUNK_OVERLAP = 300

# Process all files
MAX_FILES = None

# Embedding batch configuration
BATCH_SIZE = 2
BATCH_DELAY = 15

# Retry configuration
MAX_RETRIES = 5
INITIAL_RETRY_DELAY = 20


# ==========================================
# 2. GEMINI VECTOR STORE MANAGER
# ==========================================

class GeminiVectorStoreManager:

    def __init__(self):

        # Get Gemini API key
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

        # Create or reuse collection
        self.collection = (
            self.chroma_client
            .get_or_create_collection(
                name="optisigns_knowledge",
                metadata={
                    "hnsw:space": "cosine"
                }
            )
        )

        print("Gemini Vector Store initialized!")
        print("Collection:", self.collection.name)
        print("Existing vectors:", self.collection.count())


    # ======================================
    # 3. LOAD MARKDOWN FILES
    # ======================================

    def load_markdown_files(self):

        files = sorted(
            MARKDOWN_DIR.glob("*.md")
        )

        if not files:
            raise ValueError(
                f"No Markdown files found in {MARKDOWN_DIR}"
            )

        if MAX_FILES is not None:
            files = files[:MAX_FILES]

        print(f"Markdown files found: {len(files)}")

        return files


    # ======================================
    # 4. SPLIT TEXT INTO CHUNKS
    # ======================================

    def split_text(
        self,
        text: str,
        chunk_size: int = CHUNK_SIZE,
        overlap: int = CHUNK_OVERLAP
    ):

        # Normalize text
        text = text.replace("\r\n", "\n").strip()

        # Split by paragraphs
        paragraphs = [
            p.strip()
            for p in re.split(r"\n\s*\n", text)
            if p.strip()
        ]

        chunks = []
        current_chunk = ""

        for paragraph in paragraphs:

            # Handle paragraphs larger than chunk_size
            if len(paragraph) > chunk_size:

                if current_chunk:
                    chunks.append(current_chunk)
                    current_chunk = ""

                start = 0
                step = max(1, chunk_size - overlap)

                while start < len(paragraph):

                    end = start + chunk_size

                    piece = paragraph[start:end]

                    chunks.append(piece)

                    start += step

                continue

            # Add paragraph to current chunk
            candidate = (
                current_chunk + "\n\n" + paragraph
                if current_chunk
                else paragraph
            )

            if len(candidate) > chunk_size:

                if current_chunk:
                    chunks.append(current_chunk)

                # Keep previous context
                previous_context = (
                    current_chunk[-overlap:]
                    if overlap > 0 and current_chunk
                    else ""
                )

                current_chunk = (
                    previous_context + "\n\n" + paragraph
                    if previous_context
                    else paragraph
                )

            else:

                current_chunk = candidate

        if current_chunk:
            chunks.append(current_chunk)

        return chunks


    # ======================================
    # 5. GENERATE GEMINI EMBEDDINGS
    # ======================================

    def generate_embeddings(self, texts: list[str]):

        wait_seconds = INITIAL_RETRY_DELAY

        for attempt in range(MAX_RETRIES):

            try:

                print(
                    f"Generating embeddings for {len(texts)} chunks..."
                )

                response = self.client.models.embed_content(
                    model=EMBEDDING_MODEL,
                    contents=texts,
                    config=types.EmbedContentConfig(
                        task_type="RETRIEVAL_DOCUMENT",
                        output_dimensionality=OUTPUT_DIMENSIONALITY
                    )
                )

                embeddings = response.embeddings

                if (
                    not embeddings
                    or len(embeddings) != len(texts)
                ):
                    raise RuntimeError(
                        "Unexpected number of embeddings"
                    )

                return [
                    embedding.values
                    for embedding in embeddings
                ]

            except Exception as error:

                error_message = str(error)

                is_rate_limit = (
                    "429" in error_message
                    or "RESOURCE_EXHAUSTED" in error_message
                )

                # Do not retry other errors
                if not is_rate_limit:
                    raise

                # Stop after maximum retries
                if attempt == MAX_RETRIES - 1:
                    raise

                print("\nRate limit reached!")
                print(
                    f"Waiting {wait_seconds} seconds..."
                )

                time.sleep(wait_seconds)

                wait_seconds *= 2

        raise RuntimeError(
            "Embedding failed after retries"
        )


    # ======================================
    # 6. SAVE VECTORS TO CHROMADB
    # ======================================

    def save_to_chromadb(
        self,
        ids,
        documents,
        embeddings,
        metadatas
    ):

        self.collection.upsert(

            ids=ids,

            documents=documents,

            embeddings=embeddings,

            metadatas=metadatas

        )

        print(
            f"Saved {len(ids)} chunks to ChromaDB"
        )


    # ======================================
    # 7. PROCESS MARKDOWN FILES
    # ======================================

    def process_files(self):

        files = self.load_markdown_files()

        total_chunks = 0
        skipped_chunks = 0
        total_files = 0

        for file_path in files:

            print("\n" + "=" * 50)

            print(
                f"Processing: {file_path.name}"
            )

            # Read Markdown content
            content = file_path.read_text(
                encoding="utf-8"
            )

            # Split into chunks
            chunks = self.split_text(content)

            print(
                f"Total chunks: {len(chunks)}"
            )

            total_files += 1

            # Process chunks in batches
            for start in range(
                0,
                len(chunks),
                BATCH_SIZE
            ):

                batch = chunks[
                    start:start + BATCH_SIZE
                ]

                # Create stable IDs
                ids = [
                    f"{file_path.stem}-chunk-{start + i}"
                    for i in range(len(batch))
                ]

                # Check existing chunks in ChromaDB
                existing = self.collection.get(
                    ids=ids
                )

                existing_ids = set(
                    existing["ids"]
                )

                # Keep only chunks that have not been saved
                new_items = [
                    (chunk_id, chunk)
                    for chunk_id, chunk in zip(ids, batch)
                    if chunk_id not in existing_ids
                ]

                # Skip already processed chunks
                if not new_items:

                    print(
                        f"Chunks {start} - "
                        f"{start + len(batch) - 1}: "
                        "Already exist. Skipping..."
                    )

                    skipped_chunks += len(batch)

                    continue

                new_ids = [
                    item[0]
                    for item in new_items
                ]

                new_documents = [
                    item[1]
                    for item in new_items
                ]

                print(
                    f"New chunks: {len(new_documents)}"
                )

                # Generate embeddings only for new chunks
                embeddings = self.generate_embeddings(
                    new_documents
                )

                # Create metadata
                metadatas = [
                    {
                        "source": file_path.name,
                        "title": file_path.stem,
                        "chunk_index": int(
                            chunk_id.rsplit("-", 1)[1]
                        )
                    }
                    for chunk_id in new_ids
                ]

                # Save to ChromaDB
                self.save_to_chromadb(
                    ids=new_ids,
                    documents=new_documents,
                    embeddings=embeddings,
                    metadatas=metadatas
                )

                total_chunks += len(new_documents)

                # Avoid sending requests too quickly
                time.sleep(BATCH_DELAY)

        # ==================================
        # FINAL RESULT
        # ==================================

        print("\n" + "=" * 50)

        print("GEMINI VECTOR STORE RESULT")

        print("=" * 50)

        print("Files processed:", total_files)

        print("New chunks saved:", total_chunks)

        print("Existing chunks skipped:", skipped_chunks)

        print(
            "Total vectors in database:",
            self.collection.count()
        )

        print(
            "ChromaDB location:",
            CHROMA_DIR
        )

        print("=" * 50)


# ==========================================
# 8. APPLICATION ENTRY POINT
# ==========================================

if __name__ == "__main__":

    manager = GeminiVectorStoreManager()

    manager.process_files()

