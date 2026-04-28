package com.clipmachine.upload;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.retry.annotation.Backoff;
import org.springframework.retry.annotation.Recover;
import org.springframework.retry.annotation.Retryable;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.io.File;
import java.nio.file.Files;
import java.util.HashMap;
import java.util.Map;

/**
 * TikTok Content Posting API Integration
 * 
 * Handles automated video uploads to TikTok:
 * - OAuth token management
 * - Chunked upload for large files
 * - Draft vs direct post modes
 * - Automatic retry with exponential backoff
 * 
 * Target: Upload within 2-3 seconds of clip being ready
 */
@Service
public class TikTokUploader {

    private static final Logger logger = LoggerFactory.getLogger(TikTokUploader.class);

    private static final String TIKTOK_API_BASE = "https://open.tiktokapis.com/v2";
    private static final int MAX_RETRY_ATTEMPTS = 3;

    @Value("${tiktok.client-id}")
    private String clientId;

    @Value("${tiktok.client-secret}")
    private String clientSecret;

    private final RestTemplate restTemplate;
    private final Map<String, TokenInfo> tokenCache = new HashMap<>();

    public TikTokUploader(RestTemplate restTemplate) {
        this.restTemplate = restTemplate;
    }

    /**
     * Upload a video to TikTok with automatic retry on failure.
     * 
     * @param clipId    Unique clip identifier
     * @param videoPath Path to the video file
     * @param title     Video title/description
     * @param hashtags  List of hashtags
     * @param accountId Which TikTok account to use
     * @return Upload result with TikTok video ID
     */
    @Retryable(retryFor = { RestClientException.class,
            RuntimeException.class }, maxAttempts = MAX_RETRY_ATTEMPTS, backoff = @Backoff(delay = 1000, multiplier = 2, maxDelay = 10000))
    public UploadResult upload(String clipId, String videoPath, String title,
            String[] hashtags, String accountId) {
        long startTime = System.currentTimeMillis();

        logger.info("Starting TikTok upload for clip: {}", clipId);

        try {
            // Get or refresh access token
            String accessToken = getAccessToken(accountId);
            if (accessToken == null) {
                return UploadResult.failure(clipId, "Failed to get access token");
            }

            // Step 1: Initialize upload
            String uploadUrl = initializeUpload(accessToken);
            if (uploadUrl == null) {
                return UploadResult.failure(clipId, "Failed to initialize upload");
            }

            // Step 2: Upload video file (chunked for speed)
            boolean uploaded = uploadVideoChunked(uploadUrl, videoPath, accessToken);
            if (!uploaded) {
                return UploadResult.failure(clipId, "Failed to upload video");
            }

            // Step 3: Create post with metadata
            String videoId = createPost(accessToken, title, hashtags);
            if (videoId == null) {
                return UploadResult.failure(clipId, "Failed to create post");
            }

            long duration = System.currentTimeMillis() - startTime;
            logger.info("✅ TikTok upload complete in {}ms: {}", duration, videoId);

            return UploadResult.success(clipId, "tiktok", videoId, duration);

        } catch (Exception e) {
            logger.error("TikTok upload failed: {}", e.getMessage(), e);
            return UploadResult.failure(clipId, e.getMessage());
        }
    }

    private String getAccessToken(String accountId) {
        // Check cache first
        TokenInfo cached = tokenCache.get(accountId);
        if (cached != null && !cached.isExpired()) {
            return cached.accessToken;
        }

        // Refresh token
        try {
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.APPLICATION_FORM_URLENCODED);

            String body = String.format(
                    "client_key=%s&client_secret=%s&grant_type=refresh_token&refresh_token=%s",
                    clientId, clientSecret, cached != null ? cached.refreshToken : "");

            HttpEntity<String> request = new HttpEntity<>(body, headers);

            ResponseEntity<Map> response = restTemplate.exchange(
                    TIKTOK_API_BASE + "/oauth/token/",
                    HttpMethod.POST,
                    request,
                    Map.class);

            if (response.getStatusCode() == HttpStatus.OK && response.getBody() != null) {
                Map<String, Object> data = response.getBody();
                String accessToken = (String) data.get("access_token");
                String refreshToken = (String) data.get("refresh_token");
                int expiresIn = (int) data.get("expires_in");

                tokenCache.put(accountId, new TokenInfo(accessToken, refreshToken, expiresIn));
                return accessToken;
            }
        } catch (Exception e) {
            logger.error("Failed to refresh TikTok token: {}", e.getMessage());
        }

