package com.clipmachine.upload;

/**
 * Result of an upload operation
 */
public class UploadResult {
    private final String clipId;
    private final String platform;
    private final String platformVideoId;
    private final boolean success;
    private final String errorMessage;
    private final long uploadTimeMs;
    
    private UploadResult(String clipId, String platform, String platformVideoId, 
                        boolean success, String errorMessage, long uploadTimeMs) {
        this.clipId = clipId;
        this.platform = platform;
        this.platformVideoId = platformVideoId;
        this.success = success;
        this.errorMessage = errorMessage;
        this.uploadTimeMs = uploadTimeMs;
    }
    
    public static UploadResult success(String clipId, String platform, 
                                       String platformVideoId, long uploadTimeMs) {
        return new UploadResult(clipId, platform, platformVideoId, true, null, uploadTimeMs);
    }
    
    public static UploadResult failure(String clipId, String errorMessage) {
        return new UploadResult(clipId, null, null, false, errorMessage, 0);
    }
    
    // Getters
    public String getClipId() { return clipId; }
    public String getPlatform() { return platform; }
    public String getPlatformVideoId() { return platformVideoId; }
    public boolean isSuccess() { return success; }
    public String getErrorMessage() { return errorMessage; }
    public long getUploadTimeMs() { return uploadTimeMs; }
    
    @Override
    public String toString() {
        if (success) {
            return String.format("UploadResult[clip=%s, platform=%s, videoId=%s, time=%dms]",
                clipId, platform, platformVideoId, uploadTimeMs);
        } else {
            return String.format("UploadResult[clip=%s, FAILED: %s]", clipId, errorMessage);
        }
    }
}
