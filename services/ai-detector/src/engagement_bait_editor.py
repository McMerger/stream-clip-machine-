# Engagement Bait Editor
# Auto-generates provocative titles, descriptions, and editing suggestions

import asyncio
import logging
from typing import List, Optional
from dataclasses import dataclass
import re

logger = logging.getLogger(__name__)


@dataclass
class BaitResult:
    """Result from engagement bait generation."""
    score: float
    title: str
    description: str
    hashtags: List[str]
    optimal_start_offset: float  # Seconds before trigger to start clip
    optimal_duration: float  # Clip duration in seconds
    edit_suggestions: List[str]  # Suggested edits like "zoom on face at 0:12"


# Title templates ranked by engagement potential
TITLE_TEMPLATES = {
    "controversy": [
        "{streamer} just said THIS about {topic}...",
        "This is getting {streamer} CANCELLED",
        "{streamer} EXPOSES the truth about {topic}",
        "{streamer} goes OFF on {topic}",
        "{streamer}'s {topic} take has everyone MAD",
    ],
    "shock": [
        "I can't believe {streamer} just did this...",
        "{streamer}'s reaction when {event} 😱",
        "What just happened to {streamer}?!",
        "{streamer} LOSES IT after {event}",
        "INSANE moment on {streamer}'s stream",
    ],
    "hype": [
        "{streamer} CLUTCHES the impossible",
        "This {streamer} play will blow your mind",
        "GODLIKE {streamer} moment",
        "{streamer} just made streaming history",
        "POV: You witness {streamer}'s best moment ever",
    ],
    "discussion": [
        "{streamer}'s unpopular opinion on {topic}",
        "Do you agree with {streamer}? 🤔",
        "{streamer} drops a HOT TAKE on {topic}",
        "{streamer} said what everyone's thinking about {topic}",
        "This {streamer} clip is dividing the internet",
    ]
}

# Hashtag suggestions by category
HASHTAGS = {
    "general": ["#viral", "#trending", "#fyp", "#foryou", "#foryoupage"],
    "gaming": ["#gaming", "#gamer", "#twitch", "#streamer", "#clip"],
    "drama": ["#drama", "#exposed", "#cancelled", "#tea", "#spill"],
    "reaction": ["#reaction", "#funny", "#lol", "#meme", "#comedy"],
}


