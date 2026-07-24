# Architecture

## 1. Goal

The system provides a browser based chatbot for dynamic PDF upload and question answering. The testing version must work with plain HTML, CSS, JavaScript, and FastAPI. The design keeps document processing, retrieval, answer generation, storage, and the user interface separate so each part can be replaced without changing the full application.

## 2. System view

```text
Browser
    HTML, CSS, JavaScript
            |
            | Fetch API
            v
FastAPI application
    Health API
    Document API
    Chat API
            |
            v
Application services
    Document service
    PDF service
    PixelRAG adapter
    Retrieval service
    Chat service
            |
            v
Local data layer
    SQLite metadata
    Original PDF files
    Rendered page images
    Testing index manifests
```

## 3. Frontend layer

The frontend is stored inside `frontend` and is served by FastAPI.

### Responsibilities

1. Upload PDF files.
2. Display processing status.
3. List uploaded documents.
4. Select ready documents.
5. Send chat requests.
6. Display answers.
7. Open evidence images.
8. Delete documents.
9. Clear the active chat session.

The browser uses the native Fetch API. No frontend framework is required.

## 4. API layer

### Health API

The health route confirms that the application is running.

### Document API

The document routes accept uploads, return document metadata, return processing status, and delete files.

### Chat API

The chat routes accept a question and selected document IDs. They also return chat history and clear a saved session.

## 5. Service layer

### DocumentService

This service validates uploads, writes files, creates database records, starts processing, updates status, and deletes document data.

### PDFService

This service opens the PDF with PyMuPDF. It renders each page to PNG and extracts page text for the testing retriever.

### PixelRAGAdapter

This class is the future visual indexing boundary. The included implementation only writes a small manifest. The real implementation should generate visual tiles, create embeddings, insert vectors, apply document filters, and return visual retrieval results.

### RetrievalService

The testing implementation scores pages by token overlap between the question and extracted page text. Its public method is intentionally small so it can later call PixelRAG without changing the API routes.

### ChatService

This service creates or reuses a chat session, stores messages, requests retrieval results, formats citations, and returns the answer payload.

## 6. Repository layer

### DocumentRepository

This repository creates, reads, updates, lists, and deletes document metadata in SQLite.

### ChatRepository

This repository creates chat sessions, stores chat messages, reads history, and deletes sessions.

## 7. Upload sequence

```text
User selects PDF
        |
        v
POST /api/documents/upload
        |
        v
Validate file type and size
        |
        v
Save original PDF
        |
        v
Create SQLite document record
        |
        v
Return document ID with accepted status
        |
        v
FastAPI background task
        |
        v
Render pages and extract text
        |
        v
Create testing PixelRAG manifest
        |
        v
Mark document as ready
```

## 8. Question sequence

```text
User selects ready documents
        |
        v
POST /api/chat/query
        |
        v
Validate document IDs
        |
        v
Create or reuse chat session
        |
        v
Store user message
        |
        v
Retrieve matching pages
        |
        v
Build answer and citations
        |
        v
Store assistant message
        |
        v
Return answer, confidence, and evidence URLs
```

## 9. Production PixelRAG sequence

```text
Rendered page image
        |
        v
Visual tile creation
        |
        v
Vision embedding model
        |
        v
Qdrant vector insertion
        |
        v
Question embedding
        |
        v
Filtered vector search
        |
        v
Visual reranking
        |
        v
Multimodal answer model
        |
        v
Grounded answer with page evidence
```

## 10. Data model

### documents

1. `id`
2. `filename`
3. `stored_filename`
4. `file_path`
5. `status`
6. `progress`
7. `total_pages`
8. `error_message`
9. `created_at`
10. `updated_at`

### chat_sessions

1. `id`
2. `title`
3. `created_at`

### chat_messages

1. `id`
2. `session_id`
3. `role`
4. `content`
5. `sources_json`
6. `created_at`

## 11. Status model

A document moves through these states:

```text
uploaded
rendering
indexing
ready
failed
```

Progress values are returned with each status response so the browser can refresh the display.

## 12. File storage model

```text
storage/uploads/{document_id}/{document_id}.pdf
storage/rendered_pages/{document_id}/page_0001.png
storage/rendered_pages/{document_id}/page_0002.png
storage/indexes/{document_id}_pages.json
storage/indexes/{document_id}_pixelrag.json
storage/database/app.db
```

## 13. Security boundary for later versions

A multi user version must store a user ID beside each document and vector. Every search must filter by both user ID and selected document IDs. File download and evidence routes must also verify document ownership.

## 14. Error handling

The API rejects unsupported files and files above the configured size. Processing errors are written to the document record and returned through the status endpoint. Missing documents and missing evidence images return HTTP 404 responses.

## 15. Scalability path

The current project is designed for local testing. A larger version can replace parts independently.

1. SQLite can be replaced with PostgreSQL.
2. FastAPI background tasks can be replaced with Celery and Redis.
3. Local files can be replaced with S3 or MinIO.
4. The testing retriever can be replaced with PixelRAG and Qdrant.
5. The testing excerpt answer can be replaced with a multimodal language model.
6. A reverse proxy can be added before FastAPI.
7. Authentication can be added without changing the frontend API shape.
