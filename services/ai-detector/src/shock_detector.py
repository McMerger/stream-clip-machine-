# Shock Detector
# Detects shocking/surprising moments through audio and text analysis

import asyncio
import logging
from typing import Dict, List, Optional
import re

logger = logging.getLogger(__name__)


# Shock indicator phrases
SHOCK_PHRASES = [
    "oh my god", "omg", "what the", "holy", "no way", "are you kidding",
    "i can't believe", "what just happened", "did that just", "wait what",
    "excuse me", "hold on", "bruh", "yo", "dude", "bro what",
    "that's insane", "that's crazy", "unbelievable", "impossible",
    "i'm shaking", "i'm literally", "dead", "i'm dead", "help",
    "streaming history", "never seen", "first time ever", "record"
]

# Phrases indicating something unexpected
SURPRISE_PHRASES = [
    "plot twist", "didn't expect", "out of nowhere", "suddenly",
    "just happened", "breaking", "just now", "live", "right now",
    "can't make this up", "you won't believe"
]


class ShockDetector:
    """
    Detects shocking/surprising moments.
    
    Combines:
    - Text analysis for shock phrases
    - Audio analysis for sudden changes
    - Pattern detection for unexpected events
    """
    
    def __init__(self):
        # Audio thresholds (normalized values)
        self.volume_spike_threshold = 0.7
        self.silence_threshold = 0.1
        self.pitch_change_threshold = 0.5
    
    async def analyze(
        self,
        transcript: str,
        audio_features: Optional[Dict] = None
    ) -> float:
        """
        Analyze for shock value.
        
        Args:
            transcript: Transcribed text
            audio_features: Dict containing:
                - volume_level: 0-1 normalized volume
                - volume_spike: bool if sudden volume increase
                - silence_detected: bool if sudden silence
                - pitch_variance: 0-1 pitch change magnitude
        
        Returns:
            Score from 0-100
        """
        if not transcript and not audio_features:
            return 0.0
        
        score = 0.0
        
        # Text-based shock detection
        if transcript:
            text_score = self._analyze_text(transcript.lower())
            score += text_score * 40  # Up to 40 points
        
        # Audio-based shock detection
        if audio_features:
            audio_score = self._analyze_audio(audio_features)
            score += audio_score * 60  # Up to 60 points (audio is more reliable)
        
        return min(100, score)
    
    def _analyze_text(self, text: str) -> float:
        """Analyze text for shock indicators."""
        shock_matches = sum(1 for phrase in SHOCK_PHRASES if phrase in text)
        surprise_matches = sum(1 for phrase in SURPRISE_PHRASES if phrase in text)
        
        # Check for exclamation patterns (shock often has lots of !!!)
        exclamation_count = text.count('!')
        caps_ratio = sum(1 for c in text if c.isupper()) / max(len(text), 1)
        
        score = 0.0
        score += min(0.4, shock_matches * 0.1)
        score += min(0.3, surprise_matches * 0.1)
        score += min(0.15, exclamation_count * 0.03)
        score += min(0.15, caps_ratio * 0.5)  # Lots of caps = shouting
        
        return min(1.0, score)
    
    def _analyze_audio(self, features: Dict) -> float:
        """Analyze audio features for shock indicators."""
        score = 0.0
        
        # Volume spike (screaming, sudden loud reaction)
        if features.get("volume_spike"):
            volume_level = features.get("volume_level", 0)
            if volume_level > self.volume_spike_threshold:
                score += 0.4
        
        # Sudden silence (dramatic pause, stunned reaction)
        if features.get("silence_detected"):
            score += 0.2
        
        # Pitch variance (voice cracking, excitement)
        pitch_variance = features.get("pitch_variance", 0)
        if pitch_variance > self.pitch_change_threshold:
            score += 0.25
        
        # Rapid speech detection
        if features.get("speech_rate", 0) > 1.5:  # 1.5x normal speed
            score += 0.15
        
        return min(1.0, score)
    
    async def extract_audio_features(self, audio_data: bytes) -> Dict:
        """
        Extract audio features from raw audio data.
        
        This is a simplified version. Production would use:
        - librosa for audio analysis
        - webrtcvad for voice activity detection
        - praat for pitch analysis
        """
        # Placeholder - would implement actual audio analysis
        return {
            "volume_level": 0.5,
            "volume_spike": False,
            "silence_detected": False,
            "pitch_variance": 0.3,
            "speech_rate": 1.0
        }
    
    def get_shock_moments(
        self,
        transcript: str,
        audio_timeline: List[Dict]
    ) -> List[Dict]:
        """
        Identify specific shock moments with timestamps.
        
        Args:
            transcript: Full transcript
            audio_timeline: List of {timestamp_ms, features} dicts
        
        Returns:
            List of {timestamp_ms, score, reason} for shock moments
        """
        moments = []
        
        for audio_point in audio_timeline:
            score = self._analyze_audio(audio_point.get("features", {}))
            if score > 0.5:
                moments.append({
                    "timestamp_ms": audio_point["timestamp_ms"],
                    "score": score * 100,
                    "reason": "audio_spike"
                })
        
        return sorted(moments, key=lambda x: x["score"], reverse=True)
