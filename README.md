# MediDrishti AI (MediAlarm)

An AI-powered medicine reminder app built for elderly patients. Take a photo of a medicine strip, box, bottle or prescription — the app identifies the medicine, explains it in simple language, schedules daily reminders around meal times, and **speaks the reminders aloud** in the patient's own language.

Built with a **Flet** mobile frontend (Android-first) and a **FastAPI** backend, using **Google Gemini** for medicine information extraction and **Sarvam AI** for text-to-speech.

---

## Problem statement

Managing daily medication is one of the hardest routine tasks for elderly patients, especially those who live alone or manage several medicines at once:

- **Too many look-alike medicines.** Multiple strips and boxes with similar packaging are easy to mix up — the wrong tablet, the wrong dose, or the same dose taken twice.
- **Unreadable packaging.** Medicine names, strengths and instructions are printed in tiny text, almost always in English only. A patient who reads Hindi or Telugu — or has weak eyesight — effectively cannot read their own prescription.
- **Forgotten and untracked doses.** A plain alarm says "take medicine" but not *which* medicine, *how many*, or *before or after food*. And once it rings, there is no record of whether the dose was actually taken, skipped or taken late.
- **No connection to daily routine.** Doses are prescribed around meals ("after breakfast", "before dinner"), but generic reminder apps know nothing about the patient's actual meal times.
- **Caregivers are blind.** Family members have no simple way to know whether today's medicines were taken — they only find out when something goes wrong.
- **No voice guidance.** For patients who cannot read comfortably, text notifications are useless. Reminders need to be *spoken*, slowly and clearly, in the language the patient actually speaks.

## Solution

MediDrishti AI turns a single photo of a medicine into a complete, spoken, tracked reminder routine:

| Problem | How MediDrishti AI solves it |
|---|---|
| Look-alike medicines, unreadable print | The patient just **photographs the strip/box/prescription**. Gemini reads the image and extracts the medicine name, strength, tablet colour and appearance — so the reminder can say *"the white round tablet"* instead of only a drug name. |
| English-only instructions | Every medicine is explained in **English, Hindi and Telugu** — localized fields and full spoken scripts are generated at extraction time, in the patient's profile language. |
| Forgotten / untracked doses | Each dose becomes a tracked notification. The patient taps **Taken / Not Taken**, or **Snoozes** it to a new time. Missed doses stay visible instead of disappearing. |
| Reminders disconnected from routine | Reminders are scheduled into **morning / afternoon / evening slots computed from the patient's own breakfast, lunch and dinner times**, with food instructions ("after food") built into every reminder. |
| Caregivers are blind | Adherence is recorded per dose and rolled up into **monthly analytics** (taken vs missed), giving a factual history instead of guesswork. |
| Text reminders don't work for everyone | Reminders are **spoken aloud with Sarvam AI TTS** in the patient's language, with warm, elderly-friendly scripts ("It is time to take your medicine…"). Audio is cached in cloud storage, so repeat reminders are instant and free of API calls. |
| AI hallucinating on wrong photos | A **medical-image gate** in the extraction prompt: if a photo doesn't show a medicine or is unreadable, the system returns no medicines instead of inventing details. |

## What it does

- **Scan any medicine** — Capture a photo from the camera or pick from the gallery (strips, blister packs, boxes, bottles, labels, prescriptions).
- **AI extraction** — Gemini (multimodal) extracts the medicine name, strength, tablet colour/appearance, purpose, dosage, duration, food instruction, when to take it and when *not* to take it — plus a spoken script in all 3 languages.
- **Reminders tied to meals** — Morning / afternoon / evening slots based on the patient's own breakfast, lunch and dinner times.
- **Voice reminders in 3 languages** — Sarvam AI TTS (`bulbul:v4-flash`) speaks each reminder; audio is generated once and cached by script hash.
- **Taken / Not Taken / Snooze** — Every dose is confirmed or rescheduled; nothing is silently lost.
- **Adherence analytics** — Monthly and overall medicine-taking analytics for the dashboard.
- **Cloud sync** — Medicine photos and voice files live in Supabase Storage, so extraction also works on photos already stored in the cloud.

## Architecture

