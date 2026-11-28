"""Sealbook settings on top of stk's: models, routes, agents, speech, research,
anchors, blobs and maps. Each is read from the environment, so `.env` sets them."""

import os
from pathlib import Path

import stk

PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)


class Config(stk.Config):
    PROJECT_ROOT = PROJECT_ROOT
    APP_NAME = os.environ.get("APP_NAME", "Sealbook")
    APP_TAGLINE = os.environ.get("APP_TAGLINE", "Evidence you can stand behind.")
    APP_DESCRIPTION = os.environ.get(
        "APP_DESCRIPTION",
        "An evidence ledger: every fact signed, sourced and verifiable offline.",
    )
    SECURITY_TOTP_ISSUER = APP_NAME
    # GET starts an MCP client's OAuth authorization flow; it is not a page.
    STK_SMOKE_SKIP = ["/oauth/authorize"]
    STK_CLI_SECTIONS = [
        ("Runs", ["runner", "enrich", "discover", "places", "basemap", "speech-model"]),
        ("Case data", ["demo-seed", "demo-cert", "erase"]),
        ("Anchors", ["anchor", "verify-anchors"]),
    ]

    # JIT compiled the case pages' short queries for 3.3 s each where they ran in
    # 60 ms (EXPLAIN on production, 2026-11-28). server_settings is asyncpg's, so
    # only an asyncpg URL gets it; TestingConfig resets it to {}.
    SQLALCHEMY_ENGINE_OPTIONS = (
        {"connect_args": {"server_settings": {"jit": "off"}}}
        if (stk.Config.SQLALCHEMY_DATABASE_URI or "").startswith("postgresql+asyncpg")
        else {}
    )

    BLOB_DIR = os.environ.get(
        "BLOB_DIR", os.path.join(PROJECT_ROOT, "instance", "blobs")
    )
    # One embedding space. By default a hosted model on OpenRouter's zero-retention
    # route (cloud-zdr), one item per call because batched calls lose the
    # zero-retention endpoint. EMBEDDING_ROUTE=local with EMBEDDING_URL points it at a
    # private Ollama-style /api/embed server instead. OpenAI text-embedding-3-large
    # (Azure, zero retention) reads text only and found 31 of 32 gold-set answers
    # through the text the app derives from media (2026-11-22, docs/decisions.md).
    EMBEDDING_ROUTE = os.environ.get("EMBEDDING_ROUTE", "cloud-zdr")
    EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "openai/text-embedding-3-large")
    # The media the embedding model reads itself besides text: "image" (photos, PDF
    # pages, video frames) and "audio" (30-second windows), comma-separated.
    # EmbeddingGemma 2 on a private server takes "image,audio". Empty, a photo is
    # found by its first pass, a scan by its OCR text and speech by its transcript.
    EMBEDDING_MEDIA = tuple(
        sorted(
            m.strip()
            for m in os.environ.get("EMBEDDING_MEDIA", "").split(",")
            if m.strip()
        )
    )
    if not set(EMBEDDING_MEDIA) <= {"image", "audio"}:
        raise ValueError(f"EMBEDDING_MEDIA={EMBEDDING_MEDIA!r} may hold image, audio")
    EMBEDDING_URL = os.environ.get("EMBEDDING_URL")
    EMBEDDING_REVISION = os.environ.get("EMBEDDING_REVISION", "")
    INDEX_BATCH_CHUNKS = int(os.environ.get("INDEX_BATCH_CHUNKS", "32"))
    PDF_BATCH_PAGES = int(os.environ.get("PDF_BATCH_PAGES", "10"))
    MEDIA_BATCH_SEGMENTS = int(os.environ.get("MEDIA_BATCH_SEGMENTS", "8"))
    PDQ_DISTANCE = int(os.environ.get("PDQ_DISTANCE", "31"))
    PDQ_QUALITY = int(os.environ.get("PDQ_QUALITY", "50"))
    MEDIA_CANDIDATES = int(os.environ.get("MEDIA_CANDIDATES", "20"))
    # Sound points that must line up at one offset before two clips are proposed as
    # the same recording. Measured on acceptance/cases/old-footage (2026-11-22):
    # every true copy aligns 76 or more, unrelated clips 2 at most. About 6 to 8
    # points a second of shared sound, so a shared excerpt under about a second
    # is not proposed by sound.
    SOUND_MIN_LANDMARKS = int(os.environ.get("SOUND_MIN_LANDMARKS", "4"))
    # Findings each discover run may leave open per kind and investigation.
    FINDINGS_PER_KIND = int(os.environ.get("FINDINGS_PER_KIND", "20"))
    FINGERPRINT_MAX_SECONDS = int(os.environ.get("FINGERPRINT_MAX_SECONDS", "3600"))

    # Speech to text. Ordinary recordings go to TRANSCRIBE_MODEL on OpenRouter's
    # speech to text endpoint (cloud-zdr, OPENROUTER_API_KEY) where the policy puts
    # cloud-zdr first; sensitive ones stay on the local model, which the sensitive
    # row lists first. ElevenLabs Scribe v2 wrote no word on any no-speech clip and
    # read the Arabic and English scripts best of the zero-retention models with
    # word times (2026-11-22, docs/decisions.md). TRANSCRIBE_MODEL= (empty) reads
    # every recording locally.
    TRANSCRIBE_MODEL = os.environ.get("TRANSCRIBE_MODEL", "elevenlabs/scribe-v2")
    # Local speech to text (faster-whisper). Weights are fetched once with
    # `stk speech-model`; workers only read the cache, so no audio leaves the machine.
    # Empty turns local transcription off.
    SPEECH_MODEL = os.environ.get("SPEECH_MODEL", "large-v3-turbo")
    SPEECH_DEVICE = os.environ.get("SPEECH_DEVICE", "auto")
    # "auto" is int8 on CPU and float16 on CUDA.
    SPEECH_COMPUTE_TYPE = os.environ.get("SPEECH_COMPUTE_TYPE", "auto")
    SPEECH_MODEL_DIR = os.environ.get(
        "SPEECH_MODEL_DIR", os.path.join(PROJECT_ROOT, "instance", "models", "speech")
    )
    # Offline basemap extract written by `stk basemap` and served to signed-in readers.
    BASEMAP_PATH = os.environ.get(
        "BASEMAP_PATH",
        os.path.join(PROJECT_ROOT, "instance", "basemap", "syria.pmtiles"),
    )
    # Seconds of media decoded per run; a run also stops early to stay inside its lease.
    SPEECH_CHUNK_SECONDS = int(os.environ.get("SPEECH_CHUNK_SECONDS", "600"))

    # Web research (stk.research). Each service is off until its key is set; queries
    # reveal names to the provider, so nothing is sent without both a person and a key.
    BRAVE_API_KEY = os.environ.get("BRAVE_API_KEY")
    BRAVE_BASE_URL = os.environ.get(
        "BRAVE_BASE_URL", "https://api.search.brave.com/res/v1"
    )
    RESEARCH_QUERIES_PER_HOUR = int(os.environ.get("RESEARCH_QUERIES_PER_HOUR", "60"))
    RESEARCH_CAPTURES_PER_HOUR = int(os.environ.get("RESEARCH_CAPTURES_PER_HOUR", "30"))
    # Brave's plans limit requests per second; queries in one send are spaced by this.
    RESEARCH_SEARCH_INTERVAL = float(os.environ.get("RESEARCH_SEARCH_INTERVAL", "1.1"))
    RESEARCH_RESULTS = int(os.environ.get("RESEARCH_RESULTS", "20"))
    RESEARCH_MEDIA_PER_PAGE = int(os.environ.get("RESEARCH_MEDIA_PER_PAGE", "8"))
    RESEARCH_MEDIA_MAX_BYTES = int(
        os.environ.get("RESEARCH_MEDIA_MAX_BYTES", str(500 * 1024 * 1024))
    )
    RESEARCH_CANDIDATE_SECONDS = int(
        os.environ.get("RESEARCH_CANDIDATE_SECONDS", "1800")
    )
    # YouTube: subtitles read for the leading results of one send, in one time budget;
    # a capture's download stops at its own limit.
    RESEARCH_YOUTUBE_SUBTITLES = int(os.environ.get("RESEARCH_YOUTUBE_SUBTITLES", "5"))
    RESEARCH_YOUTUBE_SUBTITLE_SECONDS = float(
        os.environ.get("RESEARCH_YOUTUBE_SUBTITLE_SECONDS", "30")
    )
    RESEARCH_YOUTUBE_SECONDS = int(os.environ.get("RESEARCH_YOUTUBE_SECONDS", "900"))

    # Anchoring (stk anchor). Public services; synthetic digests only in dev.
    TSA_URL = os.environ.get("TSA_URL", "https://freetsa.org/tsr")
    OTS_CALENDARS = os.environ.get(
        "OTS_CALENDARS",
        "https://a.pool.opentimestamps.org,https://b.pool.opentimestamps.org",
    ).split(",")
    PARTNER_ROOT_DIRS = [
        d for d in os.environ.get("PARTNER_ROOT_DIRS", "").split(",") if d
    ]
    # SHA-256 (hex, comma-separated) of the TSA signer certificates verify-anchors
    # trusts. Unset, every TSA receipt is reported as "TSA signer not pinned".
    TSA_CERT_SHA256 = [
        f.strip().lower().replace(":", "")
        for f in os.environ.get("TSA_CERT_SHA256", "").split(",")
        if f.strip()
    ]
    ANCHOR_INTERVAL_SECONDS = int(os.environ.get("ANCHOR_INTERVAL_SECONDS", "3600"))

    # OpenRouter provider slugs allowed to serve cloud-zdr calls, comma-separated
    # ("deepinfra,google-vertex"). Chat and embedding calls send them as
    # provider.only, and a response served by any other provider fails the call.
    # Empty (the default) pins nothing: any zero-retention provider may serve.
    ROUTE_CLOUD_ZDR_PROVIDERS = [
        p.strip()
        for p in os.environ.get("ROUTE_CLOUD_ZDR_PROVIDERS", "").split(",")
        if p.strip()
    ]

    # Seconds one local model call may take. A laptop reads a register page at a few
    # tokens a second; the run lease grows with it (stk.ledger.queue).
    ROUTE_LOCAL_TIMEOUT = int(os.environ.get("ROUTE_LOCAL_TIMEOUT", "120"))

    # The model each route serves for OCR and extraction (MODEL_LOCAL,
    # MODEL_CLOUD_ZDR, MODEL_CLOUD). Ingest queues work on the most private route
    # the policy allows that has a model; none means the file waits, unprocessed.
    # MODEL_ANTHROPIC (e.g. claude-opus-5-5, with ANTHROPIC_API_KEY) is last: Anthropic
    # keeps API data for a period, so a policy row must allow it, for public sources.
    # cloud-zdr defaults to Claude Haiku 5.5, served by zero-retention providers: on
    # 2026-10-31 it found every planted person and town in the extraction eval, where
    # Gemma 4 missed towns and looped on a photo's labels (docs/agent-eval.md);
    # MODEL_CLOUD_ZDR= (empty) turns it off. GOOGLE_VISION_API_KEY
    # turns on the vision route, Google Cloud Vision text detection, which the policy
    # prefers for OCR of ordinary sources: it reads text and never describes a picture.
    # OCR on OpenRouter (cloud-zdr, cloud) uses its own model. Google's models have
    # only zero-retention endpoints with Safety Retention, which an account set to
    # ZDR only refuses (checked 2026-11-22); of 19 models with a strict endpoint,
    # GPT-6.2 Sol, Opus 5.5, Kimi K3.1 Pro, GPT-6.2 Astra and Grok 4.7 read every
    # value on the cases' and demo's scans, Arabic handwriting included, and Sol
    # costs least of them (2026-11-22, docs/agent-eval.md). OCR_MODEL= (empty) uses
    # the route's model.
    OCR_MODEL = os.environ.get("OCR_MODEL", "openai/gpt-6.2-sol")
    # The first pass (triage, title, description, labels) on OpenRouter, for text,
    # photos and video. On the cases' 94 first passes GPT-6 Luna judged every item
    # "no evidence", as it should, and put no violence words on weather clips; on 18
    # synthetic posts it labelled the most alleged violations and refused none
    # (2026-11-22, docs/agent-eval.md). ASSESS_MODEL= (empty) uses the route's model.
    ASSESS_MODEL = os.environ.get("ASSESS_MODEL", "openai/gpt-6-luna")
    RUN_MODELS = {
        r: m
        for r, m in (
            (r, os.environ.get(f"MODEL_{r.upper().replace('-', '_')}", d))
            for r, d in (
                ("local", ""),
                ("cloud-zdr", "anthropic/claude-haiku-5.5"),
                ("cloud", ""),
                ("anthropic", ""),
                (
                    "vision",
                    "DOCUMENT_TEXT_DETECTION"
                    if os.environ.get("GOOGLE_VISION_API_KEY")
                    else "",
                ),
            )
        )
        if m
    }

    # Proactive agents (intake brief, linker) read across a case, sensitive sources
    # included. By default they run on OpenRouter's zero-retention route (cloud-zdr);
    # AGENT_ROUTE=local sends them to a private OpenAI-compatible endpoint
    # (ROUTE_LOCAL_BASE_URL: Ollama, vLLM, or one hosted on RunPod or Modal). The
    # policy table must also allow the route for each agent tool. Empty AGENT_MODEL
    # turns them off.
    AGENT_ROUTE = os.environ.get("AGENT_ROUTE", "cloud-zdr")
    AGENT_MODEL = os.environ.get("AGENT_MODEL", "deepseek/deepseek-v4.1-flash-1017")
    # Sent as reasoning_effort on every agent call. "none" keeps answers short and
    # fast; models that refuse to turn reasoning off need another level. The values
    # are OpenRouter's (docs, reasoning tokens, checked 2026-10-28).
    REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
    AGENT_REASONING = os.environ.get("AGENT_REASONING", "none")
    if AGENT_REASONING not in REASONING_EFFORTS:
        raise ValueError(
            f"AGENT_REASONING={AGENT_REASONING!r} is not one of {REASONING_EFFORTS}"
        )

    # Package export signs its cover with c2patool (ES256 cert chain and key, PEM).
    C2PA_SIGN_CERT = os.environ.get("C2PA_SIGN_CERT")
    C2PA_SIGN_KEY = os.environ.get("C2PA_SIGN_KEY")
