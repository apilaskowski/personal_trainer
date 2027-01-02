# Personal Trainer (Hevy Smart Guidance) — Agent Guidelines & System Architecture

This document provides system architecture, domain rules, and operating guidelines for AI agents working on the Personal Trainer repository.

---

## 1. System Overview & Core Purpose

* **Repository:** [personal_trainer](https://github.com/apilaskowski/personal_trainer)
* **Author / Owner:** Artur Laskowski ([@apilaskowski](https://github.com/apilaskowski))
* **Live Web App:** [https://apilaskowski.github.io/personal_trainer/](https://apilaskowski.github.io/personal_trainer/)
* **Purpose:** An intelligent, zero-maintenance mobile dashboard connected to Hevy Pro workout logs. It tracks per-muscle recovery clocks and rolling volume deficits to answer one question before every training session: **"What should I train today?"**
* **Deployment Model:** 100% serverless, read-only static site hosted on GitHub Pages (`gh-pages` branch). No backend server, no persistent database, zero maintenance costs.

---

## 2. Directory Structure & Architecture

```text
personal_trainer/
├── .github/workflows/
│   └── sync-and-deploy.yml    # CI/CD: On-demand (workflow_dispatch) & on-push sync to gh-pages
├── public/                    # Static web app published to GitHub Pages
│   ├── index.html             # High-contrast light theme dashboard markup
│   ├── body_map.js            # Interactive Front & Back anatomical SVG muscle readiness map
│   ├── app.js                 # Frontend rendering, window toggles, exercise modal, Hevy links
│   ├── style.css              # Apple Health / Linear inspired styles & mobile PWA CSS
│   ├── sw.js                  # Service worker shell caching for offline PWA start
│   ├── manifest.json          # PWA manifest for iOS/Android home screen install
│   └── data.json              # Pre-computed analytics payload emitted by build_site.py
├── src/                       # Python analytics engine & API client
│   ├── __init__.py
│   ├── config.py              # Muscle recovery hours & weekly volume set targets
│   ├── hevy_client.py         # Hevy Pro API client with template caching
│   ├── hevy_templates_cache.json # Offline exercise template cache (primary/secondary muscles)
│   ├── analyzer.py            # Muscle recovery math, volume deficits, priority ranking
│   └── build_site.py          # Top-level build script generating public/data.json
├── tests/                     # Unit test suite
│   ├── mock_data.py           # Synthetic workout fixtures for reproducible tests
│   ├── test_analyzer.py       # Recovery hours, volume deficit, priority ranking tests
│   ├── test_hevy_client.py    # Template cache, normalization, fallback mapping tests
│   ├── test_build_site.py     # Site compiler & schema validation tests
│   └── test_frontend_assets.py # Palette, SVG muscle map, and multi-window contract tests
├── LICENSE                    # MIT License
├── README.md                  # Project overview & mobile installation guide
└── AGENTS.md                  # This document
```

---

## 3. Core Engine & Domain Rules

When modifying or extending the Python engine (`src/`), adhere to these mathematical models:

### A. Independent Muscle Recovery Thresholds
* Muscles recover on independent physiological timelines:
  * 🦵 **72 Hours**: Quads, Hamstrings
  * ⏱️ **48 Hours**: Upper Chest, Mid / Lower Chest, Lats, Upper / Mid Back, Lower Back, Triceps, Glutes, Calves, Hip Adductors, Hip Abductors
  * 💪 **36 Hours**: Biceps
  * ⚡ **24 Hours**: Front Delts, Side Delts, Rear Delts, Abs, Obliques
* **Two-Axis Readiness & Volume Model (Decoupled Soreness vs. Quota):**
  * **Axis 1 — Pure Biological Soreness (`recovery_status`, never overwritten by weekly quota):**
    * 🟢 **`fresh`**: $\text{hours} \ge \text{threshold}$ (or untrained in window). Biologically 100% recovered.
    * 🟡 **`recovering`**: $\text{threshold}/2 \le \text{hours} < \text{threshold}$. Mid-recovery phase.
    * 🔴 **`resting`**: $\text{hours} < \text{threshold}/2$. Recently trained; break in progress.
  * **Axis 2 — Weekly Set Volume & Quota Tier (`quota_done`, `volume_tier`):**
    * **`priority`** (`sets / target < 0.70`): Solid Deep Green (`#16a34a`) on both Body Map and progress bars when `fresh`.
    * **`nearly_done`** (`0.70 <= sets / target < 1.0`): Solid Soft Mint (`#86efac`) on both Body Map and progress bars when `fresh` (crossing the subtle `70%` bar milestone tick).
    * **`done`** (`deficit == 0`, `quota_done = True`): Overlaid with a `45°` diagonal white stripe hatch (`///`) over *any* underlying soreness color on both the Body Map and progress bars, paired with calm neutral slate styling on completed cards so resting/recovering completed muscles never read as fresh green.

### B. Exercise Set Weighting
* **Primary Target Muscle:** Receives **1.0 set** credit.
* **Secondary / Synergist Muscles:** Receive **0.5 set** credit (e.g. Bench Press gives 1.0 Mid / Lower Chest, 0.5 Front Delts, 0.5 Triceps).
* Both primary and secondary muscle engagements reset their respective recovery timestamps.

### C. Rolling Volume Windows & Deficit
* Configured via `PRIMARY_WINDOW_DAYS = 7` and `TRACKED_WINDOWS_DAYS = [7, 6, 5]` in `src/config.py`, emitted in `sets_by_days` (`{"7": ..., "6": ..., "5": ...}`):
  * Primary `7d` window drives hero recommendations, primary deficits, and full muscle cards.
  * Secondary windows (`6d`, `5d`) render compact cards with per-window 4-state status badges, slim progress bars, and dynamic priority re-sorting based on each window's remaining volume deficit.
  $$\text{Deficit} = \max(0, \text{Weekly Target Sets} - \text{Completed Sets in Last 7 Days})$$

### D. Priority Algorithm & Server-Side Sorting
* Fresh muscles with remaining volume deficit (`quota_done == False`) are recommended first as **"Today's Focus"**, ranked descending by `deficit_7d`.
* The `muscles` array in `public/data.json` is server-side sorted so incomplete muscles appear first (`fresh` by descending deficit $\longrightarrow$ `recovering` $\longrightarrow$ `resting`), followed by completed quota muscles (`quota_done == True`) at the bottom while preserving their true biological soreness badge.

---

## 4. CI/CD & Deployment Pipeline

* **On-Demand Sync:** Triggered manually after workouts via GitHub Actions `workflow_dispatch` ("Run workflow"). Between manual syncs, `public/app.js` advances recovery clocks, rolling `7d / 6d / 5d` set aging, and *"Today's Focus"* live in the browser from UTC timestamps.
* **On Push:** Every commit to `main` executes unit tests and syncs the live site.
* **Hevy Secret:** Requires `HEVY_API_KEY` stored in GitHub repository secrets. If run locally without `HEVY_API_KEY`, `build_site.py` falls back to `tests/mock_data.py` for testing.
* **Publishing:** Uses `peaceiris/actions-gh-pages` to publish `./public` to the `gh-pages` branch.

---

## 5. Mandatory Agent Execution Boundaries

Every agent operating in this repository must strictly follow these rules:

1. **Docker Sandbox Runner:**
   * NEVER run scripts or build tools directly on the host system.
   * ALWAYS prefix commands with `sandbox-run`:
     ```bash
     sandbox-run python -m unittest discover -s tests -v
     sandbox-run python src/build_site.py
     ```
2. **Git Identity:**
   * Authenticate strictly as `apilaskowski-agent` using `/run/agent-git/id_ed25519`.
   * SSH command:
     ```bash
     export GIT_SSH_COMMAND="ssh -i /run/agent-git/id_ed25519 -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=/dev/null"
     ```
   * Never push with host personal credentials.
3. **Branch & PR Conventions:**
   * Branch naming: `feature/*`, `fix/*`, `refactor/*`, `docs/*`.
   * PR target: `main`.
   * **ALWAYS verify PR status before working or pushing:** Always run `git fetch origin main` and check if any preceding PR or active branch was already merged or closed on GitHub. Never push further commits to an already-merged/closed branch. If merged, pull updated `main`, branch off a fresh branch, and submit a new PR.
   * **ALWAYS assign or mention `@apilaskowski`** on all Pull Requests.
4. **UI Design Standards:**
   * Maintain the clean, high-contrast light theme (Apple Health / Linear aesthetic).
   * Ensure mobile responsiveness and keep the zero-login, low-friction PWA experience intact.
