# Stream Watcher Service - Main Entry Point
# Connects to RabbitMQ for inter-service communication

import asyncio
import logging
import os
import json
import signal
from typing import Optional

import aio_pika
from aio_pika import Message, DeliveryMode

from watcher import StreamWatcher, StreamConfig, MultiStreamManager
from schedule_tracker import ScheduleTracker, StreamerInfo, Platform

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class StreamWatcherService:
    """
    Main service that:
    1. Listens for 'stream.start' commands from Gateway
    2. Watches streams and captures video
    3. Sends audio chunks to AI Detector via RabbitMQ
    4. Sends clip requests to Video Processor
    """
    
    def __init__(self):
        self.rabbitmq_url = os.getenv('RABBITMQ_URL', 'amqp://guest:guest@localhost:5672')
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.stream_manager = MultiStreamManager(max_concurrent=10)
        self.running = False
        
        # Queues
        self.QUEUE_COMMANDS = 'stream.commands'
        self.QUEUE_AUDIO = 'ai.audio_chunks'
        self.QUEUE_CLIP_REQUEST = 'video.clip_requests'
        self.QUEUE_EVENTS = 'stream.events'
    
    async def connect(self) -> None:
        """Connect to RabbitMQ."""
        logger.info(f"Connecting to RabbitMQ: {self.rabbitmq_url}")
        
        self.connection = await aio_pika.connect_robust(self.rabbitmq_url)
        self.channel = await self.connection.channel()
        
        # Declare queues
        await self.channel.declare_queue(self.QUEUE_COMMANDS, durable=True)
        await self.channel.declare_queue(self.QUEUE_AUDIO, durable=True)
        await self.channel.declare_queue(self.QUEUE_CLIP_REQUEST, durable=True)
        await self.channel.declare_queue(self.QUEUE_EVENTS, durable=True)
        
        logger.info("Connected to RabbitMQ successfully")
    
    async def send_message(self, queue: str, data: dict) -> None:
        """Send a message to a queue."""
        if not self.channel:
            logger.error("Not connected to RabbitMQ")
            return
        
        message = Message(
            json.dumps(data).encode(),
            delivery_mode=DeliveryMode.PERSISTENT
        )
        
        await self.channel.default_exchange.publish(
            message,
            routing_key=queue
        )
    
    async def handle_command(self, message: aio_pika.IncomingMessage) -> None:
        """Handle incoming commands from Gateway."""
        async with message.process():
            try:
                data = json.loads(message.body.decode())
                command = data.get('command')
                
                logger.info(f"Received command: {command}")
                
                if command == 'start_watching':
                    await self.start_watching(data)
                elif command == 'stop_watching':
                    await self.stop_watching(data)
                elif command == 'extract_clip':
                    await self.request_clip_extraction(data)
                else:
                    logger.warning(f"Unknown command: {command}")
                    
            except Exception as e:
                logger.error(f"Error handling command: {e}")
    
    async def start_watching(self, data: dict) -> None:
        """Start watching a stream."""
        config = StreamConfig(
            streamer_name=data['streamer_name'],
            platform=data['platform'],
            channel_id=data['channel_id'],
            buffer_duration_seconds=data.get('buffer_duration', 300),
            quality=data.get('quality', 'best')
        )
        
        def on_audio_data(audio_bytes: bytes):
            """Callback for audio data - send to AI detector."""
            asyncio.create_task(self.send_audio_for_analysis(
                stream_id=f"{config.platform}:{config.channel_id}",
                audio_data=audio_bytes
            ))
        
        success = self.stream_manager.add_stream(config, on_audio_data)
        
        # Send event
        await self.send_message(self.QUEUE_EVENTS, {
            'event': 'stream_watching_started',
            'stream_id': f"{config.platform}:{config.channel_id}",
            'streamer': config.streamer_name,
            'success': success
        })
        
        logger.info(f"Started watching {config.streamer_name}")
    
    async def stop_watching(self, data: dict) -> None:
        """Stop watching a stream."""
        platform = data['platform']
        channel_id = data['channel_id']
        
        self.stream_manager.remove_stream(platform, channel_id)
        
        await self.send_message(self.QUEUE_EVENTS, {
            'event': 'stream_watching_stopped',
            'stream_id': f"{platform}:{channel_id}"
        })
    
    async def send_audio_for_analysis(self, stream_id: str, audio_data: bytes) -> None:
        """Send audio chunk to AI detector for transcription and analysis."""
        import base64
        
        await self.send_message(self.QUEUE_AUDIO, {
            'stream_id': stream_id,
            'audio_data': base64.b64encode(audio_data).decode('utf-8'),
            'timestamp_ms': int(asyncio.get_event_loop().time() * 1000)
        })
    
    async def request_clip_extraction(self, data: dict) -> None:
        """Request clip extraction from video processor."""
        stream_id = data['stream_id']
        platform, channel_id = stream_id.split(':')
        
        watcher = self.stream_manager.get_watcher(platform, channel_id)
        if not watcher:
            logger.error(f"No watcher found for {stream_id}")
            return
        
        # Extract raw clip data from buffer
        clip_data = watcher.extract_clip(
            seconds_ago=data.get('start_offset_seconds', 30),
            duration=data.get('duration_seconds', 30)
        )
        
        # Send to video processor
        import base64
        await self.send_message(self.QUEUE_CLIP_REQUEST, {
            'clip_id': data['clip_id'],
            'stream_id': stream_id,
            'raw_video_data': base64.b64encode(clip_data).decode('utf-8'),
            'title': data.get('title', ''),
            'captions': data.get('captions', []),
            'caption_style': data.get('caption_style', 'tiktok')
        })
        
        logger.info(f"Sent clip extraction request: {data['clip_id']}")
    
    async def start(self) -> None:
        """Start the service."""
        await self.connect()
        
        # Start consuming commands
        queue = await self.channel.get_queue(self.QUEUE_COMMANDS)
        await queue.consume(self.handle_command)
        
        self.running = True
        logger.info("Stream Watcher Service started")
        
        # Keep running
        while self.running:
            await asyncio.sleep(1)
    
    async def stop(self) -> None:
        """Stop the service."""
        self.running = False
        self.stream_manager.stop_all()
        
        if self.connection:
            await self.connection.close()
        
        logger.info("Stream Watcher Service stopped")


async def main():
    service = StreamWatcherService()
    
    # Handle shutdown signals
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda: asyncio.create_task(service.stop()))
    
    await service.start()


if __name__ == "__main__":
    asyncio.run(main())
