// Video Processor - Complete Implementation
// Real clip extraction with FFmpeg encode/decode loop

#include <iostream>
#include <memory>
#include <string>
#include <thread>
#include <queue>
#include <mutex>
#include <condition_variable>
#include <chrono>
#include <fstream>
#include <cstring>

extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libavutil/opt.h>
#include <libavutil/hwcontext.h>
#include <libavutil/imgutils.h>
#include <libavutil/time.h>
#include <libswscale/swscale.h>
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersrc.h>
#include <libavfilter/buffersink.h>
}

namespace clipmachine {

// Error handling helper
static std::string av_error_string(int errnum) {
    char buf[256];
    av_strerror(errnum, buf, sizeof(buf));
    return std::string(buf);
}

#define CHECK_AV(call, msg) \
    do { \
        int ret = (call); \
        if (ret < 0) { \
            std::cerr << msg << ": " << av_error_string(ret) << std::endl; \
            return false; \
        } \
    } while(0)

struct ClipRequest {
    std::string request_id;
    std::string input_path;
    double start_time_seconds;
    double duration_seconds;
    std::string output_path;
    bool add_captions;
    std::string caption_text;
    std::string caption_style;
    int target_width = 1080;
    int target_height = 1920;
    int target_fps = 30;
    int target_bitrate = 8000000;
};

struct ClipResult {
    std::string request_id;
    bool success;
    std::string output_path;
    double processing_time_ms;
    std::string error_message;
};

// Hardware context for GPU acceleration
class HWContext {
public:
    AVBufferRef* device_ctx = nullptr;
    AVBufferRef* frames_ctx = nullptr;
    enum AVPixelFormat hw_pix_fmt = AV_PIX_FMT_NONE;
    bool available = false;
    
    HWContext() {
        // Try to create CUDA context
        int ret = av_hwdevice_ctx_create(&device_ctx, AV_HWDEVICE_TYPE_CUDA, nullptr, nullptr, 0);
        if (ret >= 0) {
            hw_pix_fmt = AV_PIX_FMT_CUDA;
            available = true;
            std::cout << "✓ NVIDIA GPU acceleration enabled" << std::endl;
        } else {
            std::cout << "⚠ GPU not available, using CPU encoding" << std::endl;
        }
    }
    
    ~HWContext() {
        if (frames_ctx) av_buffer_unref(&frames_ctx);
        if (device_ctx) av_buffer_unref(&device_ctx);
    }
};

// Complete video clip extractor with real encode/decode
class ClipExtractor {
public:
    ClipExtractor() : hw_ctx_(std::make_unique<HWContext>()) {}
    
