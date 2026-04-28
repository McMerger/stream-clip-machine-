package com.clipmachine.messaging;

import com.clipmachine.scheduler.AutoPostScheduler;
import com.clipmachine.scheduler.AutoPostScheduler.ClipUploadJob;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.List;

/**
 * RabbitMQ message consumer for the Distributor service.
 * 
 * Listens for:
 * - video.clip_ready: Processed clips ready for upload
 * - upload.commands: Manual upload commands
 */
@Component
public class RabbitMQConsumer {

    private static final Logger logger = LoggerFactory.getLogger(RabbitMQConsumer.class);

    private final AutoPostScheduler scheduler;
    private final ObjectMapper objectMapper;

    public RabbitMQConsumer(AutoPostScheduler scheduler) {
        this.scheduler = scheduler;
        this.objectMapper = new ObjectMapper();
    }

    /**
     * Handle processed clips ready for upload.
     * 
     * Message format:
     * {
     * "clip_id": "uuid",
     * "video_path": "/path/to/clip.mp4",
     * "title": "Generated title",
     * "description": "Description",
     * "hashtags": ["#tag1", "#tag2"],
     * "virality_score": 85.5,
     * "platforms": ["tiktok", "youtube"]
     * }
     */
    @RabbitListener(queues = "video.clip_ready")
    public void handleClipReady(String message) {
        logger.info("Received clip ready message");

        try {
            JsonNode json = objectMapper.readTree(message);

            String clipId = json.get("clip_id").asText();
            String videoPath = json.get("video_path").asText();
            String title = json.get("title").asText();
            String description = json.has("description") ? json.get("description").asText() : "";
            double viralityScore = json.get("virality_score").asDouble();

            // Parse hashtags
            List<String> hashtags = new ArrayList<>();
            if (json.has("hashtags")) {
                json.get("hashtags").forEach(tag -> hashtags.add(tag.asText()));
            }

            // Parse platforms
            List<String> platforms = new ArrayList<>();
            if (json.has("platforms")) {
                json.get("platforms").forEach(p -> platforms.add(p.asText()));
            } else {
                // Default to all platforms
                platforms.add("tiktok");
                platforms.add("youtube");
            }

            // Create upload job
            ClipUploadJob job = new ClipUploadJob(
                    clipId,
                    videoPath,
                    title,
                    description,
                    hashtags,
                    platforms,
                    viralityScore,
                    null // Will use default account
            );

            // Queue for upload
            scheduler.queueForUpload(job);

            logger.info("Queued clip {} for upload to {} platforms (score: {})",
                    clipId, platforms.size(), viralityScore);

        } catch (Exception e) {
            logger.error("Failed to process clip ready message: {}", e.getMessage(), e);
        }
    }

    /**
     * Handle manual upload commands.
     */
    @RabbitListener(queues = "upload.commands")
    public void handleUploadCommand(String message) {
        logger.info("Received upload command");

        try {
            JsonNode json = objectMapper.readTree(message);
            String command = json.get("command").asText();

            switch (command) {
                case "upload_clip":
                    handleClipReady(message);
                    break;

                case "retry_failed":
                    String clipId = json.get("clip_id").asText();
                    logger.info("Retry command for clip: {}", clipId);
                    // Would implement retry logic
                    break;

                default:
                    logger.warn("Unknown command: {}", command);
            }

        } catch (Exception e) {
            logger.error("Failed to process upload command: {}", e.getMessage(), e);
        }
    }
}
