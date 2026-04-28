# AI Detection Service - Main Entry Point
# FastAPI server for real-time viral moment detection

import asyncio
import logging
from typing import Optional
from contextlib import asynccontextmanager
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
import uvicorn

from transcribe import StreamingTranscriber
from viral_detector import ViralityScorer
from controversy_detector import ControversyDetector
from shock_detector import ShockDetector
from hype_detector import HypeDetector
from social_discussion_detector import SocialDiscussionDetector
from engagement_bait_editor import EngagementBaitEditor

logger = logging.getLogger(__name__)

# Global instances
transcriber: Optional[StreamingTranscriber] = None
virality_scorer: Optional[ViralityScorer] = None


class AudioChunk(BaseModel):
    """Audio chunk for real-time processing."""
    data: bytes
    stream_id: str
    timestamp_ms: int


class ClipRequest(BaseModel):
    """Request to analyze a potential clip."""
    transcript: str
    audio_features: dict
    stream_id: str
    timestamp_ms: int


class ViralScore(BaseModel):
    """Virality score response."""
    total_score: float
    controversy_score: float
    shock_score: float
    hype_score: float
    social_discussion_score: float
    engagement_bait_score: float
    should_clip: bool
    suggested_title: str
    suggested_hashtags: list[str]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize models on startup."""
    global transcriber, virality_scorer
    
    logger.info("Loading AI models...")
    
    # Initialize transcriber (Whisper)
    transcriber = StreamingTranscriber()
    await transcriber.load_model()
    
    # Initialize virality scorer
    virality_scorer = ViralityScorer(
        controversy_detector=ControversyDetector(),
        shock_detector=ShockDetector(),
        hype_detector=HypeDetector(),
        social_discussion_detector=SocialDiscussionDetector(),
        engagement_bait_editor=EngagementBaitEditor()
    )
    
    logger.info("AI models loaded!")
    yield
    
    # Cleanup
    logger.info("Shutting down AI service...")


app = FastAPI(
    title="Stream Clip Machine - AI Detector",
    description="Real-time viral moment detection for live streams",
    version="1.0.0",
    lifespan=lifespan
)


@app.post("/transcribe/chunk")
async def transcribe_chunk(chunk: AudioChunk) -> dict:
    """
    Process an audio chunk in real-time.
    Returns partial transcript as it's being generated.
    """
    if not transcriber:
        return {"error": "Transcriber not initialized"}
    
    result = await transcriber.process_chunk(
        audio_data=chunk.data,
        stream_id=chunk.stream_id
    )
    
    return {
        "stream_id": chunk.stream_id,
        "text": result.text,
        "is_final": result.is_final,
        "confidence": result.confidence
    }


@app.post("/analyze/score", response_model=ViralScore)
async def analyze_virality(request: ClipRequest) -> ViralScore:
    """
    Analyze a moment for viral potential.
    This is called continuously on the transcript stream.
    """
    if not virality_scorer:
        return ViralScore(
            total_score=0,
            controversy_score=0,
            shock_score=0,
            hype_score=0,
            social_discussion_score=0,
            engagement_bait_score=0,
            should_clip=False,
            suggested_title="",
            suggested_hashtags=[]
        )
    
    score = await virality_scorer.score_moment(
        transcript=request.transcript,
        audio_features=request.audio_features,
        stream_id=request.stream_id
    )
    
    return score


@app.post("/analyze/realtime")
async def analyze_realtime(
    stream_id: str,
    audio_data: bytes,
    background_tasks: BackgroundTasks
) -> dict:
    """
    Full real-time analysis pipeline:
    1. Transcribe audio
    2. Score for virality
    3. Return clip decision
    
    This is the main endpoint for the stream watcher.
    """
    # Transcribe
    transcript_result = await transcriber.process_chunk(audio_data, stream_id)
    
    if not transcript_result.is_final:
        return {
            "status": "processing",
            "partial_transcript": transcript_result.text
        }
    
    # Score virality
    score = await virality_scorer.score_moment(
        transcript=transcript_result.text,
        audio_features={},  # Would extract from audio_data
        stream_id=stream_id
    )
    
    return {
        "status": "analyzed",
        "transcript": transcript_result.text,
        "virality_score": score.total_score,
        "should_clip": score.should_clip,
        "suggested_title": score.suggested_title if score.should_clip else None
    }


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint."""
    return {
        "status": "healthy",
        "transcriber_loaded": transcriber is not None,
        "scorer_loaded": virality_scorer is not None
    }


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8001,
        reload=False,
        workers=1  # Single worker for GPU model sharing
    )
