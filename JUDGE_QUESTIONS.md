# MediDrishti AI — Judge Questions & Answers (32 Q&A)

---

### Motivation & Problem Understanding

**Q1. Why did you choose this project?**
**A:** We observed that elderly family members frequently struggle to read tiny English print on medicine strips and often confuse morning, afternoon, and night tablets or whether to take them before or after food. We wanted to build a practical, everyday solution using just a smartphone.

**Q2. What exact problem does MediDrishti AI solve?**
**A:** It solves medication confusion and missed doses caused by unreadable labels, language barriers, complex schedules, and lack of accessible reminders—especially for elderly, low-literacy, or visually impaired users.

**Q3. Who are your primary target users?**
**A:** Senior citizens managing daily medications, visually impaired or low-literacy patients who benefit from spoken audio, regional-language speakers (Hindi and Telugu), and family caregivers monitoring adherence.

**Q4. Why are existing alarm or reminder apps not enough?**
**A:** Standard alarms only play a generic tone and require users to manually type medicine names, dosages, and times. MediDrishti AI automates reading from a photo, translates into regional languages, aligns with meal times, speaks the medicine details, and tracks monthly adherence.

**Q5. What makes your solution genuinely innovative?**
**A:** It unifies five capabilities in one mobile flow: camera-based AI medicine recognition, simultaneous 3-language output (English, Hindi, Telugu), meal-relative scheduling, spoken regional voice-overs followed by an insistent chime, and cloud-backed adherence analytics.

---

### How the Prototype Works

**Q6. How does the prototype work from start to finish?**
**A:** The user registers with their phone number, sets their preferred language and meal times (Breakfast, Lunch, Dinner), scans or uploads medicine photos, triggers AI analysis to extract details and schedules, receives spoken voice + bell reminders at dose times, and views monthly compliance on the Dashboard.

**Q7. What happens if the user scans a non-medicine photo, like a random object or selfie?**
**A:** The AI extraction prompt includes a strict medical-image verification gate. If an image does not contain a genuine medicine strip, box, bottle, label, or prescription, it returns an empty list without inventing any medicine details.

**Q8. What if a medicine strip does not have a timing printed on it?**
**A:** When timing is printed or handwritten on the packaging, the system aligns it to the user's meal times. When no timing is printed on an identified medicine, the AI provides a standard clinical timing estimate aligned with the user's meals while clearly noting it is a typical schedule to confirm with a doctor.

**Q9. Why do you align reminders with Breakfast, Lunch, and Dinner times instead of fixed universal times?**
**A:** Every household has a different daily routine, and most medicines are prescribed relative to meals (before/after food). Using each user's personal meal schedule makes reminders natural and accurate to their lifestyle.

**Q10. How does the reminder alert get the user's attention?**
**A:** When a dose is due, the app triggers a notification, plays the spoken medicine voice-over in the user's selected language (stating name, strength, color, purpose, timing, food instruction, and warning), and then rings a repeating chime until the user taps **Taken**, **Not Taken**, or **Snooze**.

**Q11. What happens if a user misses a reminder or cannot take it right away?**
**A:** They can tap **Snooze** to reschedule that dose for later today, or if it is marked **Not Taken**, it appears in the **Missed Today** recovery section on the Home screen so they can still take it and mark it **Taken**.

**Q12. What happens if the user switches languages later?**
**A:** During initial analysis, the AI generates all descriptive card fields and spoken scripts in English, Hindi, and Telugu at once. Switching languages in Profile updates all medicine cards immediately without making extra AI extraction calls.

---

### Technology & Design Choices

**Q13. Why did you build a mobile-first Android app instead of a desktop web app?**
**A:** Elderly users and patients carry their phones everywhere and need instant camera access, pocket audio reminders, and touch-friendly buttons—not a desktop browser.

**Q14. Why did you choose these specific AI and voice technologies?**
**A:** Multimodal Vision-Language AI handles both printed packaging and handwritten pharmacy notes while producing structured multilingual output in a single request. Neural Text-to-Speech provides clear, natural Indian-language voices in English, Hindi, and Telugu tailored for elderly comprehension.

**Q15. Why did you store images and voice files in cloud object storage in addition to local phone storage?**
**A:** If a user loses their phone, switches devices, or reinstalls the app, local-only files would be lost. Cloud object storage preserves both medicine photos and synthesized voice files, while local caching keeps previews and playback fast and avoids re-generating the same voice audio.