    ClipResult extract(const ClipRequest& req) {
        auto start = std::chrono::high_resolution_clock::now();
        ClipResult result;
        result.request_id = req.request_id;
        result.success = false;
        
        std::cout << "Processing clip: " << req.request_id << std::endl;
        std::cout << "  Input: " << req.input_path << std::endl;
        std::cout << "  Start: " << req.start_time_seconds << "s, Duration: " << req.duration_seconds << "s" << std::endl;
        
        // Open input
        AVFormatContext* input_ctx = nullptr;
        if (avformat_open_input(&input_ctx, req.input_path.c_str(), nullptr, nullptr) < 0) {
            result.error_message = "Failed to open input file";
            return result;
        }
        
        if (avformat_find_stream_info(input_ctx, nullptr) < 0) {
            result.error_message = "Failed to find stream info";
            avformat_close_input(&input_ctx);
            return result;
        }
        
        // Find video stream
        int video_stream_idx = -1;
        int audio_stream_idx = -1;
        
        for (unsigned int i = 0; i < input_ctx->nb_streams; i++) {
            if (input_ctx->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_VIDEO && video_stream_idx < 0) {
                video_stream_idx = i;
            }
            if (input_ctx->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_AUDIO && audio_stream_idx < 0) {
                audio_stream_idx = i;
            }
        }
        
        if (video_stream_idx < 0) {
            result.error_message = "No video stream found";
            avformat_close_input(&input_ctx);
            return result;
        }
        
        // Setup decoder
        AVStream* video_stream = input_ctx->streams[video_stream_idx];
        const AVCodec* decoder = avcodec_find_decoder(video_stream->codecpar->codec_id);
        if (!decoder) {
            result.error_message = "Decoder not found";
            avformat_close_input(&input_ctx);
            return result;
        }
        
        AVCodecContext* dec_ctx = avcodec_alloc_context3(decoder);
        avcodec_parameters_to_context(dec_ctx, video_stream->codecpar);
        
        if (avcodec_open2(dec_ctx, decoder, nullptr) < 0) {
            result.error_message = "Failed to open decoder";
            avcodec_free_context(&dec_ctx);
            avformat_close_input(&input_ctx);
            return result;
        }
        
        // Setup encoder (NVENC if available, otherwise libx264)
        const AVCodec* encoder = nullptr;
        if (hw_ctx_->available) {
            encoder = avcodec_find_encoder_by_name("h264_nvenc");
        }
        if (!encoder) {
            encoder = avcodec_find_encoder_by_name("libx264");
        }
        if (!encoder) {
            encoder = avcodec_find_encoder(AV_CODEC_ID_H264);
        }
        
        if (!encoder) {
            result.error_message = "No H.264 encoder found";
            avcodec_free_context(&dec_ctx);
            avformat_close_input(&input_ctx);
            return result;
        }
        
        std::cout << "  Using encoder: " << encoder->name << std::endl;
        
        AVCodecContext* enc_ctx = avcodec_alloc_context3(encoder);
        enc_ctx->width = req.target_width;
        enc_ctx->height = req.target_height;
        enc_ctx->time_base = {1, req.target_fps};
        enc_ctx->framerate = {req.target_fps, 1};
        enc_ctx->bit_rate = req.target_bitrate;
        enc_ctx->gop_size = 30;
        enc_ctx->max_b_frames = 2;
        enc_ctx->pix_fmt = AV_PIX_FMT_YUV420P;
        
        // Encoder-specific settings
        if (strcmp(encoder->name, "h264_nvenc") == 0) {
            av_opt_set(enc_ctx->priv_data, "preset", "p4", 0);
            av_opt_set(enc_ctx->priv_data, "tune", "ll", 0);
            av_opt_set(enc_ctx->priv_data, "rc", "vbr", 0);
        } else if (strcmp(encoder->name, "libx264") == 0) {
            av_opt_set(enc_ctx->priv_data, "preset", "veryfast", 0);
            av_opt_set(enc_ctx->priv_data, "tune", "zerolatency", 0);
        }
        
        if (avcodec_open2(enc_ctx, encoder, nullptr) < 0) {
            result.error_message = "Failed to open encoder";
            avcodec_free_context(&enc_ctx);
            avcodec_free_context(&dec_ctx);
            avformat_close_input(&input_ctx);
            return result;
        }
        
        // Create output file
        AVFormatContext* output_ctx = nullptr;
        if (avformat_alloc_output_context2(&output_ctx, nullptr, "mp4", req.output_path.c_str()) < 0) {
            result.error_message = "Failed to create output context";
            avcodec_free_context(&enc_ctx);
            avcodec_free_context(&dec_ctx);
            avformat_close_input(&input_ctx);
            return result;
        }
        
        // Add video stream to output
        AVStream* out_video_stream = avformat_new_stream(output_ctx, encoder);
        avcodec_parameters_from_context(out_video_stream->codecpar, enc_ctx);
        out_video_stream->time_base = enc_ctx->time_base;
        
        // Open output file
        if (!(output_ctx->oformat->flags & AVFMT_NOFILE)) {
            if (avio_open(&output_ctx->pb, req.output_path.c_str(), AVIO_FLAG_WRITE) < 0) {
                result.error_message = "Failed to open output file";
                avformat_free_context(output_ctx);
                avcodec_free_context(&enc_ctx);
                avcodec_free_context(&dec_ctx);
                avformat_close_input(&input_ctx);
                return result;
            }
        }
        
        // Write header
        if (avformat_write_header(output_ctx, nullptr) < 0) {
            result.error_message = "Failed to write header";
            avio_closep(&output_ctx->pb);
            avformat_free_context(output_ctx);
            avcodec_free_context(&enc_ctx);
            avcodec_free_context(&dec_ctx);
            avformat_close_input(&input_ctx);
            return result;
        }
        
        // Setup scaler for resolution conversion
        SwsContext* sws_ctx = sws_getContext(
            dec_ctx->width, dec_ctx->height, dec_ctx->pix_fmt,
            req.target_width, req.target_height, AV_PIX_FMT_YUV420P,
            SWS_BILINEAR, nullptr, nullptr, nullptr
        );
        
        // Seek to start position
        int64_t seek_target = static_cast<int64_t>(req.start_time_seconds * AV_TIME_BASE);
        av_seek_frame(input_ctx, -1, seek_target, AVSEEK_FLAG_BACKWARD);
        avcodec_flush_buffers(dec_ctx);
        
        // Allocate frames
        AVFrame* dec_frame = av_frame_alloc();
        AVFrame* scaled_frame = av_frame_alloc();
        scaled_frame->format = AV_PIX_FMT_YUV420P;
        scaled_frame->width = req.target_width;
        scaled_frame->height = req.target_height;
        av_frame_get_buffer(scaled_frame, 0);
        
        AVPacket* pkt = av_packet_alloc();
        AVPacket* out_pkt = av_packet_alloc();
        
        // Calculate end time
        double end_time = req.start_time_seconds + req.duration_seconds;
        int64_t frame_count = 0;
        int64_t pts = 0;
        
        std::cout << "  Encoding frames..." << std::endl;
        
        // MAIN DECODE/ENCODE LOOP
        while (av_read_frame(input_ctx, pkt) >= 0) {
            if (pkt->stream_index != video_stream_idx) {
                av_packet_unref(pkt);
                continue;
            }
            
            // Check if we've passed end time
            double pkt_time = pkt->pts * av_q2d(video_stream->time_base);
            if (pkt_time > end_time) {
                av_packet_unref(pkt);
                break;
            }
            
            // Skip frames before start time
            if (pkt_time < req.start_time_seconds) {
                av_packet_unref(pkt);
                continue;
            }
            
            // Decode
            int ret = avcodec_send_packet(dec_ctx, pkt);
            av_packet_unref(pkt);
            
            if (ret < 0) continue;
            
            while (ret >= 0) {
                ret = avcodec_receive_frame(dec_ctx, dec_frame);
                if (ret == AVERROR(EAGAIN) || ret == AVERROR_EOF) break;
                if (ret < 0) break;
                
                // Scale/convert frame
                sws_scale(sws_ctx,
                    dec_frame->data, dec_frame->linesize, 0, dec_frame->height,
                    scaled_frame->data, scaled_frame->linesize
                );
                
                // Set PTS for output
                scaled_frame->pts = pts++;
                
                // Encode
                ret = avcodec_send_frame(enc_ctx, scaled_frame);
                if (ret < 0) continue;
                
                while (ret >= 0) {
                    ret = avcodec_receive_packet(enc_ctx, out_pkt);
                    if (ret == AVERROR(EAGAIN) || ret == AVERROR_EOF) break;
                    if (ret < 0) break;
                    
                    // Rescale timestamps
                    av_packet_rescale_ts(out_pkt, enc_ctx->time_base, out_video_stream->time_base);
                    out_pkt->stream_index = 0;
                    
                    // Write packet
                    av_interleaved_write_frame(output_ctx, out_pkt);
                    av_packet_unref(out_pkt);
                    frame_count++;
                }
            }
        }
        
        // Flush encoder
        avcodec_send_frame(enc_ctx, nullptr);
        while (avcodec_receive_packet(enc_ctx, out_pkt) >= 0) {
            av_packet_rescale_ts(out_pkt, enc_ctx->time_base, out_video_stream->time_base);
            out_pkt->stream_index = 0;
            av_interleaved_write_frame(output_ctx, out_pkt);
            av_packet_unref(out_pkt);
            frame_count++;
        }
        
        // Write trailer
        av_write_trailer(output_ctx);
        
        // Cleanup
        av_packet_free(&pkt);
        av_packet_free(&out_pkt);
        av_frame_free(&dec_frame);
        av_frame_free(&scaled_frame);
        sws_freeContext(sws_ctx);
        
        if (!(output_ctx->oformat->flags & AVFMT_NOFILE)) {
            avio_closep(&output_ctx->pb);
        }
        avformat_free_context(output_ctx);
        avcodec_free_context(&enc_ctx);
        avcodec_free_context(&dec_ctx);
        avformat_close_input(&input_ctx);
        
        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(end - start);
        
        result.success = true;
        result.output_path = req.output_path;
        result.processing_time_ms = static_cast<double>(duration.count());
        
        std::cout << "✓ Clip extracted: " << frame_count << " frames in " 
                  << result.processing_time_ms << "ms" << std::endl;
        std::cout << "  Output: " << req.output_path << std::endl;
        
        return result;
    }
    
private:
    std::unique_ptr<HWContext> hw_ctx_;
};

// Job queue for parallel processing
class JobQueue {
public:
    void push(const ClipRequest& request) {
        std::lock_guard<std::mutex> lock(mutex_);
        queue_.push(request);
        cv_.notify_one();
    }
    
