package com.clipmachine.messaging;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.core.Queue;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.context.annotation.Bean;
import org.springframework.stereotype.Service;

import java.util.Map;

/**
 * RabbitMQ message publisher for sending events and results.
 */
@Service
public class RabbitMQPublisher {

    private static final Logger logger = LoggerFactory.getLogger(RabbitMQPublisher.class);

    private final RabbitTemplate rabbitTemplate;
    private final ObjectMapper objectMapper;

    // Queue names
    public static final String QUEUE_UPLOAD_RESULTS = "upload.results";
    public static final String QUEUE_EVENTS = "distributor.events";

    public RabbitMQPublisher(RabbitTemplate rabbitTemplate) {
        this.rabbitTemplate = rabbitTemplate;
        this.objectMapper = new ObjectMapper();
    }

    /**
     * Send upload result notification.
     */
    public void sendUploadResult(String clipId, String platform,
            boolean success, String platformVideoId,
            long uploadTimeMs, String errorMessage) {
        try {
            Map<String, Object> message = Map.of(
                    "clip_id", clipId,
                    "platform", platform,
                    "success", success,
                    "platform_video_id", platformVideoId != null ? platformVideoId : "",
                    "upload_time_ms", uploadTimeMs,
                    "error_message", errorMessage != null ? errorMessage : "");

            String json = objectMapper.writeValueAsString(message);
            rabbitTemplate.convertAndSend(QUEUE_UPLOAD_RESULTS, json);

            logger.info("Sent upload result for clip {} on {}", clipId, platform);

        } catch (JsonProcessingException e) {
            logger.error("Failed to serialize upload result: {}", e.getMessage());
        }
    }

    /**
     * Send service event.
     */
    public void sendEvent(String eventType, Map<String, Object> data) {
        try {
            data.put("event_type", eventType);
            data.put("timestamp", System.currentTimeMillis());

            String json = objectMapper.writeValueAsString(data);
            rabbitTemplate.convertAndSend(QUEUE_EVENTS, json);

        } catch (JsonProcessingException e) {
            logger.error("Failed to serialize event: {}", e.getMessage());
        }
    }

    // Queue declarations
    @Bean
    public Queue uploadResultsQueue() {
        return new Queue(QUEUE_UPLOAD_RESULTS, true);
    }

    @Bean
    public Queue eventsQueue() {
        return new Queue(QUEUE_EVENTS, true);
    }

    @Bean
    public Queue clipReadyQueue() {
        return new Queue("video.clip_ready", true);
    }

    @Bean
    public Queue uploadCommandsQueue() {
        return new Queue("upload.commands", true);
    }
}
