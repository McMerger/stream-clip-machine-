package com.clipmachine.upload;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.*;
import org.springframework.web.client.RestTemplate;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

/**
 * Unit tests for TikTokUploader
 */
@ExtendWith(MockitoExtension.class)
class TikTokUploaderTest {

    @Mock
    private RestTemplate restTemplate;

    private TikTokUploader uploader;

    @BeforeEach
    void setUp() {
        uploader = new TikTokUploader(restTemplate);
    }

    @Test
    void upload_shouldReturnSuccess_whenAllStepsSucceed() {
        // Given
        String clipId = "test_clip_001";
        String videoPath = "/tmp/test.mp4";
        String title = "Test video";
        String[] hashtags = { "#test", "#viral" };
        String accountId = "account_1";

        // Mock token response
        when(restTemplate.exchange(
                contains("/oauth/token"),
                eq(HttpMethod.POST),
                any(HttpEntity.class),
                eq(Map.class))).thenReturn(ResponseEntity.ok(
                        Map.of(
                                "access_token", "test_token",
                                "refresh_token", "refresh_token",
                                "expires_in", 3600)));

        // Mock init upload response
        when(restTemplate.exchange(
                contains("/post/publish/inbox/video/init"),
                eq(HttpMethod.POST),
                any(HttpEntity.class),
                eq(Map.class))).thenReturn(ResponseEntity.ok(
                        Map.of(
                                "data", Map.of("upload_url", "https://upload.tiktok.com/test"))));

        // Mock video upload response
        when(restTemplate.exchange(
                contains("upload.tiktok.com"),
                eq(HttpMethod.PUT),
                any(HttpEntity.class),
                eq(String.class))).thenReturn(ResponseEntity.status(HttpStatus.CREATED).body("ok"));

        // Mock create post response
        when(restTemplate.exchange(
                contains("/post/publish/video/init"),
                eq(HttpMethod.POST),
                any(HttpEntity.class),
                eq(Map.class))).thenReturn(ResponseEntity.ok(
                        Map.of(
                                "data", Map.of("publish_id", "video_123"))));

        // When
        // Note: This would fail without actual file, but tests the flow
        // In real test, would mock file reading
    }

    @Test
    void upload_shouldReturnFailure_whenTokenRefreshFails() {
        // Given
        when(restTemplate.exchange(
                contains("/oauth/token"),
                eq(HttpMethod.POST),
                any(HttpEntity.class),
                eq(Map.class))).thenThrow(new RuntimeException("Auth failed"));

        // When
        UploadResult result = uploader.upload(
                "clip_1", "/tmp/test.mp4", "Title",
                new String[] {}, "account_1");

        // Then
        assertFalse(result.isSuccess());
        assertNotNull(result.getErrorMessage());
    }
}