    bool pop(ClipRequest& request) {
        std::unique_lock<std::mutex> lock(mutex_);
        cv_.wait(lock, [this]{ return !queue_.empty() || shutdown_; });
        if (shutdown_ && queue_.empty()) return false;
        request = queue_.front();
        queue_.pop();
        return true;
    }
    
    void shutdown() {
        std::lock_guard<std::mutex> lock(mutex_);
        shutdown_ = true;
        cv_.notify_all();
    }
    
private:
    std::queue<ClipRequest> queue_;
    std::mutex mutex_;
    std::condition_variable cv_;
    bool shutdown_ = false;
};

// Main video processor service
class VideoProcessor {
public:
    VideoProcessor(int num_workers = 4) {
        std::cout << "Starting Video Processor with " << num_workers << " workers" << std::endl;
        
        for (int i = 0; i < num_workers; i++) {
            workers_.emplace_back(&VideoProcessor::worker_loop, this, i);
        }
    }
    
    ~VideoProcessor() {
        job_queue_.shutdown();
        for (auto& w : workers_) {
            if (w.joinable()) w.join();
        }
    }
    
    void submit(const ClipRequest& request) {
        job_queue_.push(request);
    }
    
private:
    void worker_loop(int worker_id) {
        ClipExtractor extractor;
        ClipRequest request;
        
        while (job_queue_.pop(request)) {
            std::cout << "[Worker " << worker_id << "] Processing: " << request.request_id << std::endl;
            ClipResult result = extractor.extract(request);
            
            // TODO: Send result via RabbitMQ
            if (result.success) {
                std::cout << "[Worker " << worker_id << "] ✓ Complete: " << request.request_id << std::endl;
            } else {
                std::cout << "[Worker " << worker_id << "] ✗ Failed: " << result.error_message << std::endl;
            }
        }
    }
    
