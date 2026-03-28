import os
from pathlib import Path

# Base paths
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
PDF_DIR = DATA_DIR / "pdfs"
JSON_DIR = DATA_DIR / "json"
CHROMA_DIR = DATA_DIR / "chroma"

# Azure OpenAI Configuration
AZURE_OPENAI_KEY = os.environ.get("AZURE_OPENAI_KEY"),
AZURE_ENDPOINT = "https://opneaiscinter.openai.azure.com/"
AZURE_DEPLOYMENT = "gpt-4o"
AZURE_API_VERSION = "2023-05-15"

# Text processing
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

# Apollo API Configuration
APOLLO_API_KEY = "AZvbK7PAnl4AFWTybM-cLA"

# API Limits
MAX_RESULTS_PER_PAGE = 100
MAX_TOTAL_RESULTS = 10000

# Cache settings
CACHE_DURATION = 3600  # 1 hour in seconds

def create_directories():
    """Create necessary directories"""
    for directory in [DATA_DIR, PDF_DIR, JSON_DIR, CHROMA_DIR]:
        directory.mkdir(parents=True, exist_ok=True)

# Export the directories for use in other modules
__all__ = [
    'create_directories', 
    'PDF_DIR', 
    'JSON_DIR', 
    'CHROMA_DIR',
    'AZURE_OPENAI_KEY',
    'AZURE_ENDPOINT',
    'AZURE_DEPLOYMENT',
    'AZURE_API_VERSION',
    'CHUNK_SIZE',
    'CHUNK_OVERLAP',
    'APOLLO_API_KEY',
    'MAX_RESULTS_PER_PAGE',
    'MAX_TOTAL_RESULTS',
    'CACHE_DURATION'
]