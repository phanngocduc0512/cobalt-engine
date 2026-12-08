
import os
from dotenv import load_dotenv
from google import genai

# 1. Load environment variables
load_dotenv()

# 2. Get API key
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found in .env")

# 3. Initialize Gemini client
client = genai.Client(api_key=api_key)

# 4. Send a test request
response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents="Explain what RAG is in 3 simple sentences."
)

# 5. Print response
print("Gemini API connection successful!")
print("\nAI Response:")
print(response.text)
