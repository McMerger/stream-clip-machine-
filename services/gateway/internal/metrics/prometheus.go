// Prometheus Metrics for Go Gateway
// Exposes metrics for monitoring pipeline health

package metrics

import (
	"net/http"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promhttp"
)

var (
	// Stream metrics
	ActiveStreams = prometheus.NewGauge(prometheus.GaugeOpts{
		Name: "clipmachine_active_streams",
		Help: "Number of currently active streams being watched",
	})

	StreamsWatchedTotal = prometheus.NewCounter(prometheus.CounterOpts{
		Name: "clipmachine_streams_watched_total",
		Help: "Total number of streams watched",
	})

	// Clip metrics
	ClipsDetected = prometheus.NewCounter(prometheus.CounterOpts{
		Name: "clipmachine_clips_detected_total",
		Help: "Total number of viral moments detected",
	})

	ClipsProcessed = prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "clipmachine_clips_processed_total",
		Help: "Total number of clips processed",
	}, []string{"status"})

	ClipsUploaded = prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "clipmachine_clips_uploaded_total",
		Help: "Total number of clips uploaded",
	}, []string{"platform", "status"})

	// Timing metrics
	ClipProcessingDuration = prometheus.NewHistogram(prometheus.HistogramOpts{
		Name:    "clipmachine_clip_processing_seconds",
		Help:    "Time to process a clip (encode)",
		Buckets: []float64{0.5, 1, 2, 5, 10, 30, 60},
	})

	UploadDuration = prometheus.NewHistogramVec(prometheus.HistogramOpts{
		Name:    "clipmachine_upload_seconds",
		Help:    "Time to upload a clip to platform",
		Buckets: []float64{1, 2, 5, 10, 30, 60, 120},
	}, []string{"platform"})

	EndToEndLatency = prometheus.NewHistogram(prometheus.HistogramOpts{
		Name:    "clipmachine_end_to_end_seconds",
		Help:    "Total time from detection to upload complete",
		Buckets: []float64{2, 5, 10, 15, 30, 60, 120},
	})

	// Virality metrics
	ViralityScoreHistogram = prometheus.NewHistogram(prometheus.HistogramOpts{
		Name:    "clipmachine_virality_score",
		Help:    "Distribution of virality scores",
		Buckets: []float64{10, 20, 30, 40, 50, 60, 70, 80, 90, 100},
	})

	// Queue metrics
	QueueDepth = prometheus.NewGaugeVec(prometheus.GaugeOpts{
		Name: "clipmachine_queue_depth",
		Help: "Number of items in queue",
	}, []string{"queue"})

	// Error metrics
	ErrorsTotal = prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "clipmachine_errors_total",
		Help: "Total number of errors",
	}, []string{"service", "type"})

	// API metrics
	APIRequestDuration = prometheus.NewHistogramVec(prometheus.HistogramOpts{
		Name:    "clipmachine_api_request_seconds",
		Help:    "API request duration",
		Buckets: []float64{0.01, 0.05, 0.1, 0.5, 1, 5},
	}, []string{"endpoint", "method", "status"})
)

func init() {
	// Register all metrics
	prometheus.MustRegister(
		ActiveStreams,
		StreamsWatchedTotal,
		ClipsDetected,
		ClipsProcessed,
		ClipsUploaded,
		ClipProcessingDuration,
		UploadDuration,
		EndToEndLatency,
		ViralityScoreHistogram,
		QueueDepth,
		ErrorsTotal,
		APIRequestDuration,
	)
}

// Handler returns the Prometheus HTTP handler
func Handler() http.Handler {
	return promhttp.Handler()
}

// RecordClipUploaded records a successful or failed upload
func RecordClipUploaded(platform string, success bool) {
	status := "success"
	if !success {
		status = "failure"
	}
	ClipsUploaded.WithLabelValues(platform, status).Inc()
}

// RecordProcessingTime records how long a clip took to process
func RecordProcessingTime(duration time.Duration) {
	ClipProcessingDuration.Observe(duration.Seconds())
}

// RecordUploadTime records how long an upload took
func RecordUploadTime(platform string, duration time.Duration) {
	UploadDuration.WithLabelValues(platform).Observe(duration.Seconds())
}

// RecordEndToEnd records the full pipeline latency
func RecordEndToEnd(duration time.Duration) {
	EndToEndLatency.Observe(duration.Seconds())
}

// RecordError records an error occurrence
func RecordError(service, errorType string) {
	ErrorsTotal.WithLabelValues(service, errorType).Inc()
}

// RecordViralityScore records a virality score for histogram
func RecordViralityScore(score float64) {
	ViralityScoreHistogram.Observe(score)
}

// UpdateQueueDepth updates the depth of a queue
func UpdateQueueDepth(queue string, depth int) {
	QueueDepth.WithLabelValues(queue).Set(float64(depth))
}
