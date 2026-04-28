# AI Detector Service - RabbitMQ Consumer
# Receives audio chunks and sends back virality scores

import asyncio
import logging
import os
import json
import base64
from typing import Optional

import aio_pika
from aio_pika import Message, DeliveryMode

from transcribe import StreamingTranscriber
from viral_detector import ViralityScorer
from controversy_detector import ControversyDetector
from shock_detector import ShockDetector
from hype_detector import HypeDetector
from social_discussion_detector import SocialDiscussionDetector
from engagement_bait_editor import EngagementBaitEditor

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AIDetectorConsumer:
    """
    RabbitMQ consumer for AI detection.
    
    Receives audio chunks from Stream Watcher,
    processes them, and sends back virality scores.
    """
    
    def __init__(self):
        self.rabbitmq_url = os.getenv('RABBITMQ_URL', 'amqp://guest:guest@localhost:5672')
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        
        # Initialize AI components
        self.transcriber: Optional[StreamingTranscriber] = None
        self.virality_scorer: Optional[ViralityScorer] = None
        
        # Queues
        self.QUEUE_AUDIO = 'ai.audio_chunks'
        self.QUEUE_SCORES = 'ai.virality_scores'
        self.QUEUE_CLIP_TRIGGER = 'stream.clip_trigger'
        
        # Clip threshold
        self.clip_threshold = float(os.getenv('CLIP_THRESHOLD', '70'))
    
    async def initialize_models(self) -> None:
        """Load AI models."""
        logger.info("Loading AI models...")
        
        self.transcriber = StreamingTranscriber(
            model_size=os.getenv('WHISPER_MODEL', 'base'),
            use_tensorrt=os.getenv('USE_TENSORRT', 'false').lower() == 'true'
        )
        await self.transcriber.load_model()
        
        self.virality_scorer = ViralityScorer(
            controversy_detector=ControversyDetector(),
            shock_detector=ShockDetector(),
            hype_detector=HypeDetector(),
            social_discussion_detector=SocialDiscussionDetector(),
            engagement_bait_editor=EngagementBaitEditor()
        )
        
        logger.info("AI models loaded!")
    
    async def connect(self) -> None:
        """Connect to RabbitMQ."""
        self.connection = await aio_pika.connect_robust(self.rabbitmq_url)
        self.channel = await self.connection.channel()
        
        # Set prefetch to process one at a time (AI is slow)
        await self.channel.set_qos(prefetch_count=1)
        
        # Declare queues
        await self.channel.declare_queue(self.QUEUE_AUDIO, durable=True)
        await self.channel.declare_queue(self.QUEUE_SCORES, durable=True)
        await self.channel.declare_queue(self.QUEUE_CLIP_TRIGGER, durable=True)
        
        logger.info("Connected to RabbitMQ")
    
    async def send_message(self, queue: str, data: dict) -> None:
        """Send a message to a queue."""
        message = Message(
            json.dumps(data).encode(),
            delivery_mode=DeliveryMode.PERSISTENT
        )
        await self.channel.default_exchange.publish(message, routing_key=queue)
    
    async def process_audio(self, message: aio_pika.IncomingMessage) -> None:
        """Process incoming audio chunk."""
        async with message.process():
            try:
                data = json.loads(message.body.decode())
                stream_id = data['stream_id']
                audio_data = base64.b64decode(data['audio_data'])
                timestamp_ms = data['timestamp_ms']
                
                # Transcribe
                transcript_result = await self.transcriber.process_chunk(
                    audio_data=audio_data,
                    stream_id=stream_id
                )
                
                if not transcript_result.text.strip():
                    return  # No speech detected
                
                # Score for virality
                score = await self.virality_scorer.score_moment(
                    transcript=transcript_result.text,
                    audio_features={},  # Would extract from audio
                    stream_id=stream_id
                )
                
                # Send score back
                await self.send_message(self.QUEUE_SCORES, {
                    'stream_id': stream_id,
                    'timestamp_ms': timestamp_ms,
                    'transcript': transcript_result.text,
                    'score': score.dict()
                })
                
                # Trigger clip if above threshold
                if score.should_clip and score.total_score >= self.clip_threshold:
                    logger.info(f"🔥 VIRAL MOMENT! Score: {score.total_score}")
                    
                    await self.send_message(self.QUEUE_CLIP_TRIGGER, {
                        'stream_id': stream_id,
                        'timestamp_ms': timestamp_ms,
                        'transcript': transcript_result.text,
                        'virality_score': score.total_score,
                        'title': score.suggested_title,
                        'hashtags': score.suggested_hashtags,
                        'start_offset_seconds': score.clip_start_offset_seconds,
                        'duration_seconds': score.clip_duration_seconds
                    })
                
            except Exception as e:
                logger.error(f"Error processing audio: {e}", exc_info=True)
    
    async def start(self) -> None:
        """Start consuming messages."""
        await self.initialize_models()
        await self.connect()
        
        queue = await self.channel.get_queue(self.QUEUE_AUDIO)
        await queue.consume(self.process_audio)
        
        logger.info("AI Detector consumer started")
        
        # Keep running
        while True:
            await asyncio.sleep(1)
    
    async def stop(self) -> None:
        """Stop the consumer."""
        if self.connection:
            await self.connection.close()


async def main():
    consumer = AIDetectorConsumer()
    await consumer.start()


if __name__ == "__main__":
    asyncio.run(main())
