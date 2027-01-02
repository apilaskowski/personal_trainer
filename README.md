# Personal Trainer — Hevy Smart Guidance

An intelligent, low-friction mobile dashboard connected to your **Hevy Pro** workout logs. It tracks individual muscle recovery windows and rolling volume trends to answer one simple question before every session: **"What should I train today?"**

Hosted 100% read-only on GitHub Pages. Zero servers, zero host computer exposure, and zero manual maintenance.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    subgraph Cloud["1. External Data Source"]
        A["Hevy Pro API\n(api.hevyapp.com/v1/workouts)"]
    end

    subgraph CI["2. GitHub Actions Automation"]
        B["Manual Post-Workout Sync (workflow_dispatch)\n& On-Push Trigger"]
        C["Python Engine\n(HEVY_API_KEY)"]
        B --> C
        A --> C
        C --> D["Muscle-Specific Recovery Math\n(24h / 36h / 48h / 72h)"]
        C --> E["Configurable Rolling Volume Windows (7d / 6d / 5d)\n(1.0 Primary / 0.5 Secondary Sets)"]
        D & E --> F["Build Static Site (public/data.json)"]
    end

    subgraph Hosting["3. Read-Only Hosting & Mobile UX"]
        F --> G["Deploy to GitHub Pages (gh-pages)"]
        G --> H["📱 Mobile PWA / Web App\n(Light Theme • Zero Login Friction)"]
    end
```

---

## 🧠 Core Engine & Logic Specification

### 1. Independent Muscle-Specific Recovery Model
* **No rigid workout splits**: You train intuitively on energy levels, but each muscle group tracks its own independent recovery clock based on muscular size and fatigue profiles.
* **Per-Muscle Recovery Thresholds**:
  * 🦵 **72 Hours**: Quads, Hamstrings
  * ⏱️ **48 Hours**: Upper Chest, Mid / Lower Chest, Lats, Upper / Mid Back, Lower Back, Triceps, Glutes, Calves, Hip Adductors, Hip Abductors
  * 💪 **36 Hours**: Biceps
  * ⚡ **24 Hours**: Front Delts, Side Delts, Rear Delts, Abs, Obliques
* **Two-Axis Biological Soreness & Weekly Quota Model**:
  * **Axis 1 — Biological Soreness (Color Hue, never overwritten by quota)**:
    * 🟢 **Fresh** ($\text{hours} \ge \text{threshold}$): Biologically 100% recovered.
    * 🟡 **Recovering** ($\text{threshold}/2 \le \text{hours} < \text{threshold}$): Intermediate recovery in progress.
    * 🔴 **Resting** ($\text{hours} < \text{threshold}/2$): Recently trained; muscle soreness / rest window active.
  * **Axis 2 — Weekly Volume Progress (Unified `///` Hatch + `70%` Shade Across Body Map & Progress Bars)**:
    * **Priority (`< 70%` of weekly target)**: Renders in **Deep Green** (`#16a34a`) when Fresh on both the Body Map and progress bars so high-need targets stand out immediately.
    * **Nearly Done (`70% – 99%` of weekly target)**: Crosses the `70%` milestone tick on progress bars and shifts to **Soft Mint** (`#86efac`) when Fresh.
    * **Goal Met (`100%+`, `deficit = 0`)**: Overlaid with a **diagonal white stripe hatch (`///`)** over *any* soreness color on both the Body Map and progress bars ("crossed off for the week", even right after a session when the muscle is still 🔴 Resting), while completed cards step back onto a calm neutral slate surface.
* *Example scenario*: Smashing `10/10` Mid / Lower Chest sets puts Mid / Lower Chest into 🔴 **Resting + `///` Goal Met** (sore right now, weekly target crossed off), while untrained Upper Chest (`0/6`) and Glutes (`0/6`) glow solid 🟢 **Fresh (Deep Green)**.

