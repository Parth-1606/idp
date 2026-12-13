# Intelligent Document Processing (IDP)

End-to-end system that turns an uploaded PDF or scanned image into a clean,
reviewable, structured record.

**Pipeline:** Upload → Preprocess → OCR (text + boxes) → Classify → LLM field
extraction → Store → Review / Search / Export

**Document types:** invoice · receipt · form · ID (English only)
**Out of scope:** handwriting, model training

---

## Architecture (5 layers)

```
┌─────────────────────────────────────────────────────────────────────────┐
│ 1. CLIENT LAYER — React + Material UI                                  │
│    Upload page · Review dashboard (verify/correct fields) · Search/Export│
└───────────────▲─────────────────────────────────▲───────────────────────┘
                │ REST (JSON)                     │ REST (JSON)
┌───────────────┴─────────────────────────────────┴───────────────────────┐
│ 2. API LAYER — FastAPI                                                  │
│    POST /upload (format+size validation) · records CRUD · export · /health│
└───────────────▲─────────────────────────────────────────────────────────┘
                │
┌───────────────┴─────────────────────────────────────────────────────────┐
│ 3. PROCESSING LAYER                                                     │
│    preprocess.py  PyMuPDF (PDF→images) + OpenCV (deskew, denoise)       │
│    ocr.py         PaddleOCR (primary) / Tesseract (fallback)            │
│                   → text + bounding boxes per word/line                 │
│    classify.py    invoice / receipt / form / ID                         │
└───────────────▲─────────────────────────────────────────────────────────┘
                │ OCR text + doc type
┌───────────────┴─────────────────────────────────────────────────────────┐
│ 4. INTELLIGENCE LAYER                                                   │
│    extract.py  prompt builder → Google Gemini (strict JSON / schema)    │
│                → validated + normalized fields (ISO dates, numeric      │
│                  amounts, currency stripped) — every field traceable    │
│                  back to a source bbox                                  │
└───────────────▲─────────────────────────────────────────────────────────┘
                │ Record R
┌───────────────┴─────────────────────────────────────────────────────────┐
│ 5. DATA LAYER — MongoDB (collection "records")                          │
│    structured record + OCR boxes + status lifecycle                     │
│    processing → needs_review → verified (or failed)                     │
└─────────────────────────────────────────────────────────────────────────┘
```

**Mathematical model:** `Document D → OCR → T (text + positions) → Classify → k
→ Extract (T + k → fields) → Save → Record R`

---

## Project structure

```
idp/
├── .env.example          # config template (copy to .env — never commit secrets)
├── backend/
│   ├── app/
│   │   ├── main.py       # FastAPI app factory, CORS, lifespan, routers
│   │   ├── core/         # config.py (pydantic-settings), logging.py
│   │   ├── api/          # health.py, upload.py (+ records in later stages)
│   │   ├── services/     # preprocess, ocr, classify, extract (one per step)
│   │   ├── models/       # Pydantic schemas / status enum
│   │   ├── db/           # MongoDB (Motor) connection
│   │   └── utils/        # files.py: validation helpers (magic bytes, size cap)
│   ├── tests/            # pytest unit tests
│   └── uploads/          # stored source files (gitignored)
├── frontend/             # React + MUI (Vite + TypeScript)
│   └── src/pages/        # Upload, Records, Review
└── samples/              # synthetic test documents (Stage 9)
```

---

## Setup

### Prerequisites

- **Python 3.12** (required by PaddlePaddle — 3.10–3.12 supported; not 3.13/3.14)
- Node.js 18+
- **Tesseract OCR** binary (fallback engine) — `winget install UB-Mannheim.TesseractOCR`
- MongoDB — Atlas free tier, or local (`MONGODB_URI` in `.env`)
- Google Gemini API key (classification + extraction)

### 1. Configuration

```powershell
copy .env.example .env
# then edit .env and fill in GEMINI_API_KEY and MONGODB_URI
```

