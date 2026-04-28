# Stream Watcher Service
# Real-time HLS stream capture with rolling buffer

import asyncio
import logging
from typing import Dict, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
import subprocess
import threading
from collections import deque
import io

logger = logging.getLogger(__name__)


@dataclass
class StreamConfig:
    """Configuration for a stream to watch."""
    streamer_name: str
    platform: str  # twitch, youtube, kick
    channel_id: str
    buffer_duration_seconds: int = 300  # 5 minutes
    quality: str = "best"


@dataclass
class BufferChunk:
    """A chunk of video data in the rolling buffer."""
    data: bytes
    timestamp: datetime
    duration_ms: int
    keyframe: bool = False


class RollingBuffer:
    """
    Memory-efficient rolling buffer that keeps the last N seconds of video.
    Optimized for instant clip extraction.
    """
    
    def __init__(self, max_duration_seconds: int = 300):
        self.max_duration_seconds = max_duration_seconds
        self.chunks: deque[BufferChunk] = deque()
        self.total_duration_ms: int = 0
        self.lock = threading.Lock()
        self.keyframe_index: Dict[int, int] = {}  # timestamp_ms -> chunk_index
    
    def add_chunk(self, chunk: BufferChunk) -> None:
        """Add a chunk to the buffer, removing old chunks if necessary."""
        with self.lock:
            self.chunks.append(chunk)
            self.total_duration_ms += chunk.duration_ms
            
            # Index keyframes for fast seeking
            if chunk.keyframe:
                self.keyframe_index[chunk.timestamp.timestamp() * 1000] = len(self.chunks) - 1
            
            # Remove old chunks
            max_duration_ms = self.max_duration_seconds * 1000
            while self.total_duration_ms > max_duration_ms and self.chunks:
                removed = self.chunks.popleft()
                self.total_duration_ms -= removed.duration_ms
    
    def get_clip(self, start_offset_seconds: float, duration_seconds: float) -> bytes:
        """
        Extract a clip from the buffer.
        start_offset_seconds: How many seconds ago to start (e.g., 30 = 30 seconds ago)
        duration_seconds: Length of clip to extract
        """
        with self.lock:
            # Find the nearest keyframe before the start point
            target_start_ms = self.total_duration_ms - (start_offset_seconds * 1000)
            
            clip_data = io.BytesIO()
            current_ms = 0
            
            for chunk in self.chunks:
                chunk_end_ms = current_ms + chunk.duration_ms
                
                # Check if this chunk is in our clip range
                clip_start_ms = target_start_ms
                clip_end_ms = target_start_ms + (duration_seconds * 1000)
                
                if chunk_end_ms > clip_start_ms and current_ms < clip_end_ms:
                    clip_data.write(chunk.data)
                
                current_ms = chunk_end_ms
                
                if current_ms > clip_end_ms:
                    break
            
            return clip_data.getvalue()
    
    @property
    def duration_seconds(self) -> float:
        """Current buffer duration in seconds."""
        return self.total_duration_ms / 1000.0


