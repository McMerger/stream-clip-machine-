package com.clipmachine.scheduler;

import com.clipmachine.upload.TikTokUploader;
import com.clipmachine.upload.YouTubeUploader;
import com.clipmachine.upload.UploadResult;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Async;
import org.springframework.stereotype.Service;

import java.util.*;
import java.util.concurrent.*;

/**
 * Auto-Post Scheduler
 * 
 * Features:
 * - Priority queue by virality score (higher score = faster upload)
 * - Parallel multi-platform upload
 * - Rate limit management
 * - Optimal posting time calculation
 */
@Service
public class AutoPostScheduler {

    private static final Logger logger = LoggerFactory.getLogger(AutoPostScheduler.class);

    private final TikTokUploader tikTokUploader;
    private final YouTubeUploader youTubeUploader;

    // Priority queue - higher virality score = higher priority
    private final PriorityBlockingQueue<ClipUploadJob> uploadQueue;

    // Track rate limits per platform
    private final Map<String, RateLimiter> rateLimiters = new ConcurrentHashMap<>();

    // Executor for parallel uploads
    private final ExecutorService uploadExecutor = Executors.newFixedThreadPool(6);

    public AutoPostScheduler(TikTokUploader tikTokUploader, YouTubeUploader youTubeUploader) {
        this.tikTokUploader = tikTokUploader;
        this.youTubeUploader = youTubeUploader;

        // Priority queue - compare by virality score (descending)
        this.uploadQueue = new PriorityBlockingQueue<>(100,
                (a, b) -> Double.compare(b.viralityScore, a.viralityScore));

        // Initialize rate limiters
        rateLimiters.put("tiktok", new RateLimiter(10, 60000)); // 10 per minute
        rateLimiters.put("youtube", new RateLimiter(6, 60000)); // 6 per minute

        // Start the upload processor
        startQueueProcessor();
    }

    /**
     * Queue a clip for upload to all specified platforms
     */
    public void queueForUpload(ClipUploadJob job) {
        uploadQueue.offer(job);
        logger.info("Queued clip {} for upload (score: {})", job.clipId, job.viralityScore);
    }

    /**
     * Upload to all platforms in parallel
     */
    @Async
    public CompletableFuture<List<UploadResult>> uploadToAllPlatforms(ClipUploadJob job) {
        logger.info("Starting parallel upload for clip: {}", job.clipId);

        List<CompletableFuture<UploadResult>> futures = new ArrayList<>();

        // TikTok upload
        if (job.platforms.contains("tiktok") && rateLimiters.get("tiktok").tryAcquire()) {
            futures.add(CompletableFuture.supplyAsync(() -> tikTokUploader.upload(
                    job.clipId, job.videoPath, job.title,
                    job.hashtags.toArray(new String[0]), job.accountId), uploadExecutor));
        }

        // YouTube upload
        if (job.platforms.contains("youtube") && rateLimiters.get("youtube").tryAcquire()) {
            futures.add(CompletableFuture.supplyAsync(() -> youTubeUploader.upload(
                    job.clipId, job.videoPath, job.title,
                    job.description, job.hashtags.toArray(new String[0]), job.accountId), uploadExecutor));
        }

        // Wait for all uploads to complete
        return CompletableFuture.allOf(futures.toArray(new CompletableFuture[0]))
                .thenApply(v -> futures.stream()
                        .map(CompletableFuture::join)
                        .toList());
    }

    private void startQueueProcessor() {
        Thread processor = new Thread(() -> {
            while (true) {
                try {
                    ClipUploadJob job = uploadQueue.take();
                    logger.info("Processing upload: {} (score: {})", job.clipId, job.viralityScore);

                    uploadToAllPlatforms(job).thenAccept(results -> {
                        for (UploadResult result : results) {
                            if (result.isSuccess()) {
                                logger.info("✅ Upload success: {}", result);
                            } else {
                                logger.error("❌ Upload failed: {}", result);
                            }
                        }
                    });

                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
        });
        processor.setDaemon(true);
        processor.setName("upload-processor");
        processor.start();
    }

    /**
     * Get optimal posting times for different platforms
     */
    public Map<String, List<Integer>> getOptimalPostingTimes() {
        // Based on engagement data analysis
        return Map.of(
                "tiktok", List.of(7, 9, 12, 15, 19, 21), // Hours (local time)
                "youtube", List.of(14, 15, 16, 17, 18, 21),
                "instagram", List.of(11, 13, 19, 20, 21));
    }

    /**
     * Clip upload job
     */
    public static class ClipUploadJob {
        public String clipId;
        public String videoPath;
        public String title;
        public String description;
        public List<String> hashtags;
        public List<String> platforms;
        public double viralityScore;
        public String accountId;

        public ClipUploadJob(String clipId, String videoPath, String title,
                String description, List<String> hashtags,
                List<String> platforms, double viralityScore, String accountId) {
            this.clipId = clipId;
            this.videoPath = videoPath;
            this.title = title;
            this.description = description;
            this.hashtags = hashtags;
            this.platforms = platforms;
            this.viralityScore = viralityScore;
            this.accountId = accountId;
        }
    }

    /**
     * Simple rate limiter
     */
    private static class RateLimiter {
        private final int maxRequests;
        private final long windowMs;
        private final Queue<Long> requestTimes = new LinkedList<>();

        RateLimiter(int maxRequests, long windowMs) {
            this.maxRequests = maxRequests;
            this.windowMs = windowMs;
        }

        synchronized boolean tryAcquire() {
            long now = System.currentTimeMillis();

            // Remove old requests
            while (!requestTimes.isEmpty() && now - requestTimes.peek() > windowMs) {
                requestTimes.poll();
            }

            if (requestTimes.size() < maxRequests) {
                requestTimes.offer(now);
                return true;
            }
            return false;
        }
    }
}
