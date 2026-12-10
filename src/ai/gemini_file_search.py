
import os
import time
from pathlib import Path

from dotenv import load_dotenv, set_key
from google import genai


# ==========================================
# 1. CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BASE_DIR / ".env"

MARKDOWN_DIR = BASE_DIR / "data" / "markdown"

STORE_NAME_ENV = "GEMINI_FILE_SEARCH_STORE_NAME"

EMBEDDING_MODEL = "models/gemini-embedding-001"

# Gemini tự chunk và embedding tài liệu.
MAX_TOKENS_PER_CHUNK = 500
MAX_OVERLAP_TOKENS = 50

# Content hash stored on each Gemini document so the sync
# does not depend on local state (works on ephemeral disks).
SHA256_METADATA_KEY = "sha256"

POLL_INTERVAL = 5
UPLOAD_DELAY = 2


# ==========================================
# 2. FILE SEARCH MANAGER
# ==========================================

class GeminiFileSearchManager:

    def __init__(self):
        load_dotenv(ENV_PATH)

        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY not found in .env"
            )

        self.client = genai.Client(api_key=api_key)

        self.store_name = os.getenv(STORE_NAME_ENV)

        print("Gemini File Search initialized!")

    # ======================================
    # 3. CREATE STORE
    # ======================================

    def create_store(self):

        if self.store_name:
            print("Existing File Search Store:")
            print(self.store_name)
            return

        print("\nCreating Gemini File Search Store...")

        store = self.client.file_search_stores.create(
            config={
                "display_name": "optisigns-knowledge-base",
                "embedding_model": EMBEDDING_MODEL
            }
        )

        self.store_name = store.name

        # Save Store name to .env
        set_key(
            str(ENV_PATH),
            STORE_NAME_ENV,
            self.store_name
        )

        os.environ[STORE_NAME_ENV] = self.store_name

        print("Store created successfully!")
        print("Store name:", self.store_name)

    # ======================================
    # 4. LOAD MARKDOWN FILES
    # ======================================

    def load_markdown_files(self):

        if not MARKDOWN_DIR.exists():
            raise FileNotFoundError(
                f"Markdown directory not found: {MARKDOWN_DIR}"
            )

        files = sorted(MARKDOWN_DIR.glob("*.md"))

        print(f"\nFound {len(files)} Markdown files")

        return files

    # ======================================
    # 5. WAIT FOR INDEXING
    # ======================================

    def wait_for_operation(self, operation):

        while not operation.done:

            print("Waiting for Gemini indexing...")

            time.sleep(POLL_INTERVAL)

            operation = self.client.operations.get(operation)

        if getattr(operation, "error", None):
            raise RuntimeError(
                f"Indexing failed: {operation.error}"
            )

        return operation

    # ======================================
    # 6. UPLOAD SINGLE FILE
    # ======================================

    @staticmethod
    def get_document_sha256(document):
        """
        Read the content hash stored in a document's custom metadata.
        """

        for item in getattr(document, "custom_metadata", None) or []:
            if item.key == SHA256_METADATA_KEY:
                return item.string_value

        return None

    def upload_single_file(self, file_path: Path):
        """
        Upload and index one Markdown file into Gemini File Search.
        """

        self.upload_document(file_path)

        return True

    def upload_document(self, file_path: Path, sha256=None):
        """
        Upload and index one Markdown file.

        Returns the created document resource name,
        or None when Gemini does not report it.
        """

        if not self.store_name:
            raise ValueError(
                "File Search Store has not been created"
            )

        if not file_path.exists():
            raise FileNotFoundError(
                f"File not found: {file_path}"
            )

        print(f"Uploading: {file_path.name}")

        config = {
            "display_name": file_path.name,
            "mime_type": "text/plain",
            "chunking_config": {
                "white_space_config": {
                    "max_tokens_per_chunk": MAX_TOKENS_PER_CHUNK,
                    "max_overlap_tokens": MAX_OVERLAP_TOKENS
                }
            }
        }

        if sha256:
            config["custom_metadata"] = [{
                "key": SHA256_METADATA_KEY,
                "string_value": sha256
            }]

        operation = (
            self.client.file_search_stores
            .upload_to_file_search_store(
                file=str(file_path),
                file_search_store_name=self.store_name,
                config=config
            )
        )

        self.wait_for_operation(operation)

        print(
            f"Successfully uploaded: {file_path.name}"
        )

        response = getattr(operation, "response", None)

        return getattr(response, "document_name", None)

    # ======================================
    # 7. FIND DOCUMENT BY DISPLAY NAME
    # ======================================

    def find_document_by_display_name(self, display_name):
        """
        Find an existing document using its Markdown filename.
        """

        if not self.store_name:
            raise ValueError(
                "File Search Store has not been created"
            )

        documents = (
            self.client.file_search_stores.documents.list(
                parent=self.store_name
            )
        )

        for document in documents:

            if document.display_name == display_name:

                print(f"Found document: {display_name}")
                print(f"Document ID: {document.name}")

                return document

        print(f"Document not found: {display_name}")

        return None

    def index_documents_by_display_name(self):
        """
        List the store ONCE and group documents by display name.

        Returns {display_name: [document, ...]}.
        """

        if not self.store_name:
            raise ValueError(
                "File Search Store has not been created"
            )

        index = {}

        for document in self.client.file_search_stores.documents.list(
            parent=self.store_name
        ):
            index.setdefault(
                document.display_name, []
            ).append(document)

        print(
            f"Indexed {sum(len(v) for v in index.values())} "
            f"document(s) in store."
        )

        return index

    def find_documents_by_display_name(self, display_name):
        """
        Find all documents matching a Markdown filename.
        This is useful when multiple versions exist.
        """

        if not self.store_name:
            raise ValueError(
                "File Search Store has not been created"
            )

        documents = (
            self.client.file_search_stores.documents.list(
                parent=self.store_name
            )
        )

        matched_documents = [
            document
            for document in documents
            if document.display_name == display_name
        ]

        print(
            f"Found {len(matched_documents)} document(s): "
            f"{display_name}"
        )

        return matched_documents

    # ======================================
    # 8. DELETE DOCUMENT
    # ======================================

    def delete_document(self, document_name: str):
        """Delete a document and all its indexed chunks from Gemini File Search."""

        print(f"Deleting document: {document_name}")

        self.client.file_search_stores.documents.delete(
            name=document_name,
            config={"force": True}
        )

        print(f"Successfully deleted: {document_name}")

    # ======================================
    # 9. UPLOAD ALL FILES
    # ======================================

    def upload_files(self):

        if not self.store_name:
            raise ValueError(
                "File Search Store has not been created"
            )

        files = self.load_markdown_files()

        if not files:
            print("No Markdown files found.")
            return

        uploaded = 0
        failed = 0

        for index, file_path in enumerate(files, start=1):

            print("\n" + "=" * 60)

            print(
                f"[{index}/{len(files)}] "
                f"Uploading: {file_path.name}"
            )

            try:

                self.upload_single_file(file_path)

                uploaded += 1

                print("Upload and indexing completed!")

            except Exception as error:

                failed += 1

                print("Upload failed:", error)

            if index < len(files):
                time.sleep(UPLOAD_DELAY)

        print("\n" + "=" * 60)

        print("GEMINI FILE SEARCH UPLOAD RESULT")
        print("=" * 60)

        print("Total files:", len(files))
        print("Uploaded successfully:", uploaded)
        print("Failed:", failed)
        print("File Search Store:", self.store_name)


# ==========================================
# 10. MAIN
# ==========================================

if __name__ == "__main__":

    manager = GeminiFileSearchManager()

    manager.create_store()

    manager.upload_files()
