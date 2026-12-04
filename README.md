<div align="center">

# 🪞 Fitting Room

### See the top on you before you buy it.

Upload your photo and a photo of a top. An AI puts the top on you in about 30–90 seconds.

![Python](https://img.shields.io/badge/Python-3.9+-1b2f4b?style=for-the-badge&logo=python&logoColor=f2b705)
![Flask](https://img.shields.io/badge/Flask-3.x-1b2f4b?style=for-the-badge&logo=flask&logoColor=f2b705)
![Model](https://img.shields.io/badge/Model-IDM--VTON-1b2f4b?style=for-the-badge&logo=huggingface&logoColor=f2b705)
![License](https://img.shields.io/badge/Model%20license-CC%20BY--NC--SA%204.0-f2b705?style=for-the-badge&labelColor=1b2f4b)

</div>

<!--
  SCREENSHOT: add a picture of your app here, then delete these comment markers.
  1. Make a folder:  docs/
  2. Save a screenshot as:  docs/screenshot.png
  3. Uncomment the line below.
-->
<p align="center"><img src="docs/screenshot.png" alt="Fitting Room screenshot" width="860"></p>

---

## 🧵 Table of Contents

- [How it works](#-how-it-works)
- [Features](#-features)
- [Tech stack](#-tech-stack)
- [Run it on your computer](#-run-it-on-your-computer)
- [Settings](#-settings)
- [Project structure](#-project-structure)
- [API](#-api)
- [Usage report (data analytics)](#-usage-report-data-analytics)
- [Tests](#-tests)
- [Deploy](#-deploy)
- [Privacy](#-privacy)
- [Limits you should know](#-limits-you-should-know)
- [Troubleshooting](#-troubleshooting)
- [License and credits](#-license-and-credits)

---

## 👕 How it works

Think of it as three steps inside a fitting room:

| Step | What you do | What happens |
| :--: | ----------- | ------------ |
| **1. Step in** | Add a photo of yourself | The page checks the file and shows a preview |
| **2. Pick a top** | Upload a top, pick one of the 30 samples, or press **✨ Surprise Me** | The page shows a preview |
| **3. Check the mirror** | Tick the consent box and press **Try on** | Photos are shrunk in your browser, sent to the server, then to the AI model. You get the result and a before/after slider |

```mermaid
flowchart LR
    A[🧍 Browser<br/>HTML + CSS + JS] -- "POST /api/tryon<br/>2 photos + text" --> B[🐍 Flask server<br/>app.py]
    B -- "gradio_client<br/>+ HF token" --> C[🤗 Hugging Face Space<br/>yisol/IDM-VTON]
    C -- "result image" --> B
    B -- "JSON with Base64 image" --> A
    B -. "time, status, error type<br/>(no photos, no IP)" .-> D[(SQLite<br/>data/tryon.db)]
    D -. "python report.py" .-> E[📊 Charts + summary]
```

The HF token stays on the server. The browser never sees it.

---

## ✨ Features

**For visitors**

- **Drag and drop, or click** to upload. Both photos get a live preview and a **Remove** button.
- **Big photos are shrunk in the browser** (max 1280 px). Uploads are faster, phone photos work even if they are over 8 MB, and rotated phone photos are fixed.
- **Sample gallery.** Pick any of the 30 sample tops with one click.
- **✨ Surprise Me** loads a random sample top.
- **Before / after slider.** Press **Compare with original** and drag to compare your photo with the result.
- **Try another variation.** Runs again with a new random seed, so you get a different result.
- **Optional description** of the top (up to 200 characters) to help the model.
- **Live timer** while the model works. The request stops after 4 minutes.
- **Click to zoom** on any photo or on the result. Press `Esc` to close.
- **Download** the result with the correct file type (PNG, JPG or WEBP).
- **Clear errors** in plain English: GPU limit reached, server busy, too many requests.
- **Works on phones** and respects the "reduce motion" setting.

**For the owner (you)**

- **Rate limit** per visitor (default: 5 try-ons per hour). Invalid uploads do not use up the limit.
- **Concurrency limit.** Only 3 try-ons run at once. Extra visitors get a clear "all fitting rooms are busy" message instead of a frozen page.
- **Consent checkbox.** Visitors must confirm that their photos go to a third-party AI service. The server checks this too.
- **Safe file handling.** The server checks the file type and the real file header. Uploaded photos and the model's output file are deleted right after use.
- **Debug mode is off by default.**
- **SQLite log + analytics report.** See [Usage report](#-usage-report-data-analytics).
- **Automatic tests** that need no internet and no token.
- **`/health` page** to check that the server is alive.

---

## 🧰 Tech stack

| Part | Tool |
| ---- | ---- |
| Backend | Python, Flask, Flask-Limiter |
| AI model | [`yisol/IDM-VTON`](https://huggingface.co/yisol/IDM-VTON) on Hugging Face, called with `gradio_client` |
| Frontend | HTML, CSS, vanilla JavaScript (no framework) |
| Data | SQLite (`sqlite3`), pandas, matplotlib |
| Config | `python-dotenv` (`.env` file) |
| Production server | `gunicorn` |
| Tests | `pytest` |
| Fonts | Bricolage Grotesque, DM Sans (Google Fonts) |

---

## 🚀 Run it on your computer

**You need:** Python 3.9 or newer, and a free [Hugging Face](https://huggingface.co) account.

**1. Get the code**

```bash
git clone https://github.com/HitenGhoghari/TryOn.git
cd TryOn
```

**2. Make a virtual environment**

```bash
python -m venv venv
```

Activate it:

- Windows: `venv\Scripts\activate`
- Mac / Linux: `source venv/bin/activate`

**3. Install the packages**

```bash
pip install -r requirements.txt
```

**4. Add your Hugging Face token**

- Create a token at *Hugging Face → Settings → Access Tokens*. **Read** access is enough.
- Copy `.env.example` to `.env`.
- Open `.env` and paste your token:

```env
HF_TOKEN=hf_your_token_here
```

> ⚠️ Never share your `.env` file and never upload it to GitHub. It is already listed in `.gitignore`.

**5. Start the app**

```bash
python app.py
```

**6. Open it** at <http://127.0.0.1:5000>

> While you build, you can turn on debug mode by adding `FLASK_DEBUG=1` to your `.env`. **Never** use it on a public website.

---

## ⚙️ Settings

All settings are optional. Put them in your `.env` file (or in your host's environment settings).

| Setting | Default | What it does |
| ------- | ------- | ------------ |
| `HF_TOKEN` | none | Your Hugging Face token. Required |
| `TRYON_RATE_LIMIT` | `5 per hour` | Try-ons allowed per visitor. Examples: `2 per minute;10 per day`, `off` |
| `MAX_CONCURRENT` | `3` | Try-ons that can run at the same time. Keep it **lower** than gunicorn `--threads` |
| `TRUST_PROXY` | off | Set to `1` on hosts like Render or Railway so the limit sees the real visitor IP |
| `FLASK_DEBUG` | off | Set to `1` only on your own computer |
| `PORT` | `5000` | Port for `python app.py` |

To add more sample tops, put a JPG, PNG or WEBP file in `static/samples/` and restart. The gallery and **Surprise Me** pick it up by themselves. The file name becomes the label (`black_oversize_t-shirt.jpg` becomes "Black Oversize T-Shirt").

---

## 📁 Project structure

```text
.
├── app.py                    # Flask backend: routes, limits, model call
├── db.py                     # SQLite logger (no photos, no IPs)
├── report.py                 # Usage report: summary + 3 charts
├── requirements.txt          # Packages to run the app
├── requirements-analytics.txt  # Extra packages for report.py
├── requirements-dev.txt      # Extra packages for tests
├── .env.example              # Template for your secrets and settings
├── templates/
│   └── index.html            # Page structure
├── static/
│   ├── style.css             # Design (denim + yellow thread theme)
│   ├── script.js             # Upload, shrink, gallery, slider, zoom
│   └── samples/              # 30 sample tops
├── tests/
│   └── test_app.py           # Automatic tests with a fake model
├── data/                     # Created by the app: tryon.db (not in Git)
└── reports/                  # Created by report.py: charts (not in Git)
```

---

## 🔌 API

### `POST /api/tryon`

Send as `multipart/form-data`:

| Field | Type | Required | Notes |
| ----- | ---- | :------: | ----- |
| `human` | file | Yes | Your photo. JPG, PNG or WEBP, max 8 MB |
| `garment` | file | Yes | Photo of the top. JPG, PNG or WEBP, max 8 MB |
| `consent` | text | Yes | Must be `1` |
| `description` | text | No | Up to 200 characters. Default is `upper wear` |
| `seed` | text | No | A whole number, or `random`. Default is `42` |

**Success** (`200`)

```json
{
  "ok": true,
  "image_data": "data:image/png;base64,...",
  "ext": "png",
  "seed": 42,
  "duration": 51.3
}
```

**Error**

```json
{ "ok": false, "error": "Short message you can show to the user." }
```

| Code | Meaning |
| :--: | ------- |
| `400` | Consent missing, a photo is missing, wrong type, or not a real image |
| `413` | A file is too large |
| `429` | Rate limit reached |
| `502` | The AI model failed or the GPU limit is reached |
| `503` | All fitting rooms are busy |

### `GET /health`

Returns `{"ok": true, "token_configured": true}`. It never shows the token.

Model settings used by the server: `denoise_steps=30`, auto-mask on, auto-crop on.

---

## 📊 Usage report (data analytics)

Every request writes one row to `data/tryon.db`:

| Column | Example |
| ------ | ------- |
| `ts_utc` | `2026-12-03T14:05:09+00:00` |
| `status` | `success`, `error`, `invalid`, `busy`, `rate_limited` |
| `error_type` | `gpu_quota`, `timeout`, `busy`, `model_error` |
| `duration_sec` | `51.3` |
| `seed`, `has_description` | `42`, `1` |

**Not stored:** photos, IP addresses, and the text a visitor typed.

Make the report:

```bash
pip install -r requirements-analytics.txt
python report.py
```

You get a text summary (success rate, mean / median / 90th percentile wait time, errors by type) and three charts in `reports/`:

- `requests_per_day.png`
- `wait_by_hour.png`
- `errors_by_type.png`

Questions you can answer with it: *When is the model slowest? Which error is most common? What share of requests are rejected by the limits?*

You can also query the log directly:

```sql
SELECT error_type, COUNT(*) AS n
FROM tryon_log
WHERE status = 'error'
GROUP BY error_type
ORDER BY n DESC;
```

---

## 🧪 Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use a fake model, so they need no internet and no token. They check: successful try-on, files deleted, consent, fake image rejected, bad seed, friendly model errors, busy slot, rate limit, and the sample gallery.

---

## ☁️ Deploy

GitHub Pages will **not** work, because this app needs a Python server. Use any host that runs Python (for example Render or Railway).

- **Start command**

  ```bash
  gunicorn app:app --workers 1 --threads 4 --timeout 300
  ```

  **Keep `--workers 1`.** The rate limit and the concurrency limit are stored in the memory of one process. With more workers, each worker would count separately and the limits would not work.

- **Environment variables:** add `HF_TOKEN` and `TRUST_PROXY=1` in the host's settings. Do not upload `.env`.
- The long `--timeout` is needed because one try-on can take 30–90 seconds.
- Many free hosts erase files when they restart. If `data/tryon.db` matters to you, use a host with a persistent disk, or download the file often.

---

## 🔒 Privacy

- Your two photos are saved on the server **only while the request runs**. They are deleted as soon as it finishes, even if it fails. The model's output file is deleted after the server reads it.
- The photos **are sent to a Hugging Face Space** (a third-party server) so the model can process them. Visitors must tick a consent box before they can start.
- The result is sent back to your browser as Base64. This app does not keep it.
- The usage log stores only time, status, error type, duration and seed.
- Do not upload photos of other people without their permission.

---

## ⚠️ Limits you should know

- **Tops only.** The model works on upper-body clothes: shirts, t-shirts, hoodies. Dresses, pants and shoes do not work.
- **Best photos:** face the camera, upper body visible, plain background, top photo with no model.
- **Free GPU limits.** The model runs on shared free GPUs. When the quota is used up, you must wait.
- **You depend on a public Space you do not control.** If its name, API or limits change, this app breaks. Check `yisol/IDM-VTON` first when all try-ons start failing.
- **Results can be imperfect.** Hands, long sleeves, and busy patterns are hard for the model.
- **The before/after slider is approximate.** The model crops your photo to a 3:4 shape from the center. The slider uses the same center crop, but small differences are possible.

---

## 🛠 Troubleshooting

| Problem | What to try |
| ------- | ----------- |
| "The free GPU limit is used up" | Wait a few minutes, then try again |
| "The model server is busy" | Wait a minute and try again |
| "All fitting rooms are busy" | Too many people are using the app. Wait a minute |
| "Try-on limit reached" | You used your hourly limit. Wait, or raise `TRYON_RATE_LIMIT` on your own server |
| "Cannot reach the server" | Check your internet. Check that `python app.py` is still running |
| Result looks wrong | Use a clearer, front-facing photo and a plain product photo of the top. Add a short description. Try another variation |
| `HF_TOKEN` errors or login errors | Check that `.env` exists, has the correct token, and has no extra spaces |
| "Try on" button is grey | Add both photos and tick the consent box |
| `report.py` says "No data yet" | Make at least one try-on first |

---

## 📜 License and credits

- **Model:** [IDM-VTON](https://github.com/yisol/IDM-VTON) by Yisol Choi, Sangkyung Kwak, Kyungmin Lee, Hyungwon Choi and Jinwoo Shin. Paper: *Improving Diffusion Models for Authentic Virtual Try-on in the Wild* (ECCV 2024).
- **Model license: CC BY-NC-SA 4.0.** This means **non-commercial use only**. Use this project for learning, portfolio and demo. Do not sell it or use it in a paid product without a different model or permission.
- **Fonts:** Bricolage Grotesque and DM Sans, from Google Fonts.

---

<div align="center">

**Built by Hiten Ghoghari** · [YouTube](https://www.youtube.com/channel/UCX8oIhZKjxfLQODN-qMtaug) · [GitHub](https://github.com/<your-username>)

*If this project helped you, give it a ⭐*

</div>
