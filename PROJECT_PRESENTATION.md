# MediDrishti AI — Prototype Project Presentation

---

## 1. Title Slide

- **Project Name:** **MediDrishti AI**
- **Tagline:** *See Your Medicine Clearly. Hear It in Your Language. Never Miss a Dose.*
- **Team / Presenter:** Ruhika Naga Pranavi Kona *(add additional team members if applicable)*
- **Institution:** *[Insert College / Institution Name]*
- **Recommended Visual:** MediDrishti AI logo centered on a clean white/purple card alongside a mobile phone mockup showing a medicine scan card, multilingual voice playback icon, and daily meal-aligned reminder schedule.

---

## 2. Project Introduction

- **What is the project?**
  - **MediDrishti AI** is a mobile-first, AI-powered medication assistant and smart voice reminder prototype built for Android smartphones.
- **What does it do?**
  - Converts photos of medicine strips, blister packs, boxes, or prescriptions into clear, elderly-friendly guidance cards in **English, Hindi, and Telugu**.
  - Generates natural spoken voice instructions for each medicine and schedules **meal-aligned daily reminders** (Breakfast/Tiffin, Lunch, Evening/Dinner).
  - Tracks daily doses (**Taken**, **Missed/Not Taken**, **Snooze**) and visualizes **monthly and all-time adherence** on a built-in analytics dashboard.
- **Why is it needed?**
  - Millions of elderly patients and low-literacy or visually impaired users struggle to read tiny printed medicine labels, remember complex schedules, or understand English-only dosage instructions.
- **Intended Users:**
  - Elderly patients managing multiple daily medications.
  - Visually impaired or low-literacy individuals who rely on spoken audio over tiny print.
  - Family caregivers and rural/semi-urban patients preferring regional languages (**Hindi** and **Telugu** alongside **English**).
- **What makes it useful and innovative?**
  - Bridges **visual medicine recognition**, **regional voice synthesis**, **meal-relative scheduling**, **cloud backup**, and **adherence analytics** in a single, large-touch-target mobile experience.

---

## 3. Problem Statement

- **Real-World Problem:**
  - Medication non-adherence and dosage confusion are major everyday health risks, especially among senior citizens managing chronic conditions.
- **Who faces this problem?**
  - Elderly individuals living independently or with busy families, patients with poor eyesight, and non-English speakers trying to interpret medical packaging.
- **Why it is important to solve:**
  - Taking the wrong tablet, taking a dose at the wrong time relative to food, or forgetting doses reduces treatment effectiveness and can cause preventable health complications.
- **Current difficulties experienced:**
  - Tiny, low-contrast text on blister strips and boxes.
  - Difficulty remembering which pill is for what purpose and whether it is before or after food.
  - Language barriers when instructions are printed only in English.
  - Losing saved medicine photos or audio reminders if a phone is changed or reset.
- **Why existing solutions are insufficient:**
  - Standard phone alarms only ring a generic tone and require tedious manual typing of medicine names and times.
  - Most reminder apps lack camera-based medicine reading, regional Indian voice-overs, meal-aligned timing, and cloud-preserved media backups.

---

## 4. Objectives

- **Primary Objectives:**
  - Enable users to scan or upload medicine strip/prescription photos directly from their phone.
  - Automatically extract verified medicine details (name, strength, tablet/sheet color, purpose, food instructions, dosage, duration, and safety warnings).
  - Deliver clear spoken voice reminders in the user's chosen language (**English, Hindi, or Telugu**) before ringing an insistent alert chime.
- **Secondary Objectives:**
  - Align medication reminders automatically with each user's personal meal timings (Breakfast/Tiffin, Lunch, Dinner).
  - Provide a clear **Monthly & All-Time Adherence Dashboard** to monitor taken vs. missed doses.
  - Preserve medicine photos and generated voice audio securely in cloud storage so data is never lost when switching phones.
  - Support both **Light Mode** and **Dark Mode** for comfortable day/night viewing.
- **Expected Outcomes:**
  - A working Android mobile prototype where a patient can register once, scan medicines, hear instructions in their native language, respond to reminders, and review monthly adherence.
- **Intended Impact:**
  - Greater medication independence for elderly users, reduced dosage confusion, and better visibility for caregivers.

---

## 5. Proposed Solution

- **Our Approach:**
  - Replace manual data entry and generic beeping alarms with an **end-to-end visual-to-voice medication companion**.
- **How it solves the problem:**
  - The user simply snaps or picks photos of their medicines → AI reads the packaging, translates guidance into **English, Hindi, and Telugu** simultaneously, maps doses to the user's meal schedule, and creates spoken reminders.
