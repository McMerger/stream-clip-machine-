// Go Orchestrator - Main Entry Point
// API Gateway and Pipeline Coordinator

package main

import (
	"context"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/gin-gonic/gin"
)

// Config holds application configuration
type Config struct {
	Port              string
	TwitchClientID    string
	TwitchSecret      string
	DatabaseURL       string
	RedisURL          string
	RabbitMQURL       string
	MaxConcurrentJobs int
}

// LoadConfig loads configuration from environment
func LoadConfig() *Config {
	return &Config{
		Port:              getEnv("PORT", "8080"),
		TwitchClientID:    getEnv("TWITCH_CLIENT_ID", ""),
		TwitchSecret:      getEnv("TWITCH_CLIENT_SECRET", ""),
		DatabaseURL:       getEnv("DATABASE_URL", "postgres://localhost/clipmachine"),
		RedisURL:          getEnv("REDIS_URL", "redis://localhost:6379"),
		RabbitMQURL:       getEnv("RABBITMQ_URL", "amqp://localhost:5672"),
		MaxConcurrentJobs: 10,
	}
}

func getEnv(key, defaultValue string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return defaultValue
}

func main() {
	log.Println("🚀 Stream Clip Machine - Orchestrator Starting...")

	config := LoadConfig()

	// Initialize Gin router
	gin.SetMode(gin.ReleaseMode)
	router := gin.New()
	router.Use(gin.Recovery())
	router.Use(gin.Logger())

	// Health check
	router.GET("/health", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{
			"status":    "healthy",
			"timestamp": time.Now().UTC(),
			"service":   "orchestrator",
		})
	})

	// API routes
	api := router.Group("/api/v1")
	{
		// Streamer management
		api.GET("/streamers", listStreamers)
		api.POST("/streamers", addStreamer)
		api.DELETE("/streamers/:id", removeStreamer)

		// Stream control
		api.POST("/streams/:id/start", startWatching)
		api.POST("/streams/:id/stop", stopWatching)
		api.GET("/streams/active", listActiveStreams)

		// Clips
		api.GET("/clips", listClips)
		api.GET("/clips/:id", getClip)
		api.POST("/clips/:id/upload", uploadClip)

		// Analytics
		api.GET("/analytics/overview", getAnalyticsOverview)
		api.GET("/analytics/revenue", getRevenueStats)
	}

	// Webhook endpoints (for Twitch EventSub)
	webhooks := router.Group("/webhooks")
	{
		webhooks.POST("/twitch", handleTwitchWebhook)
		webhooks.POST("/youtube", handleYouTubeWebhook)
	}

	// Create server
	srv := &http.Server{
		Addr:    ":" + config.Port,
		Handler: router,
	}

	// Graceful shutdown
	go func() {
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("Failed to start server: %v", err)
		}
	}()

	log.Printf("✅ Orchestrator running on port %s", config.Port)

	// Wait for interrupt signal
	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit

	log.Println("Shutting down server...")

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	if err := srv.Shutdown(ctx); err != nil {
		log.Fatal("Server forced to shutdown:", err)
	}

	log.Println("Server exited")
}

// Streamer handlers
func listStreamers(c *gin.Context) {
	// Would fetch from database
	c.JSON(http.StatusOK, gin.H{
		"streamers": []map[string]interface{}{
			{"id": 1, "name": "xQc", "platform": "twitch", "channel": "xqc", "active": true},
			{"id": 2, "name": "Kai Cenat", "platform": "twitch", "channel": "kaicenat", "active": true},
		},
	})
}

func addStreamer(c *gin.Context) {
	var input struct {
		Name     string `json:"name" binding:"required"`
		Platform string `json:"platform" binding:"required"`
		Channel  string `json:"channel" binding:"required"`
	}

	if err := c.ShouldBindJSON(&input); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}

	// Would save to database and start watching
	c.JSON(http.StatusCreated, gin.H{
		"message": "Streamer added",
		"id":      1,
	})
}

func removeStreamer(c *gin.Context) {
	id := c.Param("id")
	// Would remove from database and stop watching
	c.JSON(http.StatusOK, gin.H{"message": "Streamer removed", "id": id})
}

// Stream control handlers
func startWatching(c *gin.Context) {
	id := c.Param("id")
	// Would send message to stream watcher service
	c.JSON(http.StatusOK, gin.H{"message": "Started watching", "stream_id": id})
}

func stopWatching(c *gin.Context) {
	id := c.Param("id")
	// Would stop the stream watcher
	c.JSON(http.StatusOK, gin.H{"message": "Stopped watching", "stream_id": id})
}

func listActiveStreams(c *gin.Context) {
	// Would get from stream watcher service
	c.JSON(http.StatusOK, gin.H{
		"active_streams": []map[string]interface{}{
			{
				"id":          "stream_1",
				"streamer":    "xQc",
				"platform":    "twitch",
				"viewers":     50000,
				"started_at":  time.Now().Add(-2 * time.Hour),
				"clips_count": 5,
			},
		},
	})
}

// Clip handlers
func listClips(c *gin.Context) {
	c.JSON(http.StatusOK, gin.H{
		"clips": []map[string]interface{}{
			{
				"id":             "clip_1",
				"streamer":       "xQc",
				"title":          "xQc just said THIS about...",
				"virality_score": 85.5,
				"status":         "uploaded",
				"views":          150000,
			},
		},
	})
}

func getClip(c *gin.Context) {
	id := c.Param("id")
	c.JSON(http.StatusOK, gin.H{
		"id":             id,
		"title":          "xQc just said THIS about...",
		"virality_score": 85.5,
		"transcript":     "Sample transcript text here...",
	})
}

func uploadClip(c *gin.Context) {
	id := c.Param("id")
	var input struct {
		Platforms []string `json:"platforms" binding:"required"`
	}

	if err := c.ShouldBindJSON(&input); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}

	// Would trigger upload via distributor service
	c.JSON(http.StatusAccepted, gin.H{
		"message":   "Upload queued",
		"clip_id":   id,
		"platforms": input.Platforms,
	})
}

// Analytics handlers
func getAnalyticsOverview(c *gin.Context) {
	c.JSON(http.StatusOK, gin.H{
		"total_clips":         1250,
		"total_views":         5000000,
		"avg_virality_score":  72.5,
		"clips_today":         15,
		"active_streamers":    8,
		"estimated_revenue":   "$2,500",
	})
}

func getRevenueStats(c *gin.Context) {
	c.JSON(http.StatusOK, gin.H{
		"total_revenue":   "$15,000",
		"monthly_revenue": "$2,500",
		"by_platform": map[string]string{
			"tiktok":         "$8,000",
			"youtube_shorts": "$5,000",
			"instagram":      "$2,000",
		},
	})
}

// Webhook handlers
func handleTwitchWebhook(c *gin.Context) {
	// Verify Twitch signature
	// Handle stream.online events
	
	var payload map[string]interface{}
	if err := c.ShouldBindJSON(&payload); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}

	log.Printf("Received Twitch webhook: %v", payload)
	
	// Check if this is a verification challenge
	if challenge, ok := payload["challenge"]; ok {
		c.String(http.StatusOK, challenge.(string))
		return
	}

	// Process event
	c.JSON(http.StatusOK, gin.H{"status": "received"})
}

func handleYouTubeWebhook(c *gin.Context) {
	// Handle YouTube PubSubHubbub notifications
	c.JSON(http.StatusOK, gin.H{"status": "received"})
}
