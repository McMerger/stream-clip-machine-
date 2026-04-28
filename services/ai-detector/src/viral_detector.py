# Viral Moment Detector - Main Scorer
# Combines all detection algorithms into a single virality score

import asyncio
import logging
from typing import Dict, List, Optional
from dataclasses import dataclass
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class ViralScore(BaseModel):
    """Complete virality assessment."""
    total_score: float  # 0-100
    controversy_score: float  # 0-100
    shock_score: float  # 0-100
    hype_score: float  # 0-100
    social_discussion_score: float  # 0-100
    engagement_bait_score: float  # 0-100
    should_clip: bool
    suggested_title: str
    suggested_hashtags: List[str]
    clip_start_offset_seconds: float  # When to start the clip (relative to trigger)
    clip_duration_seconds: float  # How long the clip should be


@dataclass
class DetectorWeights:
    """Weights for each detection component."""
    controversy: float = 0.25
    shock: float = 0.20
    hype: float = 0.15
    social_discussion: float = 0.25
    engagement_bait: float = 0.15


class ViralityScorer:
    """
    Combines all viral moment detectors into a unified scoring system.
    
    The scoring algorithm:
    1. Run all detectors in parallel
    2. Weight each score according to configuration
    3. Apply bonuses for multiple high scores (compounding effect)
    4. Generate clip suggestions if threshold is met
    """
    
    def __init__(
        self,
        controversy_detector,
        shock_detector,
        hype_detector,
        social_discussion_detector,
        engagement_bait_editor,
        weights: Optional[DetectorWeights] = None,
        clip_threshold: float = 70.0
    ):
        self.controversy_detector = controversy_detector
        self.shock_detector = shock_detector
        self.hype_detector = hype_detector
        self.social_discussion_detector = social_discussion_detector
        self.engagement_bait_editor = engagement_bait_editor
        self.weights = weights or DetectorWeights()
        self.clip_threshold = clip_threshold
        
        # Historical data for learning
        self._score_history: Dict[str, List[ViralScore]] = {}
    
    async def score_moment(
        self,
        transcript: str,
        audio_features: Dict,
        stream_id: str,
        streamer_name: Optional[str] = None
    ) -> ViralScore:
        """
        Score a moment for viral potential.
        
        Args:
            transcript: The transcribed text
            audio_features: Audio analysis features (volume, pitch, etc.)
            stream_id: Unique stream identifier
            streamer_name: Name of the streamer (for title generation)
        """
        # Run all detectors in parallel for speed
        controversy_task = asyncio.create_task(
            self.controversy_detector.analyze(transcript)
        )
        shock_task = asyncio.create_task(
            self.shock_detector.analyze(transcript, audio_features)
        )
        hype_task = asyncio.create_task(
            self.hype_detector.analyze(transcript, audio_features)
        )
        social_task = asyncio.create_task(
            self.social_discussion_detector.analyze(transcript)
        )
        
        # Wait for all detectors
        controversy_score = await controversy_task
        shock_score = await shock_task
        hype_score = await hype_task
        social_score = await social_task
        
        # Calculate weighted total
        weighted_total = (
            controversy_score * self.weights.controversy +
            shock_score * self.weights.shock +
            hype_score * self.weights.hype +
            social_score * self.weights.social_discussion
        )
        
        # Apply compounding bonus for multiple high scores
        high_scores = sum(1 for s in [controversy_score, shock_score, hype_score, social_score] if s > 60)
        if high_scores >= 3:
            weighted_total *= 1.2  # 20% bonus for 3+ high scores
        elif high_scores >= 2:
            weighted_total *= 1.1  # 10% bonus for 2 high scores
        
        # Cap at 100
        weighted_total = min(100, weighted_total)
        
        # Determine if we should clip
        should_clip = weighted_total >= self.clip_threshold
        
        # Generate engagement bait content if clipping
        engagement_score = 0
        suggested_title = ""
        suggested_hashtags = []
        clip_start = 5.0  # Default: start 5 seconds before trigger
        clip_duration = 30.0  # Default: 30 second clips
        
        if should_clip:
            bait_result = await self.engagement_bait_editor.generate_bait(
                transcript=transcript,
                controversy_score=controversy_score,
                streamer_name=streamer_name
            )
            engagement_score = bait_result.score
            suggested_title = bait_result.title
            suggested_hashtags = bait_result.hashtags
            clip_start = bait_result.optimal_start_offset
            clip_duration = bait_result.optimal_duration
            
            # Update total with engagement bait score
            weighted_total = (
                weighted_total * (1 - self.weights.engagement_bait) +
                engagement_score * self.weights.engagement_bait
            )
        
        score = ViralScore(
            total_score=round(weighted_total, 1),
            controversy_score=round(controversy_score, 1),
            shock_score=round(shock_score, 1),
            hype_score=round(hype_score, 1),
            social_discussion_score=round(social_score, 1),
            engagement_bait_score=round(engagement_score, 1),
            should_clip=should_clip,
            suggested_title=suggested_title,
            suggested_hashtags=suggested_hashtags,
            clip_start_offset_seconds=clip_start,
            clip_duration_seconds=clip_duration
        )
        
        # Store for learning
        if stream_id not in self._score_history:
            self._score_history[stream_id] = []
        self._score_history[stream_id].append(score)
        
        if should_clip:
            logger.info(
                f"🔥 VIRAL MOMENT DETECTED! Score: {weighted_total:.1f} "
                f"(C:{controversy_score:.0f} S:{shock_score:.0f} "
                f"H:{hype_score:.0f} D:{social_score:.0f})"
            )
        
        return score
    
    def get_recent_scores(self, stream_id: str, count: int = 10) -> List[ViralScore]:
        """Get recent scores for a stream."""
        if stream_id not in self._score_history:
            return []
        return self._score_history[stream_id][-count:]
    
    def adjust_threshold(self, stream_id: str, performance_data: Dict) -> None:
        """
        Adjust clip threshold based on clip performance.
        Called with data about how previous clips performed.
        """
        # This would implement a feedback loop:
        # - If clips are performing well, lower threshold to get more
        # - If clips are performing poorly, raise threshold
        pass
