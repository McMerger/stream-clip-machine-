// Pipeline Controller
// Orchestrates the entire clip pipeline from detection to upload

package pipeline

import (
	"context"
	"encoding/json"
	"log"
	"sync"
	"time"

	"github.com/clipmachine/gateway/internal/messaging"
	"github.com/google/uuid"
)

// PipelineState represents the state of a clip in the pipeline
type PipelineState string

const (
	StateDetected   PipelineState = "detected"
	StateExtracting PipelineState = "extracting"
	StateProcessing PipelineState = "processing"
	StateUploading  PipelineState = "uploading"
	StateComplete   PipelineState = "complete"
	StateFailed     PipelineState = "failed"
)

// ClipPipeline tracks a single clip through the pipeline
type ClipPipeline struct {
	ClipID        string
	StreamID      string
	State         PipelineState
	ViralityScore float64
	Title         string
	Hashtags      []string
	VideoPath     string
	UploadResults map[string]bool // platform -> success
	CreatedAt     time.Time
	CompletedAt   time.Time
	ErrorMessage  string
}

// PipelineController orchestrates the clip pipeline
type PipelineController struct {
	rabbitmq  *messaging.RabbitMQClient
	pipelines map[string]*ClipPipeline
	mutex     sync.RWMutex
}

// NewPipelineController creates a new controller
func NewPipelineController(rabbitmq *messaging.RabbitMQClient) *PipelineController {
	return &PipelineController{
		rabbitmq:  rabbitmq,
		pipelines: make(map[string]*ClipPipeline),
	}
}

// Start begins listening for events
func (c *PipelineController) Start(ctx context.Context) error {
	// Listen for clip triggers from AI detector
	if err := c.rabbitmq.Consume(messaging.QueueClipTrigger, c.handleClipTrigger); err != nil {
		return err
	}

	// Listen for processed clips from video processor
	if err := c.rabbitmq.Consume(messaging.QueueClipReady, c.handleClipReady); err != nil {
		return err
	}

	// Listen for upload results from distributor
	if err := c.rabbitmq.Consume(messaging.QueueUploadResults, c.handleUploadResult); err != nil {
		return err
	}

	log.Println("Pipeline controller started")
	return nil
}

// handleClipTrigger processes clip triggers from AI detector
func (c *PipelineController) handleClipTrigger(body []byte) error {
	var event messaging.ClipTriggerEvent
	if err := json.Unmarshal(body, &event); err != nil {
		return err
	}

	// Create new pipeline
	clipID := uuid.New().String()
	pipeline := &ClipPipeline{
		ClipID:        clipID,
		StreamID:      event.StreamID,
		State:         StateDetected,
		ViralityScore: event.ViralityScore,
		Title:         event.Title,
		Hashtags:      event.Hashtags,
		UploadResults: make(map[string]bool),
		CreatedAt:     time.Now(),
	}

	c.mutex.Lock()
	c.pipelines[clipID] = pipeline
	c.mutex.Unlock()

	log.Printf("🎬 New clip pipeline started: %s (score: %.1f)", clipID, event.ViralityScore)

	// Send extract command to stream watcher
	cmd := messaging.ExtractClipCommand{
		Command:            "extract_clip",
		ClipID:             clipID,
		StreamID:           event.StreamID,
		StartOffsetSeconds: event.StartOffsetSeconds,
		DurationSeconds:    event.DurationSeconds,
		Title:              event.Title,
		CaptionStyle:       "tiktok",
	}

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	if err := c.rabbitmq.Publish(ctx, messaging.QueueStreamCommands, cmd); err != nil {
		log.Printf("Failed to send extract command: %v", err)
		pipeline.State = StateFailed
		pipeline.ErrorMessage = err.Error()
		return err
	}

	pipeline.State = StateExtracting
	return nil
}

// handleClipReady processes clips that are ready for upload
func (c *PipelineController) handleClipReady(body []byte) error {
	var data struct {
		ClipID        string   `json:"clip_id"`
		VideoPath     string   `json:"video_path"`
		Title         string   `json:"title"`
		Description   string   `json:"description"`
		Hashtags      []string `json:"hashtags"`
		ViralityScore float64  `json:"virality_score"`
	}

	if err := json.Unmarshal(body, &data); err != nil {
		return err
	}

	c.mutex.Lock()
	pipeline, exists := c.pipelines[data.ClipID]
	if exists {
		pipeline.State = StateUploading
		pipeline.VideoPath = data.VideoPath
	}
	c.mutex.Unlock()

	if !exists {
		log.Printf("Unknown clip: %s", data.ClipID)
		return nil
	}

	log.Printf("📹 Clip ready for upload: %s", data.ClipID)

	// Send to distributor for upload
	cmd := messaging.UploadClipCommand{
		ClipID:        data.ClipID,
		VideoPath:     data.VideoPath,
		Title:         data.Title,
		Description:   data.Description,
		Hashtags:      data.Hashtags,
		ViralityScore: data.ViralityScore,
		Platforms:     []string{"tiktok", "youtube"},
	}

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	return c.rabbitmq.Publish(ctx, "video.clip_ready", cmd)
}

// handleUploadResult processes upload results
func (c *PipelineController) handleUploadResult(body []byte) error {
	var event messaging.UploadResultEvent
	if err := json.Unmarshal(body, &event); err != nil {
		return err
	}

	c.mutex.Lock()
	defer c.mutex.Unlock()

	pipeline, exists := c.pipelines[event.ClipID]
	if !exists {
		log.Printf("Unknown clip: %s", event.ClipID)
		return nil
	}

	pipeline.UploadResults[event.Platform] = event.Success

	if event.Success {
		log.Printf("✅ Upload success: %s on %s (took %dms)",
			event.ClipID, event.Platform, event.UploadTimeMs)
	} else {
		log.Printf("❌ Upload failed: %s on %s - %s",
			event.ClipID, event.Platform, event.ErrorMessage)
	}

	// Check if all uploads are done
	expectedPlatforms := 2 // tiktok, youtube
	if len(pipeline.UploadResults) >= expectedPlatforms {
		pipeline.State = StateComplete
		pipeline.CompletedAt = time.Now()

		duration := pipeline.CompletedAt.Sub(pipeline.CreatedAt)
		log.Printf("🏆 Pipeline complete: %s in %v", event.ClipID, duration)
	}

	return nil
}

// GetPipeline returns a pipeline by ID
func (c *PipelineController) GetPipeline(clipID string) *ClipPipeline {
	c.mutex.RLock()
	defer c.mutex.RUnlock()
	return c.pipelines[clipID]
}

// GetActivePipelines returns all active pipelines
func (c *PipelineController) GetActivePipelines() []*ClipPipeline {
	c.mutex.RLock()
	defer c.mutex.RUnlock()

	active := make([]*ClipPipeline, 0)
	for _, p := range c.pipelines {
		if p.State != StateComplete && p.State != StateFailed {
			active = append(active, p)
		}
	}
	return active
}

// GetStats returns pipeline statistics
func (c *PipelineController) GetStats() map[string]interface{} {
	c.mutex.RLock()
	defer c.mutex.RUnlock()

	stats := map[string]int{
		"total":      len(c.pipelines),
		"detected":   0,
		"extracting": 0,
		"processing": 0,
		"uploading":  0,
		"complete":   0,
		"failed":     0,
	}

	for _, p := range c.pipelines {
		stats[string(p.State)]++
	}

	return map[string]interface{}{
		"pipeline_stats": stats,
	}
}
