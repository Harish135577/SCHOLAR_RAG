# Scholar RAG: Scalable Metadata-Routed Retrieval-Augmented Generation

Scholar RAG is an enterprise-grade AI workspace designed for deep research and technical document analysis. It utilizes a deterministic routing architecture (Hard-Gates) to ensure high-accuracy retrieval across massive document corpora.

## Features
- **Deterministic Shard Routing:** High-speed metadata-based routing for large scale datasets.
- **Dynamic Metadata Inference:** Automatically extracts domains, subjects, and temporal tags using LLMs.
- **Multi-Format Support:** Ingests PDF, DOCX, XLSX, PPTX, CSV, and Images (via OCR).
- **Feedback Loop:** Automatically re-tags and re-shards documents to maintain semantic accuracy.
- **Token Analytics:** Real-time monitoring of token consumption and cost estimation.

## Prerequisites
1. **Ollama:** Install [Ollama](https://ollama.com/) locally.
2. **Llama 3:** Pull the model:
   ```bash
   ollama pull llama3
   ```
3. **Python 3.10+:** Ensure you have a compatible Python version.
4. **Tesseract OCR:** Required for image text extraction:
   - **macOS:** `brew install tesseract`
   - **Ubuntu:** `sudo apt install tesseract-ocr`
   - **Windows:** Download installer from [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki).

## Installation

1. Clone the repository.
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Running the Application
```bash
python app.py
```

## Hardware Optimization
The application automatically detects and utilizes:
- **NVIDIA GPU (CUDA)**
- **Apple Silicon (MPS)**
- **Intel/AMD CPU (fallback)**

## Directory Structure
- `storage/shards/`: Physical storage for document segments and metadata shards.
- `app.py`: Main application entry point and logic.
- `tests/`: Unit tests for core utilities.
