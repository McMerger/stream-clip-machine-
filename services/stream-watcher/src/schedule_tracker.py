# Schedule Tracker
# Monitors streamer schedules and auto-starts watching when they go live

import asyncio
import logging
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import aiohttp

logger = logging.getLogger(__name__)


class Platform(Enum):
    TWITCH = "twitch"
    YOUTUBE = "youtube"
    KICK = "kick"


@dataclass
class StreamerInfo:
    """Information about a streamer to track."""
    name: str
    platform: Platform
    channel_id: str
    priority: int = 1  # Higher = more important
    clip_threshold: int = 70  # Virality score threshold
    max_clips_per_stream: int = 10
    is_live: bool = False
    last_checked: Optional[datetime] = None


@dataclass  
class LiveStatus:
    """Current live status of a streamer."""
    is_live: bool
    stream_title: str = ""
    game_name: str = ""
    viewer_count: int = 0
    started_at: Optional[datetime] = None


class TwitchEventSub:
    """
    Twitch EventSub for instant live notifications.
    Much faster than polling - gets notified within seconds of going live.
    """
    
    def __init__(self, client_id: str, client_secret: str, callback_url: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.callback_url = callback_url
        self.access_token: Optional[str] = None
        self._subscriptions: Dict[str, str] = {}  # channel_id -> subscription_id
    
    async def authenticate(self) -> None:
        """Get OAuth token for API access."""
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://id.twitch.tv/oauth2/token",
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "client_credentials"
                }
            ) as resp:
                data = await resp.json()
                self.access_token = data["access_token"]
                logger.info("Twitch authenticated successfully")
    
    async def subscribe_to_stream_online(self, broadcaster_user_id: str) -> str:
        """Subscribe to stream.online events for instant notifications."""
        if not self.access_token:
            await self.authenticate()
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.twitch.tv/helix/eventsub/subscriptions",
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Client-Id": self.client_id,
                    "Content-Type": "application/json"
                },
                json={
                    "type": "stream.online",
                    "version": "1",
                    "condition": {
                        "broadcaster_user_id": broadcaster_user_id
                    },
                    "transport": {
                        "method": "webhook",
                        "callback": self.callback_url,
                        "secret": "your-webhook-secret"  # Should be env var
                    }
                }
            ) as resp:
                data = await resp.json()
                sub_id = data["data"][0]["id"]
                self._subscriptions[broadcaster_user_id] = sub_id
                logger.info(f"Subscribed to stream.online for {broadcaster_user_id}")
                return sub_id
    
    async def get_user_id(self, login: str) -> Optional[str]:
        """Get Twitch user ID from login name."""
        if not self.access_token:
            await self.authenticate()
            
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"https://api.twitch.tv/helix/users?login={login}",
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Client-Id": self.client_id
                }
            ) as resp:
                data = await resp.json()
                if data.get("data"):
                    return data["data"][0]["id"]
                return None


