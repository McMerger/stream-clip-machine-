# Hype Detector
# Detects exciting/celebratory moments

import asyncio
import logging
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


# Hype indicator phrases
HYPE_PHRASES = [
    "let's go", "lets go", "les go", "lessgo",
    "pog", "poggers", "pogchamp", "pog champ",
    "clutch", "insane", "crazy", "massive", "huge",
    "goated", "goat", "cracked", "built different",
    "nailed it", "perfect", "flawless", "clean",
    "gg", "ez", "easy", "no problem",
    "victory", "won", "winner", "champion", "champ",
    "world record", "record", "first ever", "never done before",
    "legendary", "epic", "godlike", "godly", "god tier"
]

# Gaming-specific victory phrases
GAMING_VICTORY = [
    "victory royale", "winner winner", "champion", "#1",
    "dub", "w", "winning", "we did it", "finally"
]

# Celebration sounds/words
CELEBRATION_SOUNDS = [
    "woo", "wooo", "yeah", "yay", "yes", "yesss",
    "haha", "lol", "lmao", "rofl"
]


class HypeDetector:
    """
    Detects hype/excitement moments.
    
    Prime clipping opportunities:
    - Victory moments in games
    - Celebrations
    - Achievement unlocks
    - Crowd reactions (for IRL streams)
    """
    
    def __init__(self):
        # For chat velocity analysis
        self._chat_history: Dict[str, List[Dict]] = {}
    
    async def analyze(
        self,
        transcript: str,
        audio_features: Optional[Dict] = None,
        chat_messages: Optional[List[Dict]] = None
    ) -> float:
        """
        Analyze for hype/excitement.
        
        Args:
            transcript: Transcribed text
            audio_features: Audio analysis data
            chat_messages: Recent chat messages (for chat velocity)
        
        Returns:
            Score from 0-100
        """
        if not transcript and not audio_features:
            return 0.0
        
        score = 0.0
        
        # Text-based hype detection
        if transcript:
            text_score = self._analyze_text(transcript.lower())
            score += text_score * 35
        
        # Audio energy analysis
        if audio_features:
            audio_score = self._analyze_audio_energy(audio_features)
            score += audio_score * 35
        
        # Chat velocity (if available)
        if chat_messages:
            chat_score = self._analyze_chat_velocity(chat_messages)
            score += chat_score * 30
        
        return min(100, score)
    
    def _analyze_text(self, text: str) -> float:
        """Analyze text for hype indicators."""
        hype_matches = sum(1 for phrase in HYPE_PHRASES if phrase in text)
        gaming_matches = sum(1 for phrase in GAMING_VICTORY if phrase in text)
        celebration_matches = sum(1 for phrase in CELEBRATION_SOUNDS if phrase in text)
        
        # Count repeated letters (excitement: "yesssss", "letsgooo")
        repeat_pattern_count = 0
        for i in range(len(text) - 2):
            if text[i] == text[i+1] == text[i+2]:
                repeat_pattern_count += 1
        
        score = 0.0
        score += min(0.35, hype_matches * 0.08)
        score += min(0.25, gaming_matches * 0.12)
        score += min(0.2, celebration_matches * 0.06)
        score += min(0.2, repeat_pattern_count * 0.05)
        
        return min(1.0, score)
    
    def _analyze_audio_energy(self, features: Dict) -> float:
        """Analyze audio for excitement indicators."""
        score = 0.0
        
        # High sustained volume (cheering/celebrating)
        volume = features.get("volume_level", 0)
        if volume > 0.6:
            score += 0.3
        
        # Crowd noise detection
        if features.get("crowd_noise_detected"):
            score += 0.4
        
        # Music/sound effect detection (many games play victory music)
        if features.get("music_detected"):
            score += 0.2
        
        # Fast speech rate (excited talking)
        speech_rate = features.get("speech_rate", 1.0)
        if speech_rate > 1.3:
            score += 0.1
        
        return min(1.0, score)
    
    def _analyze_chat_velocity(self, messages: List[Dict]) -> float:
        """
        Analyze chat message velocity for hype spikes.
        
        During hype moments, chat often explodes with:
        - Rapid messages
        - Repeated emotes
        - POG variants
        """
        if not messages:
            return 0.0
        
        # Calculate messages per second
        if len(messages) < 2:
            return 0.0
        
        time_range_ms = messages[-1].get("timestamp_ms", 0) - messages[0].get("timestamp_ms", 0)
        if time_range_ms <= 0:
            return 0.0
        
        messages_per_second = len(messages) / (time_range_ms / 1000)
        
        # Check for emote spam
        emote_count = sum(
            1 for msg in messages 
            if any(emote in msg.get("text", "").lower() 
                   for emote in ["pog", "hype", "gg", "letsgo", "w"])
        )
        
        score = 0.0
        score += min(0.5, messages_per_second * 0.05)  # High velocity
        score += min(0.5, emote_count / max(len(messages), 1))  # Emote ratio
        
        return min(1.0, score)
    
    def track_chat_message(self, stream_id: str, message: Dict) -> None:
        """Track a chat message for velocity analysis."""
        if stream_id not in self._chat_history:
            self._chat_history[stream_id] = []
        
        self._chat_history[stream_id].append(message)
        
        # Keep only recent messages (last 30 seconds worth)
        current_ts = message.get("timestamp_ms", 0)
        self._chat_history[stream_id] = [
            m for m in self._chat_history[stream_id]
            if current_ts - m.get("timestamp_ms", 0) < 30000
        ]
