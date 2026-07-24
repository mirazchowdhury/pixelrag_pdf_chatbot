# PixelRAG PDF Chatbot Starter

This project is a local multilingual PDF chatbot. Its document pipeline extracts page text through the PixelRAG integration boundary, converts that text into structured Markdown and JSON with Docling, embeds structured chunks through local Ollama model `qwen3-embedding:0.6b`, stores them in persistent ChromaDB, and uses a selected local Ollama generation model to answer questions and generate a polished `README.md` summary.

The current starter keeps the PixelRAG integration behind `app/services/pixelrag_adapter.py`. This makes the API and user interface runnable before a GPU model, visual embedding model, and vector database are connected.

## 1. Current features

1. Upload one or more PDF files.
2. Process files with FastAPI background tasks.
3. Render every PDF page as an image.
4. Extract and persist page-level text through the PixelRAG adapter.
5. Structure extracted content with Docling as Markdown and JSON.
6. Summarize the structured document with a selected Ollama model.
7. Generate and download a `README.md` summary.
8. Store document and chat metadata in SQLite.
9. Select one or more ready documents and ask grounded questions.
10. Return page citations and evidence images.
11. Support Bengali, English, Banglish, voice input, and normal chat.
12. Expose Swagger documentation at `/docs`.

## 2. Important testing note

The included retriever is a keyword overlap retriever. It exists so you can test the full upload, processing, selection, chat, citation, and deletion flow without a GPU.

In `PIXELRAG_MODE=testing`, page text comes from the local PyMuPDF extraction path and is handed through `PixelRAGAdapter`. The adapter remains the integration boundary for connecting a production PixelRAG OCR/visual retrieval implementation later. Docling and Ollama are active local integrations.

## 3. Project structure

```text
pixelrag_pdf_chatbot/
    app/
        api/
            chat.py
            documents.py
            health.py
        core/
            logging_config.py
        models/
            entities.py
            schemas.py
        repositories/
            chat_repository.py
            document_repository.py
        services/
            chat_service.py
            document_service.py
            docling_service.py
            ollama_service.py
            pdf_service.py
            pixelrag_adapter.py
            retrieval_service.py
        utils/
            files.py
        config.py
        database.py
        main.py
    frontend/
        index.html
        style.css
        app.js
    storage/
        uploads/
        rendered_pages/
        tiles/
        indexes/
        extracted/
        structured/
        chroma/
        summaries/
        database/
    tests/
        test_health.py
    .env.example
    .gitignore
    ARCHITECTURE.md
    README.md
    requirements.txt
    run.py
```

## 4. Windows setup

Open PowerShell inside the project folder.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
python run.py
```

Docling `2.70+` requires Python 3.10 or newer. The requirements file automatically installs the last Python 3.9-compatible Docling line when this project runs on Python 3.9.

On the bundled Python 3.9 environment, Chroma uses the official modern SQLite DLL stored at `.venv/Scripts/sqlite3.dll`. It is preloaded by `app/__init__.py` and does not modify the system Python installation.

For an uploaded document ID, generated artifacts are available at:

```text
/extracted/{document_id}/pixelrag_extracted.md
/structured/{document_id}/document.md
/structured/{document_id}/document.json
/summaries/{document_id}/README.md
```

Open the following address in the browser.

```text
http://127.0.0.1:8000
```

Swagger API documentation is available here.

```text
http://127.0.0.1:8000/docs
```

## 5. Linux or macOS setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
python run.py
```

## 6. Testing sequence

1. Start the FastAPI server.
2. Open the browser interface.
3. Upload a PDF.
4. Press Refresh until the status becomes `ready`.
5. Select the ready document.
6. Ask a question containing words that appear in the PDF.
7. Open the evidence panel.
8. Confirm the cited page image and extracted excerpt.
9. Ask another question in the same session.
10. Delete the PDF and confirm that its files disappear.

## 7. API endpoints

### Health

```http
GET /api/health
```

### Upload a PDF

```http
POST /api/documents/upload
Content Type: multipart/form-data
Field name: file
```

### List documents

```http
GET /api/documents
```

### Read document status

```http
GET /api/documents/{document_id}/status
```

### Delete a document

```http
DELETE /api/documents/{document_id}
```

### Ask a question

```http
POST /api/chat/query
Content Type: application/json
```

Example request:

```json
{
  "document_ids": ["document_id_here"],
  "question": "What is the main result?",
  "session_id": null
}
```

### Read chat history

```http
GET /api/chat/sessions/{session_id}
```

### Clear chat history

```http
DELETE /api/chat/sessions/{session_id}
```

## 8. Where to connect real PixelRAG

Use `app/services/pixelrag_adapter.py` as the integration boundary.

The production implementation should perform these actions:

1. Read each rendered page image.
2. Create visual tiles when needed.
3. Generate visual embeddings with the selected vision embedding model.
4. Save vectors with document ID, page number, and image path metadata.
5. Embed the user question.
6. Filter retrieval by selected document IDs.
7. Return the best visual tiles.
8. Send the question and visual evidence to a multimodal language model.
9. Return a grounded answer with page citations.

After visual retrieval is connected, update `RetrievalService.search()` so it calls the PixelRAG adapter instead of the testing text retriever.

## 9. Suggested next integration order

1. Add the real PixelRAG repository or package to the environment.
2. Add Qdrant local mode or a Qdrant server.
3. Implement visual page tiling.
4. Implement visual embedding and vector insertion.
5. Implement filtered visual search.
6. Connect a multimodal answer model.
7. Add answer refusal when evidence is weak.
8. Add table and chart specific prompts.
9. Add automated retrieval and citation tests.

## 10. Storage behavior

Uploaded files and generated data are written inside `storage`.

1. Original PDFs are stored in `storage/uploads`.
2. Page images are stored in `storage/rendered_pages`.
3. Future visual tiles belong in `storage/tiles`.
4. Testing manifests are stored in `storage/indexes`.
5. SQLite is stored in `storage/database/app.db`.

The `.gitignore` file prevents generated documents and database files from being committed.

## 11. Configuration

Copy `.env.example` to `.env`. The current starter reads settings from environment variables.

Key settings include upload size, render zoom, retrieval count, host, port, and PixelRAG mode.

## 12. Test command

```bash
pytest
```

## 13. Production upgrades

For a production version, replace FastAPI background tasks with Celery or another worker system. Replace SQLite with PostgreSQL. Add authentication and user level filtering. Store files in an object store. Add Qdrant filters for user ID and document ID. Add request limits, logs, retries, and model monitoring.