### 2. Primary & Secondary Muscle Set Weighting
* Exercises fetched from Hevy's official database are anatomically weighted:
  * **Primary Target Muscle**: Receives **1.0 set** credit.
  * **Secondary / Synergist Muscles**: Receive **0.5 set** credit (e.g. 3 sets of Flat Bench Press gives 3.0 Mid / Lower Chest sets, 1.5 Front Delts sets, and 1.5 Triceps sets).
* Both primary and secondary muscle engagements update their respective recovery clocks.

### 3. Configurable Rolling Volume Windows (`7d`, `6d`, `5d`)
* Instead of resetting on arbitrary calendar Mondays, volume is evaluated in a day-indexed lookup table (`sets_by_days`, configured via `TRACKED_WINDOWS_DAYS = [7, 6, 5]` in `src/config.py`):
  * **Primary `7d` Window**: Drives hero priority recommendations, primary deficits, and full recovery cards.
  * **Secondary `6d` & `5d` Windows**: Displayed as compact cards with per-window biological soreness badges (`Fresh`, `Recovering`, `Resting`), slim soreness-matched progress bars (`///` hatched + `✓` when goal met), and dynamic priority re-sorting so you can immediately spot which muscles drop back into deficit over the next 24–48 hours.
* **Volume Deficit**:
  $$\text{Deficit} = \max(0, \text{Weekly Target Sets} - \text{Completed Sets in Last 7 Days})$$

### 4. "What to Train Today" Priority Algorithm
1. **Filter**: Identify all muscles that are biologically 🟢 **Fresh** and still have remaining weekly volume (`deficit > 0`).
2. **Sort**: Rank fresh incomplete muscles by their **Volume Deficit** (highest deficit = highest training priority).
3. **Recommend**: Output the top 2–4 priority muscles as **"Today's Focus"**.

---

## 🎨 UI/UX Design (Light Theme)

* **Design Aesthetic**: Minimalist, clean, high-contrast light theme inspired by Apple Health and Linear.
* **Palette**:
  * Background: Pure white & soft slate (`#f8fafc`).
  * Typography: Deep navy/slate (`#0f172a`).
  * Badges: Vibrant green (`#10b981`), amber (`#f59e0b`), and blue accents.
* **Key Screen Sections**:
  1. **Top Recommendation Hero Card**: Actionable headline (e.g. *"Today's Focus: Quads, Lats, Mid / Lower Chest, Rear Delts"*).
  2. **Dynamic Window Toggle**: Quick switch across configured rolling windows (**`7d`** full status cards, plus **`6d`** and **`5d`** compact status & progress cards re-sorted per window).
  3. **Interactive Two-Axis Muscle Body Map (`Front | Back`, Swipeable on Mobile)**: Symmetrical Front and Back SVG anatomy diagrams in a touch-swipeable horizontal carousel synchronized with the `Front | Back` toggle, encoding **Soreness by color** (`Fresh` Deep Green / Soft Mint, `Recovering` Amber, `Resting` Red) and **100% Weekly Goal Met by a diagonal hatch (`///`)**; tapping any muscle opens a popup sheet showing exercises performed (name, date, and set count) with direct links to Hevy.
  4. **Muscle Readiness & Goal Grid**: Real-time clickable cards displaying last trained time, status badge, and fractional set progress.
  5. **Recent Workouts Log**: Clickable recent Hevy sessions (`https://hevy.com/workout/<id>`) that deep-link straight into the native Hevy app on iOS/Android (or Hevy web on desktop).

---

## 🌐 Live Web App & Mobile Access

The dashboard syncs on demand via GitHub Actions (`Run workflow` after training) while recovery clocks and rolling windows advance live in your browser:

👉 **[https://apilaskowski.github.io/personal_trainer/](https://apilaskowski.github.io/personal_trainer/)**

### Add to Mobile Home Screen:
* **iPhone (Safari)**: Open the URL → tap Share → tap **"Add to Home Screen"**.
* **Android (Chrome)**: Open the URL → tap the `⋮` menu → tap **"Install App"** or **"Add to Home screen"**.
