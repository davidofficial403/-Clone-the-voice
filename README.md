# 🎙 VoxForge — Real Voice Cloning AI (Full Stack)

> **Interview Assessment · AI Product Developer Role — Jenish V.K**

A complete voice cloning web application with two real backends:
- **ElevenLabs** (cloud, instant, free tier)
- **OpenVoice** (local Python backend, 100% free & private)

---

## Project Structure

```
voxforge/
├── frontend/
│   └── index.html          ← Full landing page + studio (single file)
├── backend/
│   ├── main.py             ← FastAPI server (OpenVoice local backend)
│   ├── download_checkpoints.py
│   └── requirements.txt
└── README.md
```

---

## Quick Start

### Option A — ElevenLabs (Recommended for instant results)

1. **Open** `frontend/index.html` in your browser
2. Click **"Setup"** → Select **ElevenLabs Cloud**
3. Get a free API key at [elevenlabs.io](https://elevenlabs.io) (no credit card)
4. Paste the key → click **Continue to Studio**
5. Upload/record your voice → type text → **Generate**

✅ That's it. Real voice cloning in under 10 seconds.

**Free tier:** 10,000 characters/month · Instant voice cloning included

---

### Option B — OpenVoice Local Backend (100% Free, Private)

Requires Python 3.9+ and ~4GB disk space for model weights.

**Step 1: Install dependencies**
```bash
cd backend
pip install -r requirements.txt

# Install OpenVoice + MeloTTS
pip install git+https://github.com/myshell-ai/OpenVoice.git
pip install git+https://github.com/myshell-ai/MeloTTS.git
```

**Step 2: Download model checkpoints (~3.5 GB)**
```bash
python download_checkpoints.py
```

**Step 3: Start the backend**
```bash
python main.py
# ✅ Server running at http://localhost:8000
# API docs at http://localhost:8000/docs
```

**Step 4: Open the frontend**
```bash
# In a separate terminal, serve the frontend:
cd ../frontend
py -m http.server 3000
# Open http://localhost:3000
```

In the app: Select **OpenVoice Local** → Test Connection → Studio

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                   Frontend (HTML/JS)                 │
│  Landing Page → Config Panel → Studio               │
│  Upload/Record → Select Backend → Generate          │
└──────────┬──────────────────────────┬───────────────┘
           │                          │
     ElevenLabs API              Local Backend
    (HTTPS to cloud)           (FastAPI :8000)
           │                          │
    ┌──────┴──────┐           ┌───────┴────────┐
    │  ElevenLabs │           │   OpenVoice v2  │
    │  Neural TTS │           │  + MeloTTS      │
    │  + Cloning  │           │  Tone Converter │
    └─────────────┘           └────────────────┘
```

### Cloning Pipeline (OpenVoice)

```
Voice Sample (WAV/MP3)
        ↓
[se_extractor] → Speaker Embedding (tone color vector)
        ↓
[MeloTTS] → Base TTS audio (English default voice)
        ↓
[ToneColorConverter] → Cloned audio (your voice + base prosody)
        ↓
WAV file returned to browser
```

### ElevenLabs Pipeline

```
Voice Sample → POST /v1/voices/add → voice_id
Text + voice_id + settings → POST /v1/text-to-speech/{voice_id}
→ WAV audio stream → Browser player
→ DELETE /v1/voices/{voice_id}  (cleanup, preserve quota)
```

---

## API Reference (Local Backend)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Backend status + device info |
| POST | `/clone` | Clone voice + synthesize speech |
| GET | `/voices` | List available base speaker voices |

### POST `/clone`

```
Content-Type: multipart/form-data

voice_sample  file     Reference audio (WAV/MP3/M4A)
text          string   Text to synthesize (max 1000 chars)
speed         float    Playback speed 0.3–2.0 (default: 1.0)
```

Returns: `audio/wav` binary stream

---

## System Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| Python | 3.9 | 3.11 |
| RAM | 8 GB | 16 GB |
| GPU | Not required | NVIDIA CUDA (10x faster) |
| Disk | 5 GB | 10 GB |
| OS | Windows/Mac/Linux | Ubuntu 22.04 |

---

## Key Design Decisions

**1. Two-backend architecture**
ElevenLabs for instant demos (no GPU), OpenVoice for privacy and zero ongoing cost. The frontend switches cleanly between them with no code changes.

**2. Single-file frontend**
Zero build toolchain. Open `index.html` and it works. Fonts via Google CDN; no local assets.

**3. Streaming audio response**
Backend returns `StreamingResponse` — audio starts playing before full transfer on slow connections.

**4. Automatic cleanup (ElevenLabs)**
Cloned voices are deleted after generation to preserve the free quota. Voice ID is ephemeral.

**5. Graceful fallback**
If OpenVoice isn't installed, the backend falls back to `pyttsx3` system TTS — maintains the API contract, useful for pipeline testing without GPU setup.

---

## Author

**Jenish V.K** — BCA Graduate · Python Developer Intern at Neztora Tech Solutions  
Built for the AI Product Developer role assessment.