| Variable            | Default                     | Purpose                                 |
| ------------------- | --------------------------- | --------------------------------------- |
| `GEMINI_API_KEY`    | _(empty)_                   | Gemini classification/extraction        |
| `MONGODB_URI`       | `mongodb://localhost:27017` | MongoDB connection string               |
| `MONGODB_DB`        | `idp`                       | Database name                           |
| `OCR_ENGINE`        | `paddle`                    | `paddle` primary / `tesseract` fallback |
| `TESSERACT_CMD`     | _(auto-detect)_             | Explicit path to `tesseract.exe`        |
| `MAX_UPLOAD_MB`     | `10`                        | Upload size limit                       |
| `CORS_ORIGINS`      | `http://localhost:5173`     | Allowed frontend origins                |

### 2. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows: .venv\Scripts\activate (bash: source .venv/bin/activate)
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Interactive API docs: <http://127.0.0.1:8000/docs>

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The API health chip in the top bar shows whether
the backend and database are reachable.

### 4. Tests

```powershell
cd backend
python -m pytest
```

---

## API

Base URL: `http://127.0.0.1:8000` — full interactive docs at `/docs`.

| Method | Path                      | Purpose                                   | Status     |
| ------ | ------------------------- | ----------------------------------------- | ---------- |
| GET    | `/health`                 | App + database status                     | ✅ Stage 1 |
| POST   | `/upload`                 | Validate, store, preprocess + OCR        | ✅ Stage 3 |
| GET    | `/records`                | Search / filter / paginate records        | ⏳ Stage 6 |
| GET    | `/records/{id}`           | Fetch one record                          | ⏳ Stage 6 |
| PATCH  | `/records/{id}`           | Save corrections / mark verified          | ⏳ Stage 6 |
| DELETE | `/records/{id}`           | Delete a record                           | ⏳ Stage 6 |
| GET    | `/records/{id}/file`      | Original document / page image            | ⏳ Stage 6 |
| GET    | `/export?format=csv\|json`| Export records                            | ⏳ Stage 6 |

**`POST /upload`** (Stages 2–3): multipart `file`, allowed types PDF/PNG/JPG/JPEG/TIFF
(verified by magic bytes, not just extension), size capped by `MAX_UPLOAD_MB`.
Runs the pipeline **preprocess → OCR** synchronously. On success `201` returns
`{ id, filename, mime_type, page_count, file_path, pages[], ocr_engine, ocr[],
status }` where `pages` lists the preprocessed page images
(`uploads/{id}/page_001.png`, ...) and `ocr[]` holds one entry per page:
`{ page, text, words: [{ text, bbox: [x1,y1,x2,y2], confidence }] }`.

Error responses: `415` unsupported type · `413` too large · `400` empty or
unreadable document · `500` OCR failure · `422` missing file field.

### OCR engines

- **Primary: PaddleOCR 3** (`PP-OCRv6`, `lang=en`) — models auto-download from
  Hugging Face on first use to `~/.paddlex/official_models/`.
- **Fallback: Tesseract 5** (`eng.traineddata` bundled with the installer).
- The preferred engine comes from `OCR_ENGINE`; if it fails to load or run, the
  other engine is tried automatically and the response reports `ocr_engine`
  with what actually ran. An `OcrError` is raised only when both fail.
- Note: PaddlePaddle 3.3 on Windows needs `PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT=0`
  (set automatically by the service) to avoid a oneDNN/PIR inference crash.
- Note: on managed Windows devices an Application Control policy may
  transiently block `libpaddle.pyd`; the automatic Tesseract fallback keeps the
  pipeline working in that case.

---

## Roadmap (stages)

- [x] **Stage 1** — Scaffold: structure, FastAPI + React/MUI boilerplate, config, MongoDB connection, `/health`, README
- [x] **Stage 2** — Upload endpoint, validation, storage, PDF→image, OpenCV preprocessing
- [x] **Stage 3** — OCR service (PaddleOCR + Tesseract fallback) with text + boxes
- [ ] **Stage 4** — Document classification (Gemini + heuristic fallback)
- [ ] **Stage 5** — LLM field extraction (prompts, schemas, validation/normalization)
- [ ] **Stage 6** — MongoDB persistence + records API (list/search/get/patch/delete/export)
- [ ] **Stage 7** — React: upload page + records list + export
- [ ] **Stage 8** — React: review page with bounding-box overlay + verification
- [ ] **Stage 9** — Polish: errors, tests, sample docs, final end-to-end demo
