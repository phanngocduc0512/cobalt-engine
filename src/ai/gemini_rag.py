
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types


# =========================================================
# CONFIGURATION
# =========================================================

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BASE_DIR / ".env"

STORE_NAME_ENV = "GEMINI_FILE_SEARCH_STORE_NAME"

GENERATION_MODEL = "gemini-3.5-flash-lite"

MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 5


# =========================================================
# SYSTEM PROMPT
# =========================================================

SYSTEM_PROMPT = """
You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply.
"""


# =========================================================
# GEMINI RAG SERVICE
# =========================================================

class GeminiRAGService:

    def __init__(self):
        """
        Initialize Gemini client and load File Search Store.
        """

        load_dotenv(ENV_PATH)

        api_key = os.getenv("GEMINI_API_KEY")
        self.store_name = os.getenv(STORE_NAME_ENV)

        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY is missing. "
                "Please check your .env file."
            )

        if not self.store_name:
            raise ValueError(
                f"{STORE_NAME_ENV} is missing. "
                "Please check your .env file."
            )

        self.client = genai.Client(api_key=api_key)

        print("Gemini RAG Service initialized!")
        print(f"\nFile Search Store: {self.store_name}")

    # =====================================================
    # ASK QUESTION
    # =====================================================

    def ask(self, question: str):
        """
        Send a question to Gemini with File Search enabled.

        Retry when Gemini temporarily returns 503 UNAVAILABLE.
        """

        print(f"\nQuestion: {question}")
        print("\nSearching knowledge base...")

        for attempt in range(MAX_RETRIES):

            try:
                response = self.client.models.generate_content(
                    model=GENERATION_MODEL,
                    contents=question,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        tools=[
                            types.Tool(
                                file_search=types.FileSearch(
                                    file_search_store_names=[
                                        self.store_name
                                    ]
                                )
                            )
                        ],
                        temperature=0.2,
                    ),
                )

                return response

            except errors.ServerError as error:

                # Only retry temporary 503 errors.
                if error.code != 503:
                    raise

                if attempt == MAX_RETRIES - 1:
                    print(
                        "\nGemini is still unavailable after "
                        f"{MAX_RETRIES} attempts."
                    )
                    raise

                delay = RETRY_DELAY_SECONDS * (attempt + 1)

                print(
                    "\nGemini is temporarily unavailable "
                    "(503 UNAVAILABLE)."
                )
                print(
                    f"Retrying in {delay} seconds... "
                    f"({attempt + 1}/{MAX_RETRIES})"
                )

                time.sleep(delay)

        return None

    # =====================================================
    # DISPLAY RESPONSE
    # =====================================================

    def display_response(self, response):
        """
        Display generated answer and grounding sources.
        """

        print("\n" + "=" * 60)
        print("OPTIBOT ANSWER")
        print("=" * 60)

        if not response:
            print("No response received from Gemini.")
            return

        answer = response.text

        if answer:
            print(answer)
        else:
            print("Gemini returned an empty response.")

        print("\n" + "=" * 60)
        print("GROUNDING SOURCES")
        print("=" * 60)

        candidates = response.candidates or []

        if not candidates:
            print("No candidates returned.")
            return

        grounding_metadata = (
            candidates[0].grounding_metadata
        )

        if not grounding_metadata:
            print("No grounding metadata returned.")
            return

        grounding_chunks = (
            grounding_metadata.grounding_chunks or []
        )

        if not grounding_chunks:
            print("No grounding sources found.")
            return

        displayed_sources = set()
        source_count = 0

        for chunk in grounding_chunks:

            retrieved_context = getattr(
                chunk,
                "retrieved_context",
                None
            )

            if not retrieved_context:
                continue

            title = getattr(
                retrieved_context,
                "title",
                None
            )

            uri = getattr(
                retrieved_context,
                "uri",
                None
            )

            # Avoid displaying duplicate sources.
            source_key = uri or title

            if not source_key or source_key in displayed_sources:
                continue

            displayed_sources.add(source_key)
            source_count += 1

            print(f"\nSource {source_count}:")

            if title:
                print(f"Title: {title}")

            if uri:
                print(f"Article URL: {uri}")

            if source_count >= 3:
                break

        if source_count == 0:
            print("No retrieved document sources found.")

    # =====================================================
    # RUN QUESTION
    # =====================================================

    def run(self, question: str):
        """
        Execute the complete RAG flow:
        1. Ask Gemini.
        2. Retrieve documents through File Search.
        3. Display answer and citations.
        """

        response = self.ask(question)

        self.display_response(response)


# =========================================================
# MAIN
# =========================================================

if __name__ == "__main__":

    service = GeminiRAGService()

    question = "How do I cook traditional Vietnamese beef pho?"

    service.run(question)
