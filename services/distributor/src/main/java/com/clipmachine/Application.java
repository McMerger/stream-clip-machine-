package com.clipmachine;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableAsync;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * Stream Clip Machine - Distributor Service
 * 
 * Handles automated uploading to social media platforms:
 * - TikTok (Content Posting API)
 * - YouTube Shorts (Data API v3)
 * - Instagram Reels (Graph API)
 * 
 * Features:
 * - Parallel multi-platform upload
 * - Queue prioritization by virality score
 * - Optimal posting time calculation
 * - Account rotation for rate limit management
 */
@SpringBootApplication
@EnableAsync
@EnableScheduling
public class Application {
    
    public static void main(String[] args) {
        System.out.println("🚀 Stream Clip Machine - Distributor Service Starting...");
        SpringApplication.run(Application.class, args);
    }
}
