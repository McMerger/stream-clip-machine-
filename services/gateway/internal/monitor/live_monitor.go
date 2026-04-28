// Live Monitor - Detects when streamers go live
// Uses Twitch EventSub webhooks for instant notifications

package monitor

import (
	"context"
	"log"
	"sync"
	"time"
)

// StreamerStatus represents a streamer's live status
type StreamerStatus struct {
	StreamerID  string
	Platform    string
	ChannelID   string
	IsLive      bool
	StreamTitle string
	GameName    string
	ViewerCount int
	StartedAt   time.Time
	LastChecked time.Time
}

// LiveCallback is called when a streamer goes live
type LiveCallback func(status StreamerStatus)

// OfflineCallback is called when a streamer goes offline
type OfflineCallback func(status StreamerStatus)

// LiveMonitor monitors streamers across platforms
type LiveMonitor struct {
	streamers    map[string]*StreamerStatus
	mutex        sync.RWMutex
	onLive       LiveCallback
	onOffline    OfflineCallback
	pollInterval time.Duration
	ctx          context.Context
	cancel       context.CancelFunc
}

// NewLiveMonitor creates a new live monitor
func NewLiveMonitor(onLive LiveCallback, onOffline OfflineCallback) *LiveMonitor {
	ctx, cancel := context.WithCancel(context.Background())
	return &LiveMonitor{
		streamers:    make(map[string]*StreamerStatus),
		onLive:       onLive,
		onOffline:    onOffline,
		pollInterval: 30 * time.Second,
		ctx:          ctx,
		cancel:       cancel,
	}
}

// AddStreamer adds a streamer to monitor
func (m *LiveMonitor) AddStreamer(id, platform, channelID string) {
	m.mutex.Lock()
	defer m.mutex.Unlock()

	key := platform + ":" + channelID
	m.streamers[key] = &StreamerStatus{
		StreamerID: id,
		Platform:   platform,
		ChannelID:  channelID,
		IsLive:     false,
	}

	log.Printf("Now monitoring %s on %s", channelID, platform)
}

// RemoveStreamer removes a streamer from monitoring
func (m *LiveMonitor) RemoveStreamer(platform, channelID string) {
	m.mutex.Lock()
	defer m.mutex.Unlock()

	key := platform + ":" + channelID
	delete(m.streamers, key)
}

// HandleWebhook processes a platform webhook notification
func (m *LiveMonitor) HandleWebhook(platform string, eventType string, data map[string]interface{}) {
	switch platform {
	case "twitch":
		m.handleTwitchEvent(eventType, data)
	case "youtube":
		m.handleYouTubeEvent(eventType, data)
	case "kick":
		m.handleKickEvent(eventType, data)
	}
}

func (m *LiveMonitor) handleTwitchEvent(eventType string, data map[string]interface{}) {
	switch eventType {
	case "stream.online":
		// Streamer went live!
		broadcasterID := data["broadcaster_user_id"].(string)
		broadcasterName := data["broadcaster_user_name"].(string)

		key := "twitch:" + broadcasterID

		m.mutex.Lock()
		if status, exists := m.streamers[key]; exists {
			status.IsLive = true
			status.StartedAt = time.Now()

			log.Printf("🔴 %s is now LIVE!", broadcasterName)

			// Trigger callback
			if m.onLive != nil {
				go m.onLive(*status)
			}
		}
		m.mutex.Unlock()

	case "stream.offline":
		broadcasterID := data["broadcaster_user_id"].(string)
		broadcasterName := data["broadcaster_user_name"].(string)

		key := "twitch:" + broadcasterID

		m.mutex.Lock()
		if status, exists := m.streamers[key]; exists {
			status.IsLive = false

			log.Printf("⚫ %s went offline", broadcasterName)

			if m.onOffline != nil {
				go m.onOffline(*status)
			}
		}
		m.mutex.Unlock()
	}
}

func (m *LiveMonitor) handleYouTubeEvent(eventType string, data map[string]interface{}) {
	// Handle YouTube PubSubHubbub notifications
	// Similar structure to Twitch handling
}

func (m *LiveMonitor) handleKickEvent(eventType string, data map[string]interface{}) {
	// Kick doesn't have webhooks, so this would be called from polling
}

// StartPolling starts the polling loop for platforms without webhooks
func (m *LiveMonitor) StartPolling() {
	go m.pollLoop()
}

func (m *LiveMonitor) pollLoop() {
	ticker := time.NewTicker(m.pollInterval)
	defer ticker.Stop()

	for {
		select {
		case <-m.ctx.Done():
			return
		case <-ticker.C:
			m.pollAllStreamers()
		}
	}
}

func (m *LiveMonitor) pollAllStreamers() {
	m.mutex.RLock()
	streamers := make([]*StreamerStatus, 0, len(m.streamers))
	for _, s := range m.streamers {
		streamers = append(streamers, s)
	}
	m.mutex.RUnlock()

	for _, streamer := range streamers {
		// Only poll platforms without webhooks
		if streamer.Platform == "kick" {
			m.checkKickStatus(streamer)
		}
	}
}

func (m *LiveMonitor) checkKickStatus(streamer *StreamerStatus) {
	// Would make API call to Kick to check if live
	// Update status accordingly
}

// Stop stops the monitor
func (m *LiveMonitor) Stop() {
	m.cancel()
}

// GetActiveStreams returns all currently live streams
func (m *LiveMonitor) GetActiveStreams() []StreamerStatus {
	m.mutex.RLock()
	defer m.mutex.RUnlock()

	active := make([]StreamerStatus, 0)
	for _, s := range m.streamers {
		if s.IsLive {
			active = append(active, *s)
		}
	}
	return active
}
