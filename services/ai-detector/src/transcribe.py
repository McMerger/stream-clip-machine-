# Streaming Whisper Transcription
# Real-time audio-to-text with minimal latency

import asyncio
import logging
from typing import Optional, Dict, List
from dataclasses import dataclass
import numpy as np
from collections import deque

logger = logging.getLogger(__name__)


@dataclass
class TranscriptSegment:
    """A segment of transcribed text."""
    text: str
    start_time: float
    end_time: float
    confidence: float
    is_final: bool


@dataclass
class TranscriptionResult:
    """Result from processing an audio chunk."""
    text: str
    is_final: bool
    confidence: float
    segments: List[TranscriptSegment]


class StreamingTranscriber:
    """
    Real-time streaming transcription using OpenAI Whisper.
    
    Key optimizations:
    - Process audio in small chunks (1-2 seconds)
    - Maintain context window for better accuracy
    - Use TensorRT for 10x faster inference
    - GPU-based processing
    """
    
    def __init__(
        self,
        model_size: str = "base",  # tiny, base, small, medium, large
        use_tensorrt: bool = True,
        device: str = "cuda"
    ):
        self.model_size = model_size
        self.use_tensorrt = use_tensorrt
        self.device = device
        self.model = None
        
        # Per-stream buffers for context
        self._stream_buffers: Dict[str, deque] = {}
        self._stream_transcripts: Dict[str, List[str]] = {}
        
        # Audio processing settings
        self.sample_rate = 16000
        self.chunk_duration_seconds = 2.0  # Process every 2 seconds
        self.context_window_seconds = 10.0  # Keep 10s of context
    
    async def load_model(self) -> None:
        """Load the Whisper model."""
        logger.info(f"Loading Whisper model: {self.model_size}")
        
        try:
            if self.use_tensorrt:
                # TensorRT-optimized Whisper (10x faster)
                await self._load_tensorrt_model()
            else:
                # Standard Whisper
                await self._load_standard_model()
            
            logger.info("Whisper model loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load Whisper model: {e}")
            raise
    
    async def _load_tensorrt_model(self) -> None:
        """Load TensorRT-optimized model for maximum speed."""
        try:
            # Try whisper-tensorrt first (fastest)
            import whisper_tensorrt
            self.model = whisper_tensorrt.load_model(self.model_size)
            self._transcribe_fn = self._transcribe_tensorrt
            logger.info("Using TensorRT-optimized Whisper")
        except ImportError:
            logger.warning("whisper-tensorrt not available, falling back to faster-whisper")
            await self._load_faster_whisper()
    
    async def _load_faster_whisper(self) -> None:
        """Load faster-whisper (CTranslate2 backend, ~4x faster than vanilla)."""
        try:
            from faster_whisper import WhisperModel
            self.model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type="float16"  # Use FP16 for speed
            )
            self._transcribe_fn = self._transcribe_faster_whisper
            logger.info("Using faster-whisper (CTranslate2)")
        except ImportError:
            logger.warning("faster-whisper not available, using standard whisper")
            await self._load_standard_model()
    
    async def _load_standard_model(self) -> None:
        """Load standard OpenAI Whisper model."""
        import whisper
        self.model = whisper.load_model(self.model_size, device=self.device)
        self._transcribe_fn = self._transcribe_standard
        logger.info("Using standard OpenAI Whisper")
    
    async def process_chunk(
        self,
        audio_data: bytes,
        stream_id: str
    ) -> TranscriptionResult:
        """
        Process an audio chunk and return transcription.
        
        This is called continuously with new audio data.
        Returns partial results as they become available.
        """
        if self.model is None:
            raise RuntimeError("Model not loaded. Call load_model() first.")
        
        # Initialize stream buffer if needed
        if stream_id not in self._stream_buffers:
            self._stream_buffers[stream_id] = deque(maxlen=int(
                self.context_window_seconds * self.sample_rate * 2  # 16-bit audio
            ))
            self._stream_transcripts[stream_id] = []
        
        # Add to buffer
        self._stream_buffers[stream_id].extend(audio_data)
        
        # Convert buffer to numpy array
        audio_array = np.frombuffer(
            bytes(self._stream_buffers[stream_id]),
            dtype=np.int16
        ).astype(np.float32) / 32768.0
        
        # Run transcription
        result = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self._transcribe_fn(audio_array)
        )
        
        # Store transcript for context
        if result.is_final:
            self._stream_transcripts[stream_id].append(result.text)
            # Keep only recent transcripts
            if len(self._stream_transcripts[stream_id]) > 10:
                self._stream_transcripts[stream_id].pop(0)
        
        return result
    
    def _transcribe_tensorrt(self, audio: np.ndarray) -> TranscriptionResult:
        """Transcribe using TensorRT model."""
        import whisper_tensorrt
        result = self.model.transcribe(audio)
        return TranscriptionResult(
            text=result["text"].strip(),
            is_final=True,
            confidence=0.9,  # TensorRT doesn't provide confidence
            segments=[]
        )
    
    def _transcribe_faster_whisper(self, audio: np.ndarray) -> TranscriptionResult:
        """Transcribe using faster-whisper."""
        segments, info = self.model.transcribe(
            audio,
            beam_size=1,  # Faster with beam_size=1
            vad_filter=True,  # Skip silence
            vad_parameters=dict(min_silence_duration_ms=500)
        )
        
        text_parts = []
        transcript_segments = []
        
        for segment in segments:
            text_parts.append(segment.text)
            transcript_segments.append(TranscriptSegment(
                text=segment.text,
                start_time=segment.start,
                end_time=segment.end,
                confidence=segment.avg_logprob,
                is_final=True
            ))
        
        return TranscriptionResult(
            text=" ".join(text_parts).strip(),
            is_final=True,
            confidence=info.language_probability if hasattr(info, 'language_probability') else 0.9,
            segments=transcript_segments
        )
    
    def _transcribe_standard(self, audio: np.ndarray) -> TranscriptionResult:
        """Transcribe using standard Whisper."""
        import whisper
        result = self.model.transcribe(
            audio,
            fp16=True,
            language="en"
        )
        
        return TranscriptionResult(
            text=result["text"].strip(),
            is_final=True,
            confidence=0.9,
            segments=[
                TranscriptSegment(
                    text=seg["text"],
                    start_time=seg["start"],
                    end_time=seg["end"],
                    confidence=0.9,
                    is_final=True
                )
                for seg in result.get("segments", [])
            ]
        )
    
    def get_full_transcript(self, stream_id: str) -> str:
        """Get the full transcript for a stream."""
        if stream_id not in self._stream_transcripts:
            return ""
        return " ".join(self._stream_transcripts[stream_id])
    
    def clear_stream(self, stream_id: str) -> None:
        """Clear buffers for a stream (when stream ends)."""
        if stream_id in self._stream_buffers:
            del self._stream_buffers[stream_id]
        if stream_id in self._stream_transcripts:
            del self._stream_transcripts[stream_id]
