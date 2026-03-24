"""
VoxForge Backend — FastAPI + OpenVoice
Real local voice cloning, no cloud API needed.

Install:
    pip install fastapi uvicorn python-multipart torch torchaudio
    pip install git+https://github.com/myshell-ai/OpenVoice.git

Run:
    python main.py
    # Server starts at http://localhost:8000
"""

import os
import sys
import io
import uuid
import tempfile
import logging
from pathlib import Path
from typing import Optional

import torch
import torchaudio
import uvicorn
from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("voxforge")

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="VoxForge Backend",
    description="Real voice cloning via OpenVoice",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # In production: restrict to your frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Model loading ──────────────────────────────────────────────────────────────
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
log.info(f"Using device: {DEVICE}")

# OpenVoice model (lazy-loaded on first request)
_model = None
_en_speaker_key = "EN-Default"

def get_model():
    global _model
    if _model is not None:
        return _model

    try:
        from openvoice import se_extractor
        from openvoice.api import ToneColorConverter
        from melo.api import TTS

        log.info("Loading OpenVoice TTS model…")
        ckpt_base = "checkpoints_v2/base_speakers/ses"
        ckpt_converter = "checkpoints_v2/converter"

        # Check if checkpoints exist
        if not Path(ckpt_converter).exists():
            raise RuntimeError(
                "OpenVoice checkpoints not found. "
                "Run: python download_checkpoints.py"
            )

        tts_model = TTS(language="EN", device=DEVICE)
        converter = ToneColorConverter(
            f"{ckpt_converter}/config.json", device=DEVICE
        )
        converter.load_ckpt(f"{ckpt_converter}/checkpoint.pth")

        _model = {
            "tts": tts_model,
            "converter": converter,
            "se_extractor": se_extractor,
        }
        log.info("✅ OpenVoice model loaded successfully")

    except ImportError:
        log.warning("OpenVoice not installed — falling back to TTS-only mode (pyttsx3)")
        _model = {"mode": "fallback"}

    return _model


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    """Health check — frontend polls this to verify backend is running."""
    return {
        "status": "ok",
        "device": DEVICE,
        "cuda": torch.cuda.is_available(),
        "version": "2.0.0",
    }