```mermaid
flowchart TB
    subgraph Client["Flet Mobile App — Android-first"]
        UI["Screens<br/>Launcher · Language · Login · Profile<br/>Home · Medicine Finder"]
        CS["Client Services<br/>API client · i18n (EN/HI/TE)<br/>Notification queue & presenter<br/>Local images · Local voice"]
        UI --> CS
    end

    subgraph Backend["FastAPI Backend"]
        R["Routes<br/>/auth · /registration<br/>/images · /notifications"]
        S["Services<br/>Gemini service · Information extraction<br/>Voice service · Auth service · Supabase storage"]
        D["Database layer<br/>db.py · schemas.py (Pydantic)"]
        R --> S
        R --> D
        S --> D
    end

    subgraph External["External services"]
        G["Google Gemini<br/>multimodal extraction"]
        SA["Sarvam AI<br/>TTS — bulbul:v4-flash"]
        SB[("Supabase PostgreSQL")]
        SS[("Supabase Storage — S3<br/>medicine-images · medicine-voices")]
        SQ[("SQLite<br/>local fallback")]
    end

    CS -->|"HTTPS + JWT (24h)"| R
    S --> G
    S --> SA
    S --> SS
    D --> SB
    D -.->|"when no DB URL configured"| SQ
```

### How a scan becomes a spoken reminder

```mermaid
sequenceDiagram
    actor P as Patient
    participant A as Flet App
    participant B as FastAPI Backend
    participant G as Gemini
    participant DB as Database
    participant ST as Supabase Storage

    P->>A: Photograph medicine (camera / gallery)
    A->>B: POST /images/register, upload photo
    B->>ST: Store image bytes
    A->>B: POST /images/extract-local
    B-->>A: 202 Accepted (background job)
    B->>G: Extract medicines + voice scripts (EN/HI/TE)
    G-->>B: Structured medicine JSON
    B->>DB: Save medicines, create meal-slot notifications
    A->>B: GET /images/extract-status (poll)
    B-->>A: done — N medicines found
    Note over A,B: Later, at the meal-time slot…
    A->>B: POST /notifications/voice
    B-->>A: Spoken reminder audio (Sarvam TTS, cached)
    A->>P: Plays voice reminder aloud
    P->>A: Tap Taken / Not Taken / Snooze
    A->>B: POST /notifications/respond or /snooze
    B->>DB: Record adherence
```

### Data model

```mermaid
erDiagram
    USERS ||--o{ MEDICINE_IMAGES : uploads
    USERS ||--o{ EXTRACTED_MEDICINES : owns
    USERS ||--o{ NOTIFICATIONS : receives
    EXTRACTED_MEDICINES ||--o{ NOTIFICATIONS : schedules
    EXTRACTED_MEDICINES ||--o{ TTS_AUDIO_CACHE : "spoken as"

    USERS {
        string phone_number PK
        string language_preference
        string breakfast_time
        string lunch_time
        string dinner_time
    }
    MEDICINE_IMAGES {
        int id PK
        string scan_id
        string file_path
        string source
    }
    EXTRACTED_MEDICINES {
        int id PK
        string name
        string strength
        string dosage
        string food_instruction
    }
    NOTIFICATIONS {
        int id PK
        string scheduled_time
        string status "pending / taken / not_taken"
    }
    TTS_AUDIO_CACHE {
        string cache_key PK
        string language
        string file_path
    }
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
| Auth | Phone-number based, JWT (HS256, 24-hour tokens); every image/medicine/notification query is scoped to the token's phone number |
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

## Design principles

- **Mobile-first, phone-only thinking** — portrait screens, large touch targets, one task per screen; the web build is only a local preview.
- **Elderly-first language** — short sentences, no medical jargon, the medicine described by how it *looks* (colour, shape) as well as by name.
- **Never guess on medical data** — non-medical or unreadable photos return an empty result, not a hallucinated medicine.
- **Works with weak infrastructure** — SQLite fallback when no database URL is configured, local image/voice handling when cloud storage is absent, and cached TTS audio so reminders don't depend on a live API call every time.
- **One theme source of truth** — all colours, spacing and typography come from `frontend/theme.py` tokens (white light mode), so the whole app stays visually consistent.

## Current status / roadmap

Working today: phone + JWT auth, 3-language registration and UI, camera/gallery medicine scanning, Gemini extraction with localized fields and voice scripts, meal-slot reminders with Taken/Not Taken/Snooze, Sarvam voice reminders with caching, adherence analytics, Supabase Postgres + Storage with SQLite/local fallbacks.

Planned (placeholder modules already in the tree): on-device prescription OCR (`backend/services/prescription_ocr.py`), medicine detection and matching services (`medicine_detection.py`, `medicine_matching.py`), medication safety verification (`safety_verification.py`), and the caregiver, prescription-review and reminders screens (`frontend/screens/`). The `ai_models/` and `datasets/` folders are reserved for those model artifacts.
