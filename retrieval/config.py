import os

from dotenv import load_dotenv

load_dotenv()
MODEL = "nomic-embed-text"
INDEX_PATH = os.getenv("INDEX_PATH", "retrieval/index.json")
CHUNK_SIZE = 2
