# Controversy Detector
# Detects controversial statements and topics that spark debate

import asyncio
import logging
from typing import List, Dict, Optional, Set
import re

logger = logging.getLogger(__name__)


# Controversial topic keywords (would be expanded significantly in production)
CONTROVERSIAL_TOPICS = {
    "politics": ["trump", "biden", "democrat", "republican", "election", "vote", "government", "congress"],
    "drama": ["beef", "drama", "exposed", "cancelled", "ban", "suspended", "lawsuit", "sued"],
    "accusations": ["racist", "sexist", "phobic", "predator", "scam", "fraud", "cheating", "lying"],
    "hot_takes": ["unpopular opinion", "controversial", "hot take", "gonna get cancelled", "hear me out"],
    "callouts": ["calling out", "need to talk about", "everyone knows", "hypocrite", "fake"],
}

# Phrases that indicate strong opinions
OPINION_INDICATORS = [
    "i think", "in my opinion", "honestly", "to be honest", "tbh",
    "i believe", "clearly", "obviously", "everyone knows", "nobody talks about",
    "the truth is", "here's the thing", "let me tell you", "i'm tired of",
    "sick of", "hate when", "love when", "best", "worst", "overrated", "underrated"
]

# Heated language patterns
HEATED_PATTERNS = [
    r'\b(f+u+c+k+|sh+i+t+|damn|hell)\b',
    r'\b(stupid|idiot|moron|dumb)\b',
    r'\b(trash|garbage|terrible|awful)\b',
    r'\b(hate|despise|can\'t stand)\b',
    r'!{2,}',  # Multiple exclamation marks
    r'\?{2,}',  # Multiple question marks
]


class ControversyDetector:
    """
    Detects controversial content that will spark discussion.
    
    Scoring factors:
    - Controversial topic mentions
    - Strong opinion language
    - Heated/emotional language
    - Trending topic cross-reference
    """
    
    def __init__(self):
        self._trending_topics: Set[str] = set()  # Would be updated from Twitter/X API
        self._streamer_context: Dict[str, List[str]] = {}  # Past controversies per streamer
    
    async def analyze(self, transcript: str) -> float:
        """
        Analyze transcript for controversy.
        
        Returns:
            Score from 0-100 indicating controversy level
        """
        if not transcript:
            return 0.0
        
        text_lower = transcript.lower()
        score = 0.0
        
        # Check for controversial topics
        topic_score = self._score_controversial_topics(text_lower)
        score += topic_score * 30  # Up to 30 points
        
        # Check for opinion indicators
        opinion_score = self._score_opinion_language(text_lower)
        score += opinion_score * 20  # Up to 20 points
        
        # Check for heated language
        heated_score = self._score_heated_language(text_lower)
        score += heated_score * 25  # Up to 25 points
        
        # Check for trending topic alignment
        trending_score = self._score_trending_alignment(text_lower)
        score += trending_score * 25  # Up to 25 points
        
        return min(100, score)
    
    def _score_controversial_topics(self, text: str) -> float:
        """Score based on controversial topic mentions."""
        total_matches = 0
        categories_matched = set()
        
        for category, keywords in CONTROVERSIAL_TOPICS.items():
            for keyword in keywords:
                if keyword in text:
                    total_matches += 1
                    categories_matched.add(category)
        
        # More categories = more controversial
        category_bonus = len(categories_matched) * 0.1
        base_score = min(1.0, total_matches * 0.15)
        
        return min(1.0, base_score + category_bonus)
    
    def _score_opinion_language(self, text: str) -> float:
        """Score based on opinion indicator phrases."""
        matches = sum(1 for indicator in OPINION_INDICATORS if indicator in text)
        return min(1.0, matches * 0.2)
    
    def _score_heated_language(self, text: str) -> float:
        """Score based on heated/emotional language."""
        matches = sum(1 for pattern in HEATED_PATTERNS if re.search(pattern, text, re.IGNORECASE))
        return min(1.0, matches * 0.25)
    
    def _score_trending_alignment(self, text: str) -> float:
        """Score based on alignment with trending topics."""
        if not self._trending_topics:
            return 0.0
        
        matches = sum(1 for topic in self._trending_topics if topic.lower() in text)
        return min(1.0, matches * 0.3)
    
    async def update_trending_topics(self, topics: List[str]) -> None:
        """Update the list of trending topics from external source."""
        self._trending_topics = set(t.lower() for t in topics)
        logger.info(f"Updated trending topics: {len(topics)} topics")
    
    def get_controversy_highlights(self, transcript: str) -> List[str]:
        """Extract the most controversial parts of a transcript."""
        sentences = transcript.split('.')
        scored_sentences = []
        
        for sentence in sentences:
            if len(sentence.strip()) < 10:
                continue
            # Quick scoring for each sentence
            score = 0
            text_lower = sentence.lower()
            
            for keywords in CONTROVERSIAL_TOPICS.values():
                if any(kw in text_lower for kw in keywords):
                    score += 2
            
            if any(indicator in text_lower for indicator in OPINION_INDICATORS[:5]):
                score += 1
            
            scored_sentences.append((sentence.strip(), score))
        
        # Return top controversial sentences
        scored_sentences.sort(key=lambda x: x[1], reverse=True)
        return [s[0] for s in scored_sentences[:3] if s[1] > 0]
