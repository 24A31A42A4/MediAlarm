# MediDrishti AI (MediAlarm)

An AI-powered medicine reminder app built for elderly patients. Take a photo of a medicine strip, box, bottle or prescription — the app identifies the medicine, explains it in simple language, schedules daily reminders around meal times, and **speaks the reminders aloud** in the patient's own language.

Built with a **Flet** mobile frontend (Android-first) and a **FastAPI** backend, using **Google Gemini** for medicine information extraction and **Sarvam AI** for text-to-speech.

---

## What it does

- **Scan any medicine** — Capture a photo from the camera or pick from the gallery (strips, blister packs, boxes, bottles, labels, prescriptions).
- **AI extraction** — Gemini (multimodal) reads the image and extracts the medicine name, strength, tablet colour/appearance, purpose, dosage, duration, food instruction (before/after food), when to take it and when *not* to take it. A built-in "medical image gate" rejects non-medical or unreadable images instead of guessing.
- **Reminders tied to meals** — Medicines are scheduled into morning / afternoon / evening slots based on the patient's own breakfast, lunch and dinner times from their profile.
- **Voice reminders in 3 languages** — Every medicine gets a warm, elderly-friendly spoken script in **English, Hindi and Telugu**, generated at extraction time and spoken with Sarvam AI TTS (`bulbul:v4-flash`). Audio is cached, so repeat reminders don't call the API again.
- **Taken / Not Taken / Snooze** — Patients confirm each dose; missed doses are tracked, and reminders can be snoozed to a new time.
- **Adherence analytics** — A dashboard view with monthly and overall medicine-taking analytics.
- **Cloud sync** — Medicine photos and voice files are stored in Supabase Storage, so extraction can also run on photos already stored in the cloud.

## How it works

```
Patient photo (camera / gallery)
        │
        ▼
Flet app ──► FastAPI backend ──► Gemini (image → structured medicine JSON
        │           │              + voice scripts in EN / HI / TE)
        │           │
        │           ├──► Database (users, medicines, notifications, TTS cache)
        │           ├──► Supabase Storage (medicine images, voice WAV files)
        │           └──► Sarvam AI TTS (spoken reminder audio, cached by script hash)
        ▼
Daily reminders at meal-time slots → patient taps Taken / Not Taken / Snooze
```

## Tech stack

| Layer | Technology |
|---|---|
| Mobile app | Flet (Python), Android-first; camera, notifications, audio |
| Backend | FastAPI + Uvicorn, Pydantic v2 |
| AI — vision/extraction | Google Gemini (`gemini-3.6-flash` by default, configurable fallback models, retry on transient errors) |
| AI — voice | Sarvam AI TTS (`bulbul:v4-flash`), per-language speakers |
| Database | Supabase PostgreSQL (psycopg 3 + connection pool) with automatic **SQLite fallback** for local development |
| File storage | Supabase Storage over S3 protocol (boto3) — buckets for medicine images and voice files |
| Auth | Phone-number based, JWT (HS256, 24-hour tokens) |
| Packaging | Docker (backend), Flet build (Android APK and other targets) |

## Project structure

```
MediAlarm/
├── frontend/                 # Flet mobile app
│   ├── main.py               # App entrypoint, session & screen routing, voice sync
│   ├── theme.py              # Single source of truth for theme tokens (white light mode)
│   ├── screens/              # launcher, language, login, profile, home, medicine_finder
│   ├── components/           # layout, loader, profile_form
│   ├── services/             # api client, i18n (EN/HI/TE), notification queue/presenter/audio, local images & voice
│   └── assets/               # App icons, manifest, web bootstrap
├── backend/                  # FastAPI backend
│   ├── main.py               # App entrypoint, CORS, /health
│   ├── routes/               # auth, registration, images, notifications
│   ├── services/             # gemini_service, information_extraction, voice_service,
│   │                         # auth_service, supabase_storage
│   └── database/             # db.py (Postgres/SQLite), schemas.py (Pydantic models)
├── ai_models/                # Reserved for model artifacts (ocr/, detection/, embeddings/)
├── datasets/                 # Reserved for training / evaluation data
├── tests/                    # pytest suite (auth, Gemini, images, extraction,
│                             # notifications, registration, voice, app entry)
├── Dockerfile                # Backend container image
├── pyproject.toml            # Flet app config + dependencies + pytest config
└── .env.example              # All environment variables, documented
```

