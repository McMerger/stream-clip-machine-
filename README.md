# Stream Clip Machine - README

A fully autonomous backend for viral stream clipping with **sub-5-second** clip-to-post speed.

## Features

- 🎥 **24/7 Stream Watching** - Auto-starts when streamers go live
- 🧠 **AI Viral Detection** - Controversy, shock, hype, social discussion scoring
- ⚡ **GPU-Accelerated Processing** - NVENC encoding, TensorRT inference
- 🚀 **Instant Posting** - Parallel upload to TikTok + YouTube + Instagram
- 💰 **Monetization Focused** - First to post = more views = more revenue

## Quick Start

```bash
# 1. Copy environment file
cp .env.example .env

# 2. Add your API keys to .env

# 3. Start the stack
docker-compose up -d

# 4. Add streamers via API
curl -X POST http://localhost:8080/api/v1/streamers \
  -H "Content-Type: application/json" \
  -d '{"name": "xQc", "platform": "twitch", "channel": "xqc"}'
```

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                     Go API Gateway (:8080)                   │
└───────────────────────────┬──────────────────────────────────┘
                            │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
┌───────────────┐   ┌───────────────┐   ┌───────────────┐
│ Stream Watcher│   │ AI Detector   │   │ Video Proc.   │
│   (Python)    │   │   (Python)    │   │    (C++)      │
│ Streamlink+   │   │ Whisper+      │   │ FFmpeg+       │
│ Rolling Buffer│   │ TensorRT      │   │ NVENC         │
└───────────────┘   └───────────────┘   └───────────────┘
                            │
                            ▼
               ┌──────────────────────┐
               │     Distributor       │
               │       (Java)          │
               │ TikTok + YouTube API  │
               └──────────────────────┘
```

## Services

| Service | Language | Port | Purpose |
|---------|----------|------|---------|
| Gateway | Go | 8080 | API, webhooks, orchestration |
| Stream Watcher | Python | - | HLS capture, buffer |
| AI Detector | Python | 8001 | Transcription, virality scoring |
| Video Processor | C++ | - | GPU clip extraction |
| Distributor | Java | 8002 | Multi-platform upload |

## Configuration

- `config/streamers.yaml` - Who to watch
- `config/social_accounts.yaml` - Upload accounts
- `.env` - API keys and secrets

## Requirements

- Docker + Docker Compose
- NVIDIA GPU (for GPU acceleration)
- API keys: Twitch, YouTube, TikTok
- ~32GB RAM recommended

## API Endpoints

```
GET  /api/v1/streamers       - List streamers
POST /api/v1/streamers       - Add streamer
GET  /api/v1/streams/active  - Active streams
GET  /api/v1/clips           - List clips
POST /api/v1/clips/:id/upload - Upload clip
GET  /api/v1/analytics       - Stats
```

## License

MIT
