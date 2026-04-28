// RabbitMQ Client for Go Gateway
// Publishes commands and receives events from other services

package messaging

import (
	"context"
	"encoding/json"
	"log"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"
)

// Queue names
const (
	QueueStreamCommands = "stream.commands"
	QueueStreamEvents   = "stream.events"
	QueueClipTrigger    = "stream.clip_trigger"
	QueueClipReady      = "video.clip_ready"
	QueueUploadResults  = "upload.results"
	QueueUploadCommands = "upload.commands"
)

// RabbitMQClient handles RabbitMQ connections and messaging
type RabbitMQClient struct {
	conn    *amqp.Connection
	channel *amqp.Channel
	url     string
}

// NewRabbitMQClient creates a new RabbitMQ client
func NewRabbitMQClient(url string) (*RabbitMQClient, error) {
	client := &RabbitMQClient{url: url}
	if err := client.connect(); err != nil {
		return nil, err
	}
	return client, nil
}

func (c *RabbitMQClient) connect() error {
	var err error

	// Retry connection with backoff
	for i := 0; i < 5; i++ {
		c.conn, err = amqp.Dial(c.url)
		if err == nil {
			break
		}
		log.Printf("Failed to connect to RabbitMQ, retrying in %ds...", i+1)
		time.Sleep(time.Duration(i+1) * time.Second)
	}

	if err != nil {
		return err
	}

	c.channel, err = c.conn.Channel()
	if err != nil {
		return err
	}

	// Declare all queues
	queues := []string{
		QueueStreamCommands,
		QueueStreamEvents,
		QueueClipTrigger,
		QueueClipReady,
		QueueUploadResults,
		QueueUploadCommands,
	}

	for _, q := range queues {
		_, err := c.channel.QueueDeclare(q, true, false, false, false, nil)
		if err != nil {
			return err
		}
	}

	log.Println("Connected to RabbitMQ successfully")
	return nil
}

// Publish sends a message to a queue
func (c *RabbitMQClient) Publish(ctx context.Context, queue string, data interface{}) error {
	body, err := json.Marshal(data)
	if err != nil {
		return err
	}

	return c.channel.PublishWithContext(
		ctx,
		"",    // exchange
		queue, // routing key
		false, // mandatory
		false, // immediate
		amqp.Publishing{
			DeliveryMode: amqp.Persistent,
			ContentType:  "application/json",
			Body:         body,
		},
	)
}

// Consume starts consuming messages from a queue
func (c *RabbitMQClient) Consume(queue string, handler func([]byte) error) error {
	msgs, err := c.channel.Consume(
		queue,
		"",    // consumer tag
		false, // auto-ack
		false, // exclusive
		false, // no-local
		false, // no-wait
		nil,   // args
	)
	if err != nil {
		return err
	}

	go func() {
		for msg := range msgs {
			if err := handler(msg.Body); err != nil {
				log.Printf("Error handling message: %v", err)
				msg.Nack(false, true) // Requeue
			} else {
				msg.Ack(false)
			}
		}
	}()

	return nil
}

// Close closes the connection
func (c *RabbitMQClient) Close() {
	if c.channel != nil {
		c.channel.Close()
	}
	if c.conn != nil {
		c.conn.Close()
	}
}

// Command messages
type StartWatchingCommand struct {
	Command        string `json:"command"`
	StreamerName   string `json:"streamer_name"`
	Platform       string `json:"platform"`
	ChannelID      string `json:"channel_id"`
	BufferDuration int    `json:"buffer_duration"`
	Quality        string `json:"quality"`
}

type StopWatchingCommand struct {
	Command   string `json:"command"`
	Platform  string `json:"platform"`
	ChannelID string `json:"channel_id"`
}

type ExtractClipCommand struct {
	Command            string   `json:"command"`
	ClipID             string   `json:"clip_id"`
	StreamID           string   `json:"stream_id"`
	StartOffsetSeconds float64  `json:"start_offset_seconds"`
	DurationSeconds    float64  `json:"duration_seconds"`
	Title              string   `json:"title"`
	Captions           []string `json:"captions"`
	CaptionStyle       string   `json:"caption_style"`
}

type UploadClipCommand struct {
	ClipID        string   `json:"clip_id"`
	VideoPath     string   `json:"video_path"`
	Title         string   `json:"title"`
	Description   string   `json:"description"`
	Hashtags      []string `json:"hashtags"`
	ViralityScore float64  `json:"virality_score"`
	Platforms     []string `json:"platforms"`
}

// Event messages
type ClipTriggerEvent struct {
	StreamID           string   `json:"stream_id"`
	TimestampMs        int64    `json:"timestamp_ms"`
	Transcript         string   `json:"transcript"`
	ViralityScore      float64  `json:"virality_score"`
	Title              string   `json:"title"`
	Hashtags           []string `json:"hashtags"`
	StartOffsetSeconds float64  `json:"start_offset_seconds"`
	DurationSeconds    float64  `json:"duration_seconds"`
}

type UploadResultEvent struct {
	ClipID          string `json:"clip_id"`
	Platform        string `json:"platform"`
	Success         bool   `json:"success"`
	PlatformVideoID string `json:"platform_video_id"`
	UploadTimeMs    int64  `json:"upload_time_ms"`
	ErrorMessage    string `json:"error_message"`
}
