# MediDrishti AI — Presentation Speech (5–7 Minutes)

**Target Duration:** ~6 minutes (approx. 800–900 words at a calm, clear speaking pace)  
**Delivery Tip:** Speak warmly, pause briefly after key questions, and hold up your phone running **MediDrishti AI** during the demo section.

---

## Slide-by-Slide Speaking Notes & Full Script

### [0:00 – 0:30] Slide 1: Title Slide
> "Good morning/afternoon, respected judges and evaluators. Today I am excited to present **MediDrishti AI** — *See Your Medicine Clearly. Hear It in Your Language. Never Miss a Dose.*
>
> MediDrishti AI is an intelligent, mobile-first medication assistant and voice-guided reminder prototype designed specifically for elderly patients, visually impaired users, and regional-language households."

### [0:30 – 1:15] Slide 2 & 3: Introduction & Problem Statement
> "Let me start with a simple everyday problem we have all seen at home. Look at a typical medicine blister strip—the text is tiny, often printed only in English, and the instructions on whether to take it before or after food are easy to forget.
>
> For elderly parents or grandparents managing three or four tablets a day, this creates real anxiety and health risk: taking the wrong tablet, taking it at the wrong time, or missing doses altogether. Existing phone alarm apps only ring a generic tone—they still expect an elderly user to manually type long medicine names and set multiple alarms. That is why we built MediDrishti AI."

### [1:15 – 1:55] Slide 4 & 5: Objectives & Proposed Solution
> "Our primary objective was simple: **zero manual typing**. A user should only need to point their phone camera at a medicine strip or prescription, and the app should handle the rest.
>
> MediDrishti AI reads the medicine packaging using Vision-Language AI, extracts the name, strength, tablet color, purpose, food instructions, and safety warnings, and translates them into **English, Hindi, and Telugu**. It then aligns doses with the user's own Breakfast, Lunch, and Dinner times, speaks the instructions aloud using natural regional voice synthesis, and tracks monthly adherence."

### [1:55 – 2:55] Slide 6 & 7: Prototype Design & Technologies Used
> "Our prototype is designed from the ground up as a portrait Android mobile app with large touch targets, high contrast, and both **Light Mode** and **Dark Mode**.
>
> Under the hood, five key components work together seamlessly:
> - First, a mobile application interface for camera scanning, audio playback, and clean navigation across **Home, Gallery, Dashboard, Medicines, and Profile**.
> - Second, **Multimodal Vision-Language AI** to inspect medical images, filter out non-medical photos, and prepare multilingual cards and spoken scripts.
> - Third, **Neural Text-to-Speech** to convert those scripts into natural English, Hindi, and Telugu voice audio.
> - Fourth, a **Cloud Database** for user profiles, schedules, and adherence logs.
> - And fifth, **Cloud Object Storage** paired with fast local caching, so medicine photos and voice files are never lost even if the user changes or resets their phone."

### [2:55 – 3:45] Slide 8 & 9: Development Process & Working Principle
> "Let me walk you through how the prototype works in five simple steps:
> 1. **Setup:** The user signs in with their phone number, picks their language—English, Hindi, or Telugu—and sets their meal timings.
> 2. **Scan:** They take a photo of a medicine strip or pick one from the gallery. It is cached locally and backed up to the cloud.
> 3. **Analyze:** The AI verifies the image, extracts factual details, and if no timing is printed on the strip, provides a standard clinical schedule aligned to the user's meals while advising doctor confirmation.
> 4. **Remind & Speak:** When a dose is due, the app notifies the user, plays the spoken medicine voice-over in their language, and rings a gentle repeating bell until they tap **Taken**, **Not Taken**, or **Snooze**.
> 5. **Track:** Every response updates the **Dashboard**, showing their monthly adherence percentage, a 7-day visual bar chart, and per-medicine progress."

### [3:45 – 4:45] Slide 10 & 11: Live Demonstration & Results
> "In our live prototype—packaged as an installable Android APK—you can see all five tabs working together:
> - In **Profile**, we configure meal times and toggle Light or Dark mode.
> - In **Gallery**, we scan a strip and tap **Analyze Medicines**.
> - In **Medicines**, the card appears in the user's chosen language with a **Listen** button that plays the regional voice-over.
> - On **Home**, Morning, Afternoon, and Evening schedules are organized cleanly, and any missed doses from earlier today are highlighted for quick recovery.
> - And on the **Dashboard**, the circular adherence gauge, 7-day stacked bars, and per-medicine bars give an instant health summary.
>
> Through testing, we verified end-to-end cloud syncing, multilingual card switching without extra AI calls, voice caching to avoid duplicate synthesis, and automated test validation."

### [4:45 – 5:35] Slide 12 & 13: Advantages, Limitations & Future Scope
> "The biggest advantage of MediDrishti AI is accessibility at zero extra hardware cost—it runs on a standard smartphone and empowers elderly users and families in regional languages.
>
> Looking honestly at our current limitations: initial AI extraction and first-time voice generation require internet access, the prototype currently supports three languages, and strict Android battery-saving modes can delay background spoken audio unless unrestricted battery permissions or a native foreground alarm service are used.
>
> For our future scope, we plan to add a native Android foreground alarm service for guaranteed lock-screen speech, expand to more Indian languages, add caregiver alerts when a dose is missed, and generate doctor-ready adherence reports."

### [5:35 – 6:00] Slide 14: Conclusion
> "To conclude: **MediDrishti AI** bridges the gap between complex medical packaging and everyday elderly care. Healthcare shouldn't fail because print is too small or instructions are in the wrong language. With MediDrishti AI, every patient can see clearly, hear clearly, and stay on track with every dose.
>
> Thank you—we would be happy to answer your questions."
