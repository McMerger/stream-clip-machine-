# Social Discussion Detector
# Detects moments that will spark social media discussions

import asyncio
import logging
from typing import List, Dict, Set, Optional
import re

logger = logging.getLogger(__name__)


# Topics that tend to go viral
VIRAL_TOPIC_CATEGORIES = {
    "celebrities": [
        "elon", "musk", "kanye", "ye", "taylor", "swift", "drake",
        "mrbeast", "pewdiepie", "ninja", "pokimane", "asmongold"
    ],
    "tech_drama": [
        "twitter", "x.com", "meta", "facebook", "youtube", "tiktok",
        "banned", "demonetized", "algorithm", "shadowban"
    ],
    "current_events": [
        "breaking", "just announced", "confirmed", "leaked",
        "exclusive", "exposed", "revealed", "admitted"
    ],
    "relationships": [
        "dating", "breakup", "cheating", "divorce", "married",
        "together", "split", "ex", "relationship"
    ],
    "money": [
        "million", "billion", "salary", "net worth", "income",
        "scam", "bankrupt", "sold", "deal", "contract"
    ]
}

# Quote-worthy patterns
QUOTABLE_PATTERNS = [
    r'"[^"]{10,100}"',  # Direct quotes
    r"i['']m (never|always|done|tired|sick)",
    r"here['']s (the thing|my take|what i think)",
    r"everyone (needs to|should|knows)",
    r"people don['']t (realize|understand|know)",
    r"the (truth|reality|fact) is",
]

# Prediction/claim patterns
PREDICTION_PATTERNS = [
    r"(will|gonna|going to) (happen|fail|win|lose|blow up)",
    r"i (predict|bet|guarantee)",
    r"mark my words",
    r"calling it (now|right now)",
    r"(this|that) (won't|will) age well",
]


class SocialDiscussionDetector:
    """
    Detects moments likely to spark social media discussions.
    
    These are clips that:
    - Reference hot topics
    - Make bold claims or predictions
    - Contain quotable statements
    - Touch on divisive subjects
    """
    
    def __init__(self):
        self._trending_topics: Set[str] = set()
        self._recent_viral_topics: List[str] = []  # Topics that went viral recently
    
    async def analyze(self, transcript: str) -> float:
        """
        Analyze transcript for social discussion potential.
        
        Returns:
            Score from 0-100
        """
        if not transcript:
            return 0.0
        
        text_lower = transcript.lower()
        score = 0.0
        
        # Check viral topic mentions
        topic_score = self._score_viral_topics(text_lower)
        score += topic_score * 25
        
        # Check for quotable statements
        quote_score = self._score_quotability(transcript)
        score += quote_score * 25
        
        # Check for predictions/bold claims
        prediction_score = self._score_predictions(text_lower)
        score += prediction_score * 20
        
        # Check trending topic alignment
        trending_score = self._score_trending_alignment(text_lower)
        score += trending_score * 20
        
        # Check for "discussion bait" patterns
        discussion_score = self._score_discussion_patterns(text_lower)
        score += discussion_score * 10
        
        return min(100, score)
    
    def _score_viral_topics(self, text: str) -> float:
        """Score based on viral topic mentions."""
        matches = 0
        categories_hit = set()
        
        for category, topics in VIRAL_TOPIC_CATEGORIES.items():
            for topic in topics:
                if topic in text:
                    matches += 1
                    categories_hit.add(category)
        
        base_score = min(0.7, matches * 0.1)
        category_bonus = len(categories_hit) * 0.1
        
        return min(1.0, base_score + category_bonus)
    
    def _score_quotability(self, text: str) -> float:
        """Score based on how quotable the text is."""
        quote_matches = sum(
            1 for pattern in QUOTABLE_PATTERNS 
            if re.search(pattern, text, re.IGNORECASE)
        )
        
        # Check for strong declarative statements
        strong_statements = len(re.findall(
            r'\b(is|are|was|were)\s+(the\s+)?(best|worst|greatest|terrible)',
            text, re.IGNORECASE
        ))
        
        score = min(0.6, quote_matches * 0.2)
        score += min(0.4, strong_statements * 0.15)
        
        return min(1.0, score)
    
    def _score_predictions(self, text: str) -> float:
        """Score based on predictions and bold claims."""
        prediction_matches = sum(
            1 for pattern in PREDICTION_PATTERNS
            if re.search(pattern, text, re.IGNORECASE)
        )
        
        return min(1.0, prediction_matches * 0.3)
    
    def _score_trending_alignment(self, text: str) -> float:
        """Score based on alignment with current trending topics."""
        if not self._trending_topics:
            return 0.0
        
        matches = sum(1 for topic in self._trending_topics if topic.lower() in text)
        return min(1.0, matches * 0.4)
    
    def _score_discussion_patterns(self, text: str) -> float:
        """Score based on patterns that invite discussion."""
        discussion_patterns = [
            r"what do you (think|guys think)",
            r"(agree|disagree)\s*\?",
            r"thoughts\s*\?",
            r"am i (wrong|right|crazy)",
            r"is (this|that|it) (just me|only me)",
            r"change my mind",
        ]
        
        matches = sum(
            1 for pattern in discussion_patterns
            if re.search(pattern, text, re.IGNORECASE)
        )
        
        return min(1.0, matches * 0.4)
    
    async def update_trending_topics(self, topics: List[str]) -> None:
        """Update trending topics from external source (Twitter/X, Reddit)."""
        self._trending_topics = set(topics)
        logger.info(f"Updated {len(topics)} trending topics for discussion detection")
    
    def extract_discussion_hooks(self, transcript: str) -> List[str]:
        """Extract specific phrases that could spark discussion."""
        hooks = []
        
        # Find quotable phrases
        for pattern in QUOTABLE_PATTERNS:
            matches = re.findall(pattern, transcript, re.IGNORECASE)
            hooks.extend(matches)
        
        # Find predictions
        for pattern in PREDICTION_PATTERNS:
            matches = re.findall(pattern, transcript, re.IGNORECASE)
            hooks.extend(matches)
        
        return hooks[:5]  # Top 5 hooks