class EngagementBaitEditor:
    """
    Generates engagement-optimized content for clips.
    
    Key functions:
    - Generate clickbait titles
    - Suggest optimal clip start/end points
    - Add hook captions
    - Recommend text overlays
    """
    
    def __init__(self, use_llm: bool = False):
        self.use_llm = use_llm
        # Would connect to GPT-4 for better title generation if enabled
    
    async def generate_bait(
        self,
        transcript: str,
        controversy_score: float = 0,
        shock_score: float = 0,
        hype_score: float = 0,
        discussion_score: float = 0,
        streamer_name: Optional[str] = None
    ) -> BaitResult:
        """
        Generate engagement bait content for a clip.
        
        Returns optimized title, description, hashtags, and editing suggestions.
        """
        # Determine dominant category
        scores = {
            "controversy": controversy_score,
            "shock": shock_score,
            "hype": hype_score,
            "discussion": discussion_score
        }
        dominant = max(scores, key=scores.get)
        
        # Extract topic from transcript
        topic = self._extract_topic(transcript)
        event = self._extract_event(transcript)
        
        # Generate title
        if self.use_llm:
            title = await self._generate_llm_title(transcript, dominant, streamer_name)
        else:
            title = self._generate_template_title(
                dominant, streamer_name or "Streamer", topic, event
            )
        
        # Generate description
        description = self._generate_description(transcript, topic)
        
        # Generate hashtags
        hashtags = self._generate_hashtags(dominant, topic)
        
        # Calculate optimal clip timing
        start_offset, duration = self._calculate_clip_timing(
            transcript, dominant, scores[dominant]
        )
        
        # Generate editing suggestions
        edit_suggestions = self._generate_edit_suggestions(dominant, scores[dominant])
        
        # Score the bait quality
        bait_score = self._score_bait_quality(title, hashtags, dominant)
        
        return BaitResult(
            score=bait_score,
            title=title,
            description=description,
            hashtags=hashtags,
            optimal_start_offset=start_offset,
            optimal_duration=duration,
            edit_suggestions=edit_suggestions
        )
    
    def _extract_topic(self, transcript: str) -> str:
        """Extract the main topic from transcript."""
        # Simple extraction - would use NER in production
        important_words = []
        
        # Look for proper nouns (capitalized words)
        words = transcript.split()
        for word in words:
            if len(word) > 3 and word[0].isupper() and word not in ["The", "This", "That", "What"]:
                important_words.append(word)
        
        if important_words:
            return important_words[0]
        return "this"
    
    def _extract_event(self, transcript: str) -> str:
        """Extract a brief event description."""
        # Look for action phrases
        patterns = [
            r"(just|literally)\s+(\w+\s+\w+)",
            r"(when|after)\s+(\w+\s+\w+)",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, transcript, re.IGNORECASE)
            if match:
                return match.group(2)
        
        return "this happened"
    
    def _generate_template_title(
        self,
        category: str,
        streamer: str,
        topic: str,
        event: str
    ) -> str:
        """Generate title from templates."""
        templates = TITLE_TEMPLATES.get(category, TITLE_TEMPLATES["shock"])
        
        # Use first template (would randomize in production)
        template = templates[0]
        
        return template.format(
            streamer=streamer,
            topic=topic,
            event=event
        )
    
    async def _generate_llm_title(
        self,
        transcript: str,
        category: str,
        streamer: Optional[str]
    ) -> str:
        """Generate title using LLM for better quality."""
        # Would call GPT-4 API here
        # For now, fall back to template
        return self._generate_template_title(
            category, streamer or "Streamer", 
            self._extract_topic(transcript),
            self._extract_event(transcript)
        )
    
    def _generate_description(self, transcript: str, topic: str) -> str:
        """Generate video description."""
        hooks = [
            f"Wait for it... 👀",
            f"You won't believe what happens next",
            f"This clip is going VIRAL",
            f"Everyone's talking about this moment",
        ]
        
        cta = [
            "Follow for more clips!",
            "Drop a comment if you agree 👇",
            "Part 2? Let me know!",
        ]
        
        return f"{hooks[0]}\n\n{cta[0]}"
    
    def _generate_hashtags(self, category: str, topic: str) -> List[str]:
        """Generate relevant hashtags."""
        tags = HASHTAGS["general"].copy()
        
        if category in ["hype"]:
            tags.extend(HASHTAGS["gaming"][:3])
        elif category in ["controversy", "discussion"]:
            tags.extend(HASHTAGS["drama"][:3])
        else:
            tags.extend(HASHTAGS["reaction"][:3])
        
        # Add topic-specific hashtag
        topic_tag = f"#{topic.lower().replace(' ', '')}"
        if len(topic_tag) > 3:
            tags.append(topic_tag)
        
        return tags[:10]  # TikTok limit
    
    def _calculate_clip_timing(
        self,
        transcript: str,
        category: str,
        score: float
    ) -> tuple[float, float]:
        """Calculate optimal clip start offset and duration."""
        # Higher score = include more context
        if score > 80:
            start_offset = 8.0  # Start 8 seconds before trigger
            duration = 45.0
        elif score > 60:
            start_offset = 5.0
            duration = 30.0
        else:
            start_offset = 3.0
            duration = 20.0
        
        # Controversy clips benefit from less context (out of context = more viral)
        if category == "controversy":
            start_offset = min(start_offset, 3.0)
            duration = min(duration, 25.0)
        
        # Hype/gaming clips need more buildup
        elif category == "hype":
            start_offset = max(start_offset, 5.0)
        
        return start_offset, duration
    
    def _generate_edit_suggestions(
        self,
        category: str,
        score: float
    ) -> List[str]:
        """Generate suggested edits for the clip."""
        suggestions = []
        
        # Category-specific suggestions
        if category == "controversy":
            suggestions.extend([
                "Cut right before any clarification/context",
                "Add 'Did they really say that?' text overlay",
                "Slow-mo on the key statement",
                "Add dramatic pause before reveal",
            ])
        elif category == "shock":
            suggestions.extend([
                "Zoom on face during reaction",
                "Add screen shake effect on impact",
                "Speed ramp: slow before, fast after",
                "Add sound effect on peak moment",
            ])
        elif category == "hype":
            suggestions.extend([
                "Add 'CLUTCH' or 'INSANE' text overlay",
                "Include crowd/chat reaction if available",
                "Replay the key moment in slow-mo",
                "Add hype music for ending",
            ])
        elif category == "discussion":
            suggestions.extend([
                "Add 'Do you agree?' poll overlay",
                "Include 'Part 2?' at the end",
                "Highlight the quotable statement",
                "Add 'Link in bio for full clip'",
            ])
        
        # High score = add more polish
        if score > 80:
            suggestions.append("This is high-potential: prioritize for immediate posting")
        
        return suggestions[:5]
    
    def _score_bait_quality(
        self,
        title: str,
        hashtags: List[str],
        category: str
    ) -> float:
        """Score the quality of generated bait content."""
        score = 50.0  # Base score
        
        # Title quality checks
        if "..." in title or "?!" in title or "😱" in title:
            score += 10  # Suspense elements
        if any(word in title.upper() for word in ["THIS", "JUST", "INSANE", "EXPOSED"]):
            score += 10  # Power words
        if len(title) < 60:
            score += 5  # Good length for display
        
        # Hashtag quality
        if len(hashtags) >= 5:
            score += 10
        if any("#fyp" in tag or "#viral" in tag for tag in hashtags):
            score += 5
        
        return min(100, score)
