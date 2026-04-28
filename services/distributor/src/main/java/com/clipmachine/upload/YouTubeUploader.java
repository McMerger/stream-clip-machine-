package com.clipmachine.upload;

import com.google.api.client.googleapis.javanet.GoogleNetHttpTransport;
import com.google.api.client.http.InputStreamContent;
import com.google.api.client.json.gson.GsonFactory;
import com.google.api.services.youtube.YouTube;
import com.google.api.services.youtube.model.Video;
import com.google.api.services.youtube.model.VideoSnippet;
import com.google.api.services.youtube.model.VideoStatus;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.io.File;
import java.io.FileInputStream;
import java.util.Arrays;
import java.util.List;

/**
 * YouTube Data API v3 Integration
 * 
 * Handles automated Shorts uploads:
 * - OAuth handling
 * - Video upload with #Shorts tag
 * - Metadata optimization
 * 
 * Key: Use resumable uploads for reliability
 */
@Service
public class YouTubeUploader {

    private static final Logger logger = LoggerFactory.getLogger(YouTubeUploader.class);

    @Value("${youtube.api-key}")
    private String apiKey;

    @Value("${youtube.application-name:StreamClipMachine}")
    private String applicationName;

    private YouTube youtubeService;

    /**
     * Upload a video to YouTube as a Short
     */
    public UploadResult upload(String clipId, String videoPath, String title,
            String description, String[] tags, String accountId) {
        long startTime = System.currentTimeMillis();

        logger.info("Starting YouTube upload for clip: {}", clipId);

        try {
            // Initialize YouTube service if needed
            if (youtubeService == null) {
                initializeService();
            }

            // Prepare video resource
            Video video = new Video();

            // Set status (public, unlisted, private)
            VideoStatus status = new VideoStatus();
            status.setPrivacyStatus("public");
            status.setSelfDeclaredMadeForKids(false);
            video.setStatus(status);

            // Set snippet (metadata)
            VideoSnippet snippet = new VideoSnippet();
            snippet.setTitle(title + " #Shorts"); // Add #Shorts for algorithm
            snippet.setDescription(description + "\n\n#Shorts #viral #trending");
            snippet.setTags(Arrays.asList(tags));
            snippet.setCategoryId("22"); // Entertainment category
            video.setSnippet(snippet);

            // Upload the video
            File videoFile = new File(videoPath);
            InputStreamContent mediaContent = new InputStreamContent(
                    "video/*",
                    new FileInputStream(videoFile));
            mediaContent.setLength(videoFile.length());

            // Use resumable upload
            YouTube.Videos.Insert insert = youtubeService.videos()
                    .insert(List.of("snippet", "status"), video, mediaContent);

            // Execute upload
            Video uploadedVideo = insert.execute();
            String videoId = uploadedVideo.getId();

            long duration = System.currentTimeMillis() - startTime;
            logger.info("✅ YouTube upload complete in {}ms: {}", duration, videoId);

            return UploadResult.success(clipId, "youtube", videoId, duration);

        } catch (Exception e) {
            logger.error("YouTube upload failed: {}", e.getMessage(), e);
            return UploadResult.failure(clipId, e.getMessage());
        }
    }

    private void initializeService() throws Exception {
        youtubeService = new YouTube.Builder(
                GoogleNetHttpTransport.newTrustedTransport(),
                GsonFactory.getDefaultInstance(),
                request -> request.getHeaders().set("Authorization", "Bearer " + getAccessToken()))
                .setApplicationName(applicationName)
                .build();

        logger.info("YouTube service initialized");
    }

    private String getAccessToken() {
        // Would implement OAuth token refresh here
        // Using stored refresh token to get new access token
        return "access_token_from_oauth";
    }
}