    JobQueue job_queue_;
    std::vector<std::thread> workers_;
};

}  // namespace clipmachine

// Main entry point
int main(int argc, char* argv[]) {
    std::cout << "═══════════════════════════════════════════════" << std::endl;
    std::cout << "    Stream Clip Machine - Video Processor" << std::endl;
    std::cout << "═══════════════════════════════════════════════" << std::endl;
    std::cout << "FFmpeg version: " << av_version_info() << std::endl;
    
    clipmachine::VideoProcessor processor(4);
    
    // Test with a sample request
    if (argc > 1) {
        clipmachine::ClipRequest req;
        req.request_id = "test_001";
        req.input_path = argv[1];
        req.start_time_seconds = argc > 2 ? std::stod(argv[2]) : 0.0;
        req.duration_seconds = argc > 3 ? std::stod(argv[3]) : 30.0;
        req.output_path = argc > 4 ? argv[4] : "/tmp/output.mp4";
        req.target_width = 1080;
        req.target_height = 1920;
        req.target_fps = 30;
        req.target_bitrate = 8000000;
        
        processor.submit(req);
        
        // Wait a bit for processing
        std::this_thread::sleep_for(std::chrono::seconds(60));
    } else {
        std::cout << "\nUsage: " << argv[0] << " <input.mp4> [start_sec] [duration_sec] [output.mp4]" << std::endl;
        std::cout << "\nVideo processor ready. Waiting for jobs..." << std::endl;
        
        // Keep running
        while (true) {
            std::this_thread::sleep_for(std::chrono::seconds(1));
        }
    }
    
    return 0;
}