**Q16. Why did you include both Light Mode and Dark Mode?**
**A:** High-contrast white Light Mode is ideal in bright daylight, while Dark Mode reduces eye strain at night when checking evening or bedtime medicines.

**Q17. How did you design the interface specifically for elderly users?**
**A:** We used large, clear typography, high-contrast colors, simple 5-tab bottom navigation (Home, Gallery, Dashboard, Medicines, Profile), minimal typing, icon-supported status indicators, and spoken voice guidance.

**Q18. What does the Dashboard / Analytics tab show?**
**A:** It shows a circular monthly adherence gauge, counts for Taken, Missed, and Pending doses, an All-Time (Ever) adherence summary, a 7-day stacked bar chart, and a per-medicine adherence breakdown.

---

### Testing, Challenges & Limitations

**Q19. How did you test the prototype?**
**A:** We tested the prototype through end-to-end mobile workflows on Android (registration, camera/gallery scanning, AI extraction, multilingual voice playback, snooze/taken/not-taken flows, cloud sync, light/dark themes, and dashboard updates) alongside an automated backend and service test suite.

**Q20. What were the biggest technical or design challenges you faced?**
**A:** Three main challenges: (1) preventing AI hallucinations on unclear packaging, (2) handling Android background/lock-screen notification and audio restrictions, and (3) configuring cloud media storage and non-ASCII UTF-8 text persistence for Hindi and Telugu scripts.

**Q21. What are the current limitations of your prototype?**
**A:** Initial AI analysis and first-time voice synthesis require internet access; currently three languages (English, Hindi, Telugu) are supported; severely blurry images need retaking; and strict Android battery-saving/Doze modes can restrict background voice playback until unrestricted battery permissions or a native foreground alarm service are used.

**Q22. Does the app work offline?**
**A:** Once medicines are analyzed and their photos/voice files are cached on the phone, viewing cached photos and playing cached voices works locally; however, new scans, syncing responses, and first-time voice downloads require internet connectivity.

**Q23. How do you ensure the AI does not invent wrong medicine details?**
**A:** We enforce strict extraction rules requiring exact brand names and numeric strengths as printed, returning null for unclear visual attributes (such as tablet color when sealed inside an opaque strip), and advising doctor confirmation whenever timing is estimated.

**Q24. What happens if the internet or AI service is temporarily slow or busy?**
**A:** Extraction runs asynchronously with status polling so the app stays responsive without freezing, and users can retry cleanly if an external AI service experiences a temporary demand spike.

---

### Real-World Deployment, Cost & Future Scope

**Q25. Can this prototype be deployed in real-world environments today?**
**A:** Yes. The backend is already hosted on the cloud with a managed cloud database and cloud storage buckets, and the mobile app is packaged as a standalone installable Android APK.

**Q26. How can this solution be scaled to thousands of users?**
**A:** Because user profiles, schedules, and media are stored in scalable cloud PostgreSQL and S3-compatible object storage—and voice audio is cached so identical scripts are not re-synthesized—the architecture scales cleanly with user growth.

**Q27. What is the estimated cost of running this prototype?**
**A:** There is **zero hardware cost** since it runs on existing smartphones. During prototype development and small-scale testing, cloud database, object storage, and AI/TTS usage stay within low-cost/free-tier developer limits, with per-user cost driven mainly by one-time scan extraction and cached voice generation.

**Q28. How do you protect user privacy and medical data?**
**A:** Access is authenticated per user via phone-based tokens, media buckets are kept private rather than publicly browsable, and each user can only view or delete their own images, medicines, and adherence records.

**Q29. What is your future scope for the next version?**
**A:** Adding a native Android foreground alarm service for guaranteed lock-screen wakeups and voice playback even when the app is closed, expanding to more Indian languages (Tamil, Kannada, Marathi, Bengali), adding caregiver missed-dose alerts, refill reminders, and exportable doctor reports.

**Q30. How could pharmacies or hospitals use MediDrishti AI?**
**A:** Clinics and pharmacies could help patients scan their dispensed medicines right at the counter so elderly patients leave with pre-loaded, meal-aligned voice reminders in their native language.

**Q31. What social impact do you expect from this project?**
**A:** Improved medication adherence, fewer accidental dosage errors, greater independence for senior citizens, and reduced daily stress for working family caregivers.

**Q32. If you had one more month, what single feature would you build first?**
**A:** A native Android foreground alarm module paired with caregiver SMS/app alerts when a critical dose goes unconfirmed, ensuring maximum reliability even on heavily battery-restricted phones.