        return null;
    }

    private String initializeUpload(String accessToken) {
        try {
            HttpHeaders headers = new HttpHeaders();
            headers.setBearerAuth(accessToken);
            headers.setContentType(MediaType.APPLICATION_JSON);

            Map<String, Object> body = new HashMap<>();
            body.put("post_info", Map.of(
                    "title", "Video upload",
                    "privacy_level", "PUBLIC_TO_EVERYONE",
                    "disable_duet", false,
                    "disable_stitch", false,
                    "disable_comment", false));
            body.put("source_info", Map.of(
                    "source", "FILE_UPLOAD"));

            HttpEntity<Map<String, Object>> request = new HttpEntity<>(body, headers);

            ResponseEntity<Map> response = restTemplate.exchange(
                    TIKTOK_API_BASE + "/post/publish/inbox/video/init/",
                    HttpMethod.POST,
                    request,
                    Map.class);

            if (response.getStatusCode() == HttpStatus.OK && response.getBody() != null) {
                Map<String, Object> data = (Map<String, Object>) response.getBody().get("data");
                return (String) data.get("upload_url");
            }
        } catch (Exception e) {
            logger.error("Failed to initialize TikTok upload: {}", e.getMessage());
        }

        return null;
    }

    private boolean uploadVideoChunked(String uploadUrl, String videoPath, String accessToken) {
        try {
            File videoFile = new File(videoPath);
            byte[] videoBytes = Files.readAllBytes(videoFile.toPath());

            // For files under 5MB, single upload
            // For larger files, use chunked upload
            if (videoBytes.length < 5 * 1024 * 1024) {
                return uploadSingleChunk(uploadUrl, videoBytes, accessToken);
            } else {
                return uploadMultipleChunks(uploadUrl, videoBytes, accessToken);
            }

        } catch (Exception e) {
            logger.error("Failed to upload video: {}", e.getMessage());
            return false;
        }
    }

    private boolean uploadSingleChunk(String uploadUrl, byte[] videoBytes, String accessToken) {
        try {
            HttpHeaders headers = new HttpHeaders();
            headers.setBearerAuth(accessToken);
            headers.setContentType(MediaType.APPLICATION_OCTET_STREAM);
            headers.set("Content-Range", String.format("bytes 0-%d/%d",
                    videoBytes.length - 1, videoBytes.length));

            HttpEntity<byte[]> request = new HttpEntity<>(videoBytes, headers);

            ResponseEntity<String> response = restTemplate.exchange(
                    uploadUrl,
                    HttpMethod.PUT,
                    request,
                    String.class);

            return response.getStatusCode() == HttpStatus.CREATED
                    || response.getStatusCode() == HttpStatus.OK;

        } catch (Exception e) {
            logger.error("Single chunk upload failed: {}", e.getMessage());
            return false;
        }
    }

    private boolean uploadMultipleChunks(String uploadUrl, byte[] videoBytes, String accessToken) {
        // Chunked upload for larger files
        int chunkSize = 256 * 1024; // 256KB chunks for speed
        int offset = 0;

        while (offset < videoBytes.length) {
            int end = Math.min(offset + chunkSize, videoBytes.length);
            byte[] chunk = new byte[end - offset];
            System.arraycopy(videoBytes, offset, chunk, 0, chunk.length);

            try {
                HttpHeaders headers = new HttpHeaders();
                headers.setBearerAuth(accessToken);
                headers.setContentType(MediaType.APPLICATION_OCTET_STREAM);
                headers.set("Content-Range", String.format("bytes %d-%d/%d",
                        offset, end - 1, videoBytes.length));

                HttpEntity<byte[]> request = new HttpEntity<>(chunk, headers);

                ResponseEntity<String> response = restTemplate.exchange(
                        uploadUrl,
                        HttpMethod.PUT,
                        request,
                        String.class);

                if (response.getStatusCode() != HttpStatus.OK
                        && response.getStatusCode() != HttpStatus.PARTIAL_CONTENT) {
                    logger.error("Chunk upload failed at offset {}", offset);
                    return false;
                }

            } catch (Exception e) {
                logger.error("Chunk upload failed: {}", e.getMessage());
                return false;
            }

            offset = end;
        }

        return true;
    }

    private String createPost(String accessToken, String title, String[] hashtags) {
        // Build description with hashtags
        StringBuilder description = new StringBuilder(title);
        for (String tag : hashtags) {
            description.append(" ").append(tag);
        }

        try {
            HttpHeaders headers = new HttpHeaders();
            headers.setBearerAuth(accessToken);
            headers.setContentType(MediaType.APPLICATION_JSON);

            Map<String, Object> body = new HashMap<>();
            body.put("post_info", Map.of(
                    "title", description.toString(),
                    "privacy_level", "PUBLIC_TO_EVERYONE"));

            HttpEntity<Map<String, Object>> request = new HttpEntity<>(body, headers);

            ResponseEntity<Map> response = restTemplate.exchange(
                    TIKTOK_API_BASE + "/post/publish/video/init/",
                    HttpMethod.POST,
                    request,
                    Map.class);

            if (response.getStatusCode() == HttpStatus.OK && response.getBody() != null) {
                Map<String, Object> data = (Map<String, Object>) response.getBody().get("data");
                return (String) data.get("publish_id");
            }
        } catch (Exception e) {
            logger.error("Failed to create TikTok post: {}", e.getMessage());
        }

        return null;
    }

    // Token info class
    private static class TokenInfo {
        String accessToken;
        String refreshToken;
        long expiresAt;

        TokenInfo(String accessToken, String refreshToken, int expiresIn) {
            this.accessToken = accessToken;
            this.refreshToken = refreshToken;
            this.expiresAt = System.currentTimeMillis() + (expiresIn * 1000L) - 60000; // 1 min buffer
        }

        boolean isExpired() {
            return System.currentTimeMillis() >= expiresAt;
        }
    }
}
