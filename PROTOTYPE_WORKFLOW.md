# MediDrishti AI — Prototype Workflow & Functional Architecture

This document presents the high-level functional architecture, user journey, reminder lifecycle, and cloud-hybrid workflow of **MediDrishti AI** without implementation or code-level details.

---

## 1. High-Level Prototype Architecture

```mermaid
flowchart LR
    U["Patient / Elderly User"] --> APP["MediDrishti AI Mobile App (Android)"]
    APP --> CAM["Phone Camera / Gallery"]
    APP --> AUTH["Profile & Meal Timing Setup"]
    APP --> AUDIO["Voice & Bell Alarm Player"]
    APP --> DASH["Monthly Adherence Dashboard"]

    APP <--> CLOUD["Cloud Orchestration Server"]
    CLOUD <--> AI["Multimodal Vision-Language AI (Extraction & Translation)"]
    CLOUD <--> TTS["Neural Text-to-Speech (English / Hindi / Telugu)"]
    CLOUD <--> DB["Cloud Database (Profiles, Schedules, Analytics)"]
    CLOUD <--> BUCKET["Cloud Media Storage (Photos & Voice Files)"]
```

---

## 2. End-to-End User Workflow (Scan to Adherence)

```mermaid
flowchart TD
    S1["1. Select Language (English / Hindi / Telugu)"] --> S2["2. Phone Sign-In & Meal Times (Breakfast, Lunch, Dinner)"]
    S2 --> S3["3. Capture or Pick Medicine Strip / Prescription Photo"]
    S3 --> S4["4. Save Photo Locally & Back Up to Cloud Storage"]
    S4 --> S5["5. Tap Analyze Medicines"]
    S5 --> S6{"Valid Medical Image?"}
    S6 -- "No" --> S7["Show Empty / Retry Message (Zero Hallucination)"]
    S6 -- "Yes" --> S8["Extract Name, Strength, Color, Purpose, Food & Safety Rules"]
    S8 --> S9["Align Timing with User Meals & Generate 3-Language Voice Scripts"]
    S9 --> S10["Synthesize Spoken Audio & Cache in Cloud + Phone"]
    S10 --> S11["Display Medicine Cards & Morning/Afternoon/Evening Schedule"]
    S11 --> S12["Trigger Scheduled Reminder (Notify -> Voice-Over -> Bell)"]
    S12 --> S13{"User Action"}
    S13 -- "Taken" --> S14["Mark Taken & Update Monthly Dashboard"]
    S13 -- "Not Taken" --> S15["Mark Missed Today (Recoverable on Home)"]
    S13 -- "Snooze" --> S16["Reschedule Reminder Later Today"]
```

---

## 3. Smart Reminder & Voice Execution Flow

```mermaid
sequenceDiagram
    participant Sched as Daily Schedule (Morning / Afternoon / Evening)
    participant App as MediDrishti AI App
    participant Cache as Local Cache / Cloud Voice Storage
    participant User as Patient

    Sched->>App: Dose time reached
    App->>User: Show reminder alert (Dialog or System Notification)
    App->>Cache: Retrieve spoken voice file in user's language
    Cache-->>App: Voice audio ready
    App->>User: Play spoken medicine guidance once
    App->>User: Ring repeating reminder bell
    alt User taps Taken
        User->>App: Confirm Taken
        App->>Sched: Stop bell & update adherence stats
    else User taps Snooze
        User->>App: Pick snooze duration
        App->>Sched: Stop bell & reschedule for later today
    else User taps Not Taken
        User->>App: Confirm Not Taken
        App->>Sched: Stop bell & show under Missed Today on Home
    end
```

---

## 4. Hybrid Cloud + Local Media Sync Flow

```mermaid
flowchart LR
    UP["New Medicine Photo / Voice"] --> LOC["Fast Local Phone Cache"]
    UP --> CLD["Cloud Media Bucket"]
    NEWPHONE["New Phone / Reinstall"] --> CHECK{"Cached on Phone?"}
    CHECK -- "Yes" --> INSTANT["Load Instantly from Phone"]
    CHECK -- "No" --> FETCH["Download from Cloud Bucket"]
    FETCH --> SAVE["Save to Phone Cache for Future Use"]
```

---

## 5. Five-Tab Mobile UX Structure

| Bottom Tab | Primary Purpose | Key User Actions |
| :--- | :--- | :--- |
| **Home** | Daily medication hub | View Morning / Afternoon / Evening doses, change today's time, recover Missed Today doses |
| **Gallery** | Medicine photo manager | Scan via camera, upload from gallery, delete photos, tap **Analyze Medicines** |
| **Dashboard** | Adherence analytics | View monthly adherence gauge, All-Time summary, 7-day stacked bars, per-medicine progress |
| **Medicines** | Multilingual medicine cards | Read extracted details in English/Hindi/Telugu, tap **Listen** for voice-over, delete medicine |
| **Profile** | Personalization & settings | Update name, age, gender, language, meal timings, toggle Light/Dark mode, sign out |