class ScheduleTracker:
    """
    Tracks streamer schedules and live status.
    Uses EventSub for Twitch, polling for other platforms.
    """
    
    def __init__(
        self,
        on_live_callback: Callable[[StreamerInfo], None],
        on_offline_callback: Callable[[StreamerInfo], None],
        twitch_client_id: Optional[str] = None,
        twitch_client_secret: Optional[str] = None,
        webhook_url: Optional[str] = None
    ):
        self.streamers: Dict[str, StreamerInfo] = {}
        self.on_live_callback = on_live_callback
        self.on_offline_callback = on_offline_callback
        self._running = False
        
        # Twitch EventSub for instant notifications
        if twitch_client_id and twitch_client_secret:
            self.twitch = TwitchEventSub(
                twitch_client_id,
                twitch_client_secret,
                webhook_url or "https://your-domain.com/webhook"
            )
        else:
            self.twitch = None
        
        self._poll_interval = 30  # Seconds between polls for non-EventSub platforms
    
    def add_streamer(self, streamer: StreamerInfo) -> None:
        """Add a streamer to track."""
        key = f"{streamer.platform.value}:{streamer.channel_id}"
        self.streamers[key] = streamer
        logger.info(f"Now tracking {streamer.name} on {streamer.platform.value}")
    
    def remove_streamer(self, platform: Platform, channel_id: str) -> None:
        """Remove a streamer from tracking."""
        key = f"{platform.value}:{channel_id}"
        if key in self.streamers:
            del self.streamers[key]
    
    async def _check_twitch_live(self, channel_id: str) -> LiveStatus:
        """Check if a Twitch channel is live."""
        if not self.twitch or not self.twitch.access_token:
            if self.twitch:
                await self.twitch.authenticate()
            else:
                return LiveStatus(is_live=False)
        
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"https://api.twitch.tv/helix/streams?user_login={channel_id}",
                headers={
                    "Authorization": f"Bearer {self.twitch.access_token}",
                    "Client-Id": self.twitch.client_id
                }
            ) as resp:
                data = await resp.json()
                if data.get("data"):
                    stream = data["data"][0]
                    return LiveStatus(
                        is_live=True,
                        stream_title=stream.get("title", ""),
                        game_name=stream.get("game_name", ""),
                        viewer_count=stream.get("viewer_count", 0),
                        started_at=datetime.fromisoformat(
                            stream["started_at"].replace("Z", "+00:00")
                        )
                    )
                return LiveStatus(is_live=False)
    
    async def _check_kick_live(self, channel_id: str) -> LiveStatus:
        """Check if a Kick channel is live (unofficial API)."""
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(
                    f"https://kick.com/api/v2/channels/{channel_id}"
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        livestream = data.get("livestream")
                        if livestream:
                            return LiveStatus(
                                is_live=True,
                                stream_title=livestream.get("session_title", ""),
                                viewer_count=livestream.get("viewer_count", 0)
                            )
            except Exception as e:
                logger.error(f"Kick API error: {e}")
        return LiveStatus(is_live=False)
    
    async def _poll_streamers(self) -> None:
        """Poll all streamers for live status."""
        while self._running:
            for key, streamer in list(self.streamers.items()):
                try:
                    if streamer.platform == Platform.TWITCH:
                        status = await self._check_twitch_live(streamer.channel_id)
                    elif streamer.platform == Platform.KICK:
                        status = await self._check_kick_live(streamer.channel_id)
                    else:
                        continue
                    
                    # Detect live status changes
                    was_live = streamer.is_live
                    now_live = status.is_live
                    
                    if not was_live and now_live:
                        logger.info(f"🔴 {streamer.name} is now LIVE!")
                        streamer.is_live = True
                        self.on_live_callback(streamer)
                    elif was_live and not now_live:
                        logger.info(f"⚫ {streamer.name} went offline")
                        streamer.is_live = False
                        self.on_offline_callback(streamer)
                    
                    streamer.last_checked = datetime.now()
                    
                except Exception as e:
                    logger.error(f"Error checking {streamer.name}: {e}")
            
            await asyncio.sleep(self._poll_interval)
    
    async def start(self) -> None:
        """Start tracking all streamers."""
        self._running = True
        
        # Set up Twitch EventSub subscriptions for instant notifications
        if self.twitch:
            await self.twitch.authenticate()
            for key, streamer in self.streamers.items():
                if streamer.platform == Platform.TWITCH:
                    user_id = await self.twitch.get_user_id(streamer.channel_id)
                    if user_id:
                        await self.twitch.subscribe_to_stream_online(user_id)
        
        # Start polling for non-EventSub platforms
        asyncio.create_task(self._poll_streamers())
        logger.info("Schedule tracker started")
    
    def stop(self) -> None:
        """Stop tracking."""
        self._running = False


# Webhook handler for Twitch EventSub (to be integrated with FastAPI)
async def handle_twitch_webhook(request_data: dict) -> dict:
    """
    Handle incoming Twitch EventSub webhooks.
    This is called INSTANTLY when a streamer goes live.
    """
    message_type = request_data.get("subscription", {}).get("type")
    
    if message_type == "stream.online":
        event = request_data.get("event", {})
        broadcaster_id = event.get("broadcaster_user_id")
        broadcaster_name = event.get("broadcaster_user_name")
        
        logger.info(f"⚡ INSTANT: {broadcaster_name} just went live!")
        
        # Return the event for processing
        return {
            "type": "stream.online",
            "broadcaster_id": broadcaster_id,
            "broadcaster_name": broadcaster_name,
            "started_at": event.get("started_at")
        }
    
    return {"status": "ignored"}