@app.post("/clone")
async def clone_voice(
    voice_sample: UploadFile = File(..., description="Reference voice audio file (WAV/MP3/M4A)"),
    text: str = Form(..., description="Text to synthesize in the cloned voice"),
    speed: float = Form(1.0, description="Playback speed (0.5–2.0)"),
):
    """
    Main endpoint: clone voice + generate speech.

    1. Receive reference audio
    2. Extract speaker embedding (tone color)
    3. Synthesize base TTS
    4. Apply tone color conversion
    5. Return WAV audio
    """
    if not text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty")
    if not (0.3 <= speed <= 2.0):
        raise HTTPException(status_code=400, detail="Speed must be between 0.3 and 2.0")

    log.info(f"Clone request: {len(text)} chars, speed={speed}, file={voice_sample.filename}")

    # Save uploaded voice sample to a temp file
    with tempfile.TemporaryDirectory() as tmpdir:
        ref_path = Path(tmpdir) / f"ref_{uuid.uuid4().hex}.wav"
        out_path  = Path(tmpdir) / f"out_{uuid.uuid4().hex}.wav"
        tmp_tts   = Path(tmpdir) / f"tts_{uuid.uuid4().hex}.wav"

        # Write uploaded file
        content = await voice_sample.read()
        with open(ref_path, "wb") as f:
            f.write(content)

        try:
            audio_bytes = await _run_clone(
                ref_path=str(ref_path),
                text=text,
                speed=speed,
                tmp_tts=str(tmp_tts),
                out_path=str(out_path),
            )
        except Exception as e:
            log.error(f"Clone failed: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=str(e))

    return StreamingResponse(
        io.BytesIO(audio_bytes),
        media_type="audio/wav",
        headers={"Content-Disposition": "attachment; filename=cloned_voice.wav"}
    )


async def _run_clone(ref_path, text, speed, tmp_tts, out_path):
    """Core cloning pipeline using OpenVoice."""
    model = get_model()

    # Fallback mode (OpenVoice not installed)
    if model.get("mode") == "fallback":
        return await _fallback_tts(text, speed)

    tts      = model["tts"]
    conv     = model["converter"]
    se_ext   = model["se_extractor"]

    # 1. Extract speaker embedding from reference audio
    log.info("Extracting speaker embedding…")
    target_se, _ = se_ext.get_se(
        ref_path,
        conv,
        vad=True           # Voice Activity Detection to trim silence
    )

    # 2. Get base speaker embedding for EN
    base_se_path = f"checkpoints_v2/base_speakers/ses/{_en_speaker_key}.pth"
    source_se = torch.load(base_se_path, map_location=DEVICE)

    # 3. Synthesize base TTS audio
    log.info("Synthesizing base TTS…")
    speaker_ids = tts.hps.data.spk2id
    speaker_key = _en_speaker_key
    speaker_id  = speaker_ids[speaker_key]

    tts.tts_to_file(
        text,
        speaker_id,
        tmp_tts,
        speed=speed,
        quiet=True
    )

    # 4. Apply tone color conversion (this is where cloning happens)
    log.info("Applying tone color conversion…")
    encode_message = "@VoxForge"
    conv.convert(
        audio_src_path=tmp_tts,
        src_se=source_se,
        tgt_se=target_se,
        output_path=out_path,
        message=encode_message
    )

    # 5. Read output
    with open(out_path, "rb") as f:
        return f.read()


async def _fallback_tts(text: str, speed: float) -> bytes:
    """
    Fallback when OpenVoice is not installed.
    Uses Python's built-in speech synthesis for demo purposes.
    Returns a WAV file.
    """
    log.warning("Using fallback TTS (OpenVoice not installed)")

    try:
        import pyttsx3
        import wave

        engine = pyttsx3.init()
        rate = engine.getProperty('rate')
        engine.setProperty('rate', int(rate * speed))

        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f:
            tmp = f.name

        engine.save_to_file(text, tmp)
        engine.runAndWait()

        with open(tmp, 'rb') as f:
            data = f.read()
        os.unlink(tmp)
        return data

    except Exception as e:
        # Last resort: generate a simple sine wave WAV to verify pipeline
        log.error(f"pyttsx3 fallback failed: {e} — generating test tone")
        return _make_test_tone(duration=3.0)


def _make_test_tone(duration=3.0, sr=22050, freq=440.0) -> bytes:
    """Generate a simple WAV tone (used only if all else fails)."""
    import struct, math
    n = int(sr * duration)
    samples = [int(32767 * math.sin(2 * math.pi * freq * i / sr)) for i in range(n)]
    buf = io.BytesIO()
    with io.BytesIO() as b:
        # WAV header
        data_size = n * 2
        b.write(b'RIFF')
        b.write(struct.pack('<I', 36 + data_size))
        b.write(b'WAVE')
        b.write(b'fmt ')
        b.write(struct.pack('<IHHIIHH', 16, 1, 1, sr, sr*2, 2, 16))
        b.write(b'data')
        b.write(struct.pack('<I', data_size))
        for s in samples:
            b.write(struct.pack('<h', s))
        return b.getvalue()


@app.get("/voices")
async def list_voices():
    """List available base speaker voices."""
    return {
        "voices": [
            {"id": "EN-Default", "name": "English Default", "lang": "EN"},
            {"id": "EN-US",      "name": "English US",      "lang": "EN"},
            {"id": "EN-BR",      "name": "English British",  "lang": "EN"},
            {"id": "EN-AU",      "name": "English Australian","lang": "EN"},
            {"id": "EN-INDIA",   "name": "English Indian",   "lang": "EN"},
        ]
    }


# ── Entry point ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    log.info("Starting VoxForge backend…")
    log.info(f"Device: {DEVICE}")
    log.info("API docs: http://localhost:8000/docs")
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )
