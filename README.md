# ✈️ US Airways Flight 1549 — Miracle on the Hudson (Blender 4.5 3D Short)

Real **Blender 4.5+ 3D animated vertical Short** (`9:16`, `30 FPS`, zero burned captions) synced strictly to `nin_3e387e.wav` (~63s). Built specifically for **mobile-only (no PC/laptop)** users.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/prathamshetty585-svg/flight-1549-blender-short/blob/main/flight_1549_hudson_colab.ipynb)

---

## Mobile Se Render Karne Ke 2 Easy Raaste

### Option A — 1-Tap Google Colab T4 GPU *(Fastest: ~10–20 min)*
1. Upar **Open In Colab** badge par tap karo.
2. **Runtime → Change runtime type → T4 GPU** select karo.
3. Cells 1–8 chalao (Cell 3 mein `nin_3e387e.wav` upload hoga, Cell 6 mein 6-beat **contact sheet** dikhega).
4. Final `flight_1549_hudson.mp4` + `<16 MB` WhatsApp copy auto-download ho jayengi!

### Option B — GitHub Actions Cloud Render *(No Phone Tab Needed!)*
1. *(Optional pehle ya final se pehle)* `audio/` folder mein apni `nin_3e387e.wav` upload karo (**Add file → Upload files → `audio/nin_3e387e.wav`**).
2. **Actions** tab → **Preview 6 Key-Beat Stills (Blender 4.5)** → **Run workflow** (pehle 3×2 contact sheet check karne ke liye).
3. Ready lagne par **Actions** → **Render Full 3D Video (Parallel Blender 4.5)** → **Run workflow** (`12` parallel cloud runners automatically saare frames render karke MP4 jod denge aur **Releases** tab mein 1-tap download link de denge!).

---

## Files
- `build_flight_1549.py` — Complete Blender 4.5+ scene generator (US Airways A320, spinning CFM56 fans, 3D globe India→NY arc, geese flock strike, transparent turbine cutaway, cockpit micro-set, Hudson River reflections, NYC skyscraper glowing windows, touchdown splash walls, evac slides/survivors hint, AgX + Bloom).
- `render_frames_resume.py` — Single-process resume-safe frame renderer with periodic ZIP checkpoints.
- `flight_1549_hudson_colab.ipynb` — Mobile-ready Colab T4 / Kaggle 2×T4 notebook (no giant f-strings).
- `.github/workflows/preview-blender.yml` — Renders 6 key-beat preview stills + 3×2 contact sheet.
- `.github/workflows/render-full-video.yml` — Parallel matrix full MP4 render + `-14 LUFS` FFmpeg master + WhatsApp copy + Release upload.