class StreamWatcher:
    """
    Watches a live stream using Streamlink and maintains a rolling buffer.
    Designed for sub-second clip extraction.
    """
    
    def __init__(
        self,
        config: StreamConfig,
        on_data_callback: Optional[Callable[[bytes], None]] = None
    ):
        self.config = config
        self.buffer = RollingBuffer(config.buffer_duration_seconds)
        self.on_data_callback = on_data_callback
        self._process: Optional[subprocess.Popen] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
    
    def _get_stream_url(self) -> str:
        """Construct the stream URL based on platform."""
        if self.config.platform == "twitch":
            return f"https://twitch.tv/{self.config.channel_id}"
        elif self.config.platform == "youtube":
            return f"https://youtube.com/watch?v={self.config.channel_id}"
        elif self.config.platform == "kick":
            return f"https://kick.com/{self.config.channel_id}"
        else:
            raise ValueError(f"Unknown platform: {self.config.platform}")
    
    def _capture_loop(self) -> None:
        """Main capture loop - runs in separate thread."""
        stream_url = self._get_stream_url()
        
        # Use streamlink to get the raw stream
        cmd = [
            "streamlink",
            "--stdout",
            "--twitch-disable-hosting",
            "--twitch-disable-ads",
            "--hls-live-edge", "1",  # Minimize latency
            "--stream-segment-threads", "4",
            stream_url,
            self.config.quality
        ]
        
        logger.info(f"Starting stream capture: {' '.join(cmd)}")
        
        try:
            self._process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0  # Unbuffered for lowest latency
            )
            
            chunk_size = 188 * 100  # MPEG-TS packet size * 100 packets
            
            while self._running and self._process.poll() is None:
                data = self._process.stdout.read(chunk_size)
                if data:
                    # Detect keyframes (simplified - real impl would parse TS packets)
                    is_keyframe = b'\x00\x00\x01' in data[:100]
                    
                    chunk = BufferChunk(
                        data=data,
                        timestamp=datetime.now(),
                        duration_ms=int((len(data) / chunk_size) * 100),  # Estimate
                        keyframe=is_keyframe
                    )
                    
                    self.buffer.add_chunk(chunk)
                    
                    # Callback for real-time processing (e.g., audio extraction)
                    if self.on_data_callback:
                        self.on_data_callback(data)
                        
        except Exception as e:
            logger.error(f"Stream capture error: {e}")
        finally:
            if self._process:
                self._process.terminate()
    
    def start(self) -> None:
        """Start watching the stream."""
        if self._running:
            return
        
        self._running = True
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        logger.info(f"Started watching {self.config.streamer_name} on {self.config.platform}")
    
    def stop(self) -> None:
        """Stop watching the stream."""
        self._running = False
        if self._process:
            self._process.terminate()
        if self._thread:
            self._thread.join(timeout=5)
        logger.info(f"Stopped watching {self.config.streamer_name}")
    
    def extract_clip(self, seconds_ago: float, duration: float) -> bytes:
        """
        Extract a clip from the rolling buffer.
        
        Args:
            seconds_ago: How many seconds ago the clip should start
            duration: Duration of the clip in seconds
        
        Returns:
            Raw video bytes of the clip
        """
        return self.buffer.get_clip(seconds_ago, duration)
    
    @property
    def is_running(self) -> bool:
        return self._running and self._process is not None and self._process.poll() is None


class MultiStreamManager:
    """
    Manages multiple concurrent stream watchers.
    Designed for watching many streamers simultaneously.
    """
    
    def __init__(self, max_concurrent: int = 10):
        self.max_concurrent = max_concurrent
        self.watchers: Dict[str, StreamWatcher] = {}
        self._lock = threading.Lock()
    
    def add_stream(self, config: StreamConfig, on_data: Optional[Callable] = None) -> bool:
        """Add a stream to watch. Returns False if at capacity."""
        with self._lock:
            if len(self.watchers) >= self.max_concurrent:
                logger.warning(f"At max capacity ({self.max_concurrent}), cannot add stream")
                return False
            
            key = f"{config.platform}:{config.channel_id}"
            if key in self.watchers:
                logger.info(f"Already watching {key}")
                return True
            
            watcher = StreamWatcher(config, on_data)
            watcher.start()
            self.watchers[key] = watcher
            return True
    
    def remove_stream(self, platform: str, channel_id: str) -> None:
        """Stop watching a stream."""
        key = f"{platform}:{channel_id}"
        with self._lock:
            if key in self.watchers:
                self.watchers[key].stop()
                del self.watchers[key]
    
    def get_watcher(self, platform: str, channel_id: str) -> Optional[StreamWatcher]:
        """Get a watcher by platform and channel."""
        key = f"{platform}:{channel_id}"
        return self.watchers.get(key)
    
    def stop_all(self) -> None:
        """Stop all watchers."""
        with self._lock:
            for watcher in self.watchers.values():
                watcher.stop()
            self.watchers.clear()


# Example usage
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    # Create a stream config
    config = StreamConfig(
        streamer_name="xQc",
        platform="twitch",
        channel_id="xqc",
        buffer_duration_seconds=300,
        quality="720p"
    )
    
    # Create manager and add stream
    manager = MultiStreamManager(max_concurrent=10)
    
    def on_data(data: bytes):
        # This is called for every chunk - use for real-time audio extraction
        pass
    
    manager.add_stream(config, on_data)
    
    # Keep running
    try:
        while True:
            asyncio.get_event_loop().run_until_complete(asyncio.sleep(1))
    except KeyboardInterrupt:
        manager.stop_all()