## Getting started

### 1. Configure environment

Copy the example file and fill in your keys:

```bash
cp .env.example .env
```

Key settings (see `.env.example` for the full documented list):

| Variable | Purpose |
|---|---|
| `SUPABASE_DB_URL` | Supabase PostgreSQL connection string. Leave blank to use local SQLite. |
| `JWT_SECRET_KEY` | Secret for signing auth tokens (32+ random characters). |
| `GEMINI_API_KEY` | Google Gemini API key for medicine extraction. |
| `SARVAM_API_KEY` | Sarvam AI API key for text-to-speech. |
| `S3_*` / `SUPABASE_*_BUCKET` | Supabase Storage S3 credentials and bucket names (optional for local-only runs). |
| `API_BASE_URL` | Backend URL the mobile app connects to (set to your deployed HTTPS URL for APK builds). |

### 2. Run the backend

```bash
pip install -r backend/requirements.txt
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Check it is up: `GET http://127.0.0.1:8000/health` returns `{"status": "ok", "database": "postgres" | "sqlite"}`.

Or with Docker:

```bash
docker build -t medialarm-backend .
docker run -p 8000:8000 --env-file .env medialarm-backend
```

### 3. Run the mobile app

```bash
uv run flet run            # desktop preview
uv run flet run --web      # web preview (local preview only — the app is designed mobile-first)
```

### 4. Run the tests

```bash
pytest
```

## API overview

All endpoints except `/health`, `/auth/token` and `/registration/languages` require a Bearer JWT (`POST /auth/token` with a verified phone number issues a 24-hour token).

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Health check + active database backend |
| POST | `/auth/token` | Issue a 24h JWT for a phone number |
| GET | `/auth/me` | Validate token, return user + registration status |
| GET | `/registration/languages` | Supported languages (English, Hindi, Telugu) |
| POST | `/registration` | Create/update a user profile (language, meal times, …) |
| GET | `/registration/users` · `/registration/users/{phone}` | List / fetch users |
| POST | `/images/register` | Register locally-stored medicine photo IDs |
| GET | `/images` | List my registered medicine images |
| POST / GET / DELETE | `/images/{id}/content` · `/images/{id}` | Upload / download / delete a medicine photo (Supabase Storage) |
| POST | `/images/extract-local` | Start background Gemini extraction for selected photos (returns `202`, poll status) |
| GET | `/images/extract-status` | Background extraction status: idle / processing / done / error |
| GET | `/notifications/today` | Today's reminders + missed medicines |
| GET | `/notifications/analytics` | Monthly + overall adherence analytics |
| GET / DELETE | `/notifications/medicines` · `/notifications/medicines/{id}` | List / delete saved medicines |
| POST | `/notifications/respond` | Mark reminders Taken / Not Taken |
| POST | `/notifications/snooze` | Reschedule today's reminder(s) |
| POST | `/notifications/voice` | Sarvam TTS audio (WAV) for a reminder or a medicine — cached in cloud storage |

## Build the app

### Android

```bash
.\.venv\Scripts\flet build apk --arch arm64-v8a --cleanup-app --cleanup-packages -v
```

### Other targets

```bash
flet build ipa -v       # iOS
flet build macos -v     # macOS
flet build linux -v     # Linux
flet build windows -v   # Windows
flet build web -v       # Web
```

See the [Flet publishing docs](https://flet.dev/docs/) for signing and packaging details.

## Current status / roadmap

Working today: phone + JWT auth, 3-language registration and UI, camera/gallery medicine scanning, Gemini extraction with localized fields and voice scripts, meal-slot reminders with Taken/Not Taken/Snooze, Sarvam voice reminders with caching, adherence analytics, Supabase Postgres + Storage with SQLite/local fallbacks.

Planned (placeholder modules already in the tree): on-device prescription OCR (`backend/services/prescription_ocr.py`), medicine detection and matching services (`medicine_detection.py`, `medicine_matching.py`), medication safety verification (`safety_verification.py`), and the caregiver, prescription-review and reminders screens (`frontend/screens/`). The `ai_models/` and `datasets/` folders are reserved for those model artifacts.