- **Major Features:**
  - **One-Tap Phone Authentication & Personalized Meal Profile** (Name, Age, Gender, Language, Breakfast, Lunch, Dinner times).
  - **Camera & Gallery Medicine Scanning** with cloud + local hybrid image storage.
  - **Multilingual Medicine Cards** with instant language switching (English, Hindi, Telugu) without re-scanning.
  - **Spoken Voice Guidance + Bell Alerts** with **Taken**, **Not Taken**, and **Snooze** actions.
  - **Overdue / Missed Today Recovery** on the Home screen so missed doses aren't forgotten.
  - **Monthly & All-Time Adherence Analytics Dashboard** with per-medicine and 7-day visual charts.
  - **Light & Dark Theme Toggle** accessible from the top bar.
- **What makes it different:**
  - Combines **multimodal vision extraction + clinical timing estimation** (when timing isn't printed on a strip) + **regional neural voice-overs** + **meal-based scheduling** in one mobile app.
- **User Benefits:**
  - Zero typing required to set up medicines, easy-to-read cards, natural voice instructions, and peace of mind across devices.

---

## 6. Prototype Design and Architecture

- **Overall Prototype Design Philosophy:**
  - Mobile-first portrait layout with large touch targets, high-contrast typography, clear status colors (green for taken, red for missed, amber for pending), and white light mode paired with optional dark mode.
- **Major Functional Modules:**
  1. **Onboarding & Profile Module:** Language selection, phone login, and personal meal-timing setup.
  2. **Scan & Gallery Module:** Camera capture, gallery upload, thumbnail management, and cloud photo sync.
  3. **AI Understanding & Translation Module:** Validates medical images, extracts structured facts, estimates standard timing when unprinted, and prepares English/Hindi/Telugu cards and voice scripts.
  4. **Smart Reminder & Voice Module:** Schedules Morning/Afternoon/Evening reminders, plays spoken voice-over followed by a chime, and captures Taken/Not Taken/Snooze responses.
  5. **Adherence Analytics Module:** Aggregates monthly and all-time taken/missed statistics, 7-day stacked bars, and per-medicine progress.
- **Component Interaction & User Flow:**
  - User logs in → sets language and meal times → captures medicine photos → AI analyzes and saves medicines + schedules → app syncs voice audio and reminders → at dose time, notification + voice-over + bell alert trigger → user responds → Dashboard updates adherence metrics.
- **Recommended Visuals for Slide:**
  - Clean 5-block functional diagram + screenshots of Home, Gallery, Medicines, and Dashboard tabs in Light and Dark modes (see `PROTOTYPE_WORKFLOW.md` for ready Mermaid diagrams).

---

## 7. Components / Technologies Used

| Component / Technology | Purpose | Why It Is Used | Role in Prototype |
| :--- | :--- | :--- | :--- |
| **Cross-Platform Mobile UI Framework (Flet / Flutter)** | Builds the portrait Android mobile application | Enables clean mobile UI, camera access, audio playback, and native notifications from one codebase | Delivers all user screens, theme switching, and APK packaging |
| **Smartphone Hardware (Camera, Speaker, Storage, Alarm Scheduler)** | Captures medicine images, plays spoken reminders, and triggers alerts | Utilizes hardware already owned by every smartphone user—zero extra hardware cost | Input (photos), output (voice/bell), and local fast caching |
| **Multimodal Vision-Language AI (Gemini)** | Reads medicine strips/prescriptions and generates structured multilingual guidance | Accurately interprets complex packaging, handwritten notes, and translates into English, Hindi, and Telugu in one pass | Core intelligence engine turning images into structured cards and voice scripts |
| **Neural Text-to-Speech Engine (Sarvam AI)** | Converts extracted scripts into natural Indian-accented voice audio | Produces clear, elderly-friendly speech in English, Hindi, and Telugu | Generates spoken `.wav` guidance for every medicine |
| **Cloud Backend Service (FastAPI on Railway)** | Coordinates authentication, AI processing, scheduling, and analytics | Keeps heavy AI keys and logic secure off the phone and reachable from anywhere | Central orchestration and data hub |
| **Cloud Relational Database (Supabase PostgreSQL)** | Stores user profiles, extracted medicines, schedules, and adherence logs | Reliable, persistent cloud storage across sessions and devices | Powers daily schedules and monthly analytics |
| **Cloud Object Storage (Supabase S3 Buckets)** | Stores uploaded medicine images and synthesized voice files | Prevents loss of photos and avoids re-generating audio if a user switches or resets their phone | Durable cloud media backup paired with fast local phone cache |

---

## 8. Implementation / Development Process

1. **Initial Planning & Problem Analysis:**
   - Identified elderly medication confusion, tiny packaging print, language barriers, and missed doses as the core challenges.
   - Defined an elderly-first mobile UX with minimal typing and regional voice support.
2. **Design & Core Prototype Development:**
   - Designed centralized light/dark theme tokens, portrait navigation tabs (**Home, Gallery, Dashboard, Medicines, Profile**), and multilingual dictionaries (**English, Hindi, Telugu**).
3. **AI & Voice Integration:**
   - Connected camera/gallery image capture to multimodal AI extraction with medical-image validation and meal-aligned scheduling.
   - Integrated neural Text-to-Speech synthesis to generate spoken instructions per medicine.
4. **Notification, Cloud Storage & Analytics Integration:**
   - Implemented foreground reminder dialogs, native Android alarm notifications, snooze rescheduling, and "Missed Today" recovery.
   - Migrated database and media storage to cloud PostgreSQL and cloud object buckets with local caching.
   - Added the Monthly & All-Time Adherence Analytics Dashboard.
5. **Testing & Refinement:**
   - Tested end-to-end authentication, image upload/sync, background extraction, voice playback ordering (notify → voice-over → bell), theme switching, and automated unit/integration test suites.
6. **Final Prototype Preparation:**
   - Packaged installable Android APKs (`arm64-v8a`, `armeabi-v7a`, `x86_64`) and deployed the cloud backend for live demonstration.

---

## 9. Working Principle

**Step-by-Step Operation:**

1. **User Input:**
   - User signs in with their 10-digit phone number, selects their preferred language (English, Hindi, or Telugu), and sets Breakfast, Lunch, and Dinner times.
   - User takes a photo of a medicine strip/prescription or selects one from the phone gallery.
2. **Initial Processing:**
   - The image is saved locally for instant preview and securely backed up to cloud storage.
   - The user taps **Analyze Medicines** to start AI processing.
3. **Main Operation:**
   - The Vision-Language AI verifies it is a genuine medical image, extracts medicine name, strength, color, purpose, dosage, safety warnings, and aligns intake times with the user's meal timings (or provides a standard clinical estimate if unprinted).
   - It produces structured text in all 3 languages and spoken voice scripts, which the Text-to-Speech engine converts into `.wav` voice files cached in the cloud and on the phone.
4. **Output Generation:**
   - The **Medicines** tab displays clear cards with a **Listen** button; the **Home** tab lists today's Morning, Afternoon, and Evening schedules.
   - At the scheduled time, the app displays the reminder, speaks the medicine voice-over, and rings a gentle repeating bell until the user taps **Taken**, **Not Taken**, or **Snooze**.
5. **Final Result:**
   - Every response updates daily status and feeds into the **Dashboard** tab, showing monthly adherence percentage, 7-day visual bars, and per-medicine compliance.

*Practical Example:* A Telugu-speaking senior scans a "Dolo 650 mg" strip with Breakfast set to 8:00 AM → the app extracts the details, schedules a Morning reminder at 8:00 AM, speaks the guidance in Telugu when due, and records "Taken" in the monthly adherence chart.

---

## 10. Practical Demonstration / Use Cases

- **How to Introduce the Prototype:**
  - Start with a medicine strip in hand: *"Imagine an elderly parent who cannot read this tiny English label and keeps forgetting whether to take it before or after lunch. MediDrishti AI solves this in three taps."*
- **What to Demonstrate First:**
  - Show the clean **Light/Dark mode** toggle and **Language selection** (English / Hindi / Telugu).
- **Step-by-Step Live Demonstration Sequence:**
  1. Open **Profile** to show personalized meal timings (Breakfast, Lunch, Dinner).
  2. Open **Gallery** → tap **Add / Scan Photo** → capture or pick a medicine strip photo.
  3. Tap **Analyze Medicines** → show the extracted card in the **Medicines** tab (with tablet color, purpose, food instruction, safety warning).
  4. Tap **Listen** to play the spoken regional voice-over, and switch language in Profile to show instant card updates.
  5. Open **Home** → show Today's schedule (Morning / Afternoon / Evening), demonstrate changing a time or triggering/responding (**Taken / Not Taken / Snooze**).
  6. Open **Dashboard** → show the circular monthly adherence gauge, 7-day bar chart, and per-medicine breakdown.
- **Expected Output:**
  - Real-time medicine card generation, clear spoken audio in the chosen language, interactive reminder popup, and updated adherence metrics.
- **Real-World Use Cases:**
  - Senior citizens managing daily blood pressure, diabetes, or fever medications independently.
  - Family caregivers checking a parent's monthly adherence from the Dashboard.
  - Rural clinic patients receiving instructions in Telugu or Hindi.

---

## 11. Results and Analysis

- **What Has Been Achieved:**
  - Built a complete, working Android mobile prototype (`MediDrishti AI`) backed by a live cloud server, cloud PostgreSQL database, and cloud media buckets.
- **Prototype Functionality Verified:**
  - Phone-number authentication and persistent session handling.
  - Cloud-synced image upload, retrieval across devices, and deletion.
  - Multimodal AI extraction of medicine details with automatic multilingual generation (`en`, `hi`, `te`).
  - Neural TTS `.wav` voice synthesis with cloud + local caching to avoid redundant synthesis.
  - Meal-aligned daily notification scheduling, Taken/Not Taken/Snooze updates, and overdue missed-today tracking.
  - Monthly & All-Time Adherence Dashboard with visual progress ring and 7-day stacked bars.
  - Automated backend and integration test suite passing (`21 passed` in the verified test run) and installable Android APKs built.
- **Testing Observations:**
  - Hybrid local + cloud caching keeps gallery previews and voice playback responsive while preserving user data across phone changes.
  - When medicine packaging omits explicit timing, clinical timing estimation avoids blank schedules while advising doctor confirmation.
- **Comparison with Existing Approach:**
  - *Traditional Phone Alarms:* Require manual typing, offer no medicine details, no regional spoken instructions, and no adherence analytics.
  - *MediDrishti AI Prototype:* Automates extraction from a photo, speaks medicine details in 3 languages, aligns with meal times, and tracks monthly compliance.

---

## 12. Advantages and Applications

- **Major Benefits:**
  - **Zero Manual Typing:** Snap a photo instead of typing complex drug names.
  - **Elderly & Accessibility Friendly:** Large touch targets, high-contrast light/dark modes, and natural voice-overs.
  - **Multilingual Inclusivity:** Supports English, Hindi, and Telugu out of the box.
  - **Data Durability:** Cloud backup protects images, schedules, and voice files even if a phone is lost.
- **Who Benefits:**
  - Senior citizens, visually impaired patients, chronic-care patients, and family caregivers.
- **Practical Applications & Sectors:**
  - **Home Elderly Care:** Daily personal medication management.
  - **Community Clinics & Pharmacies:** Helping patients understand prescriptions in local languages.
  - **Telehealth & Chronic Care Programs:** Tracking patient medication adherence trends over time.
- **Social & Economic Impact:**
  - Reduces preventable medication errors, improves treatment adherence, lowers caregiver burden, and requires no specialized hardware beyond a standard smartphone.

---

## 13. Limitations and Future Scope

- **Current Prototype Limitations (Honest Assessment):**
  - Requires an internet connection for initial AI image analysis, first-time voice synthesis, and cloud syncing (already-cached images and voices work locally).
  - Supported languages are currently **English, Hindi, and Telugu**.
  - On strict Android devices/OS versions (e.g., aggressive battery optimization or Doze mode), background spoken audio while the screen is completely locked can be delayed until permissions/unrestricted battery are granted or until a native Android foreground alarm service is added.
  - AI extraction depends on image clarity; severely blurred or damaged strips may require retaking the photo.
- **Challenges Faced:**
  - Handling background audio reliability across Android lock-screen/Doze restrictions.
  - Ensuring zero fabricated details when packaging lacks printed instructions.
  - Managing cloud media storage configuration and signature validation.
- **Future Enhancements & Scaling:**
  - **Native Android Foreground Alarm Service:** Guaranteed wake-screen and spoken `.wav` playback even when the app is completely closed or locked.
  - **More Regional Languages:** Expanding beyond English, Hindi, and Telugu to Tamil, Kannada, Marathi, Bengali, and others.
  - **Caregiver Alerts & Family Sync:** Notify a family member if a critical dose is missed.
  - **Refill & Expiry Alerts:** Warn patients before a medicine strip runs out or expires.
  - **Doctor / Pharmacy Portal:** Share monthly adherence reports directly during checkups.

---

## 14. Conclusion

- **Summary:**
  - **MediDrishti AI** addresses the critical everyday challenge of medication confusion and missed doses among elderly and non-English-speaking patients.
  - By combining **camera-based AI medicine recognition**, **meal-aligned scheduling**, **multilingual voice guidance (English, Hindi, Telugu)**, **cloud media backup**, and **monthly adherence analytics**, the prototype transforms any standard smartphone into an accessible healthcare companion.
  - The system has been built, verified, and packaged as a working Android prototype ready for real-world demonstration.
- **Strong Final Statement:**
  - *"Healthcare shouldn't fail because print is too small or instructions are in the wrong language—MediDrishti AI lets every patient see clearly, hear clearly, and stay on track with every dose."*
