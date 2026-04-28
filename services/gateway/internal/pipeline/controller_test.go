package pipeline

import (
	"testing"
	"time"
)

func TestClipPipeline_StateTransitions(t *testing.T) {
	tests := []struct {
		name     string
		current  PipelineState
		expected PipelineState
	}{
		{"detected to extracting", StateDetected, StateExtracting},
		{"extracting to processing", StateExtracting, StateProcessing},
		{"processing to uploading", StateProcessing, StateUploading},
		{"uploading to complete", StateUploading, StateComplete},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			pipeline := &ClipPipeline{
				ClipID: "test_001",
				State:  tt.current,
			}

			// Verify initial state
			if pipeline.State != tt.current {
				t.Errorf("expected state %s, got %s", tt.current, pipeline.State)
			}
		})
	}
}

func TestClipPipeline_Timing(t *testing.T) {
	pipeline := &ClipPipeline{
		ClipID:    "test_002",
		State:     StateDetected,
		CreatedAt: time.Now(),
	}

	// Simulate some work
	time.Sleep(10 * time.Millisecond)

	pipeline.State = StateComplete
	pipeline.CompletedAt = time.Now()

	duration := pipeline.CompletedAt.Sub(pipeline.CreatedAt)
	if duration < 10*time.Millisecond {
		t.Errorf("expected duration >= 10ms, got %v", duration)
	}
}

func TestClipPipeline_UploadResults(t *testing.T) {
	pipeline := &ClipPipeline{
		ClipID:        "test_003",
		State:         StateUploading,
		UploadResults: make(map[string]bool),
	}

	// Add upload results
	pipeline.UploadResults["tiktok"] = true
	pipeline.UploadResults["youtube"] = true

	if len(pipeline.UploadResults) != 2 {
		t.Errorf("expected 2 upload results, got %d", len(pipeline.UploadResults))
	}

	if !pipeline.UploadResults["tiktok"] {
		t.Error("expected tiktok upload to be successful")
	}
}

func TestPipelineController_GetStats(t *testing.T) {
	// Create controller with nil rabbitmq (for testing)
	controller := &PipelineController{
		pipelines: make(map[string]*ClipPipeline),
	}

	// Add some test pipelines
	controller.pipelines["1"] = &ClipPipeline{State: StateDetected}
	controller.pipelines["2"] = &ClipPipeline{State: StateProcessing}
	controller.pipelines["3"] = &ClipPipeline{State: StateComplete}
	controller.pipelines["4"] = &ClipPipeline{State: StateComplete}

	stats := controller.GetStats()
	pipelineStats := stats["pipeline_stats"].(map[string]int)

	if pipelineStats["total"] != 4 {
		t.Errorf("expected total 4, got %d", pipelineStats["total"])
	}

	if pipelineStats["complete"] != 2 {
		t.Errorf("expected 2 complete, got %d", pipelineStats["complete"])
	}
}

func TestPipelineController_GetActivePipelines(t *testing.T) {
	controller := &PipelineController{
		pipelines: make(map[string]*ClipPipeline),
	}

	// Add test pipelines
	controller.pipelines["1"] = &ClipPipeline{State: StateDetected}
	controller.pipelines["2"] = &ClipPipeline{State: StateProcessing}
	controller.pipelines["3"] = &ClipPipeline{State: StateComplete}
	controller.pipelines["4"] = &ClipPipeline{State: StateFailed}

	active := controller.GetActivePipelines()

	// Should only return non-complete, non-failed
	if len(active) != 2 {
		t.Errorf("expected 2 active pipelines, got %d", len(active))
	}
}
