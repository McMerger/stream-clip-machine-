// Audio Handler for Video Processor
// Handles audio stream extraction, encoding, and muxing

#ifndef AUDIO_HANDLER_H
#define AUDIO_HANDLER_H

#include <string>
#include <queue>
#include <vector>

extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libswresample/swresample.h>
#include <libavutil/audio_fifo.h>
#include <libavutil/opt.h>
}

namespace clipmachine {

// Audio configuration
struct AudioConfig {
    int sample_rate = 44100;
    int channels = 2;
    int64_t bit_rate = 128000;  // 128 kbps
    AVSampleFormat sample_fmt = AV_SAMPLE_FMT_FLTP;
};

// Audio packet with timing info
struct AudioPacket {
    std::vector<uint8_t> data;
    int64_t pts;
    int64_t dts;
    int duration;
};

class AudioHandler {
public:
    AudioHandler(const AudioConfig& config = AudioConfig()) : config_(config) {}
    
    ~AudioHandler() {
        cleanup();
    }
    
    // Initialize decoder for input audio stream
    bool initDecoder(AVCodecParameters* codecpar) {
        const AVCodec* decoder = avcodec_find_decoder(codecpar->codec_id);
        if (!decoder) {
            std::cerr << "Audio decoder not found" << std::endl;
            return false;
        }
        
        dec_ctx_ = avcodec_alloc_context3(decoder);
        if (avcodec_parameters_to_context(dec_ctx_, codecpar) < 0) {
            std::cerr << "Failed to copy audio codec params" << std::endl;
            return false;
        }
        
        if (avcodec_open2(dec_ctx_, decoder, nullptr) < 0) {
            std::cerr << "Failed to open audio decoder" << std::endl;
            return false;
        }
        
        std::cout << "Audio decoder initialized: " << decoder->name 
                  << " (" << dec_ctx_->sample_rate << " Hz, " 
                  << dec_ctx_->ch_layout.nb_channels << " ch)" << std::endl;
        
        return true;
    }
    
    // Initialize encoder for output audio
    bool initEncoder() {
        // Use AAC for output (widely compatible)
        const AVCodec* encoder = avcodec_find_encoder(AV_CODEC_ID_AAC);
        if (!encoder) {
            std::cerr << "AAC encoder not found" << std::endl;
            return false;
        }
        
        enc_ctx_ = avcodec_alloc_context3(encoder);
        enc_ctx_->sample_rate = config_.sample_rate;
        enc_ctx_->bit_rate = config_.bit_rate;
        enc_ctx_->sample_fmt = AV_SAMPLE_FMT_FLTP;
        
        // Set channel layout
        AVChannelLayout ch_layout = AV_CHANNEL_LAYOUT_STEREO;
        av_channel_layout_copy(&enc_ctx_->ch_layout, &ch_layout);
        
        enc_ctx_->time_base = {1, config_.sample_rate};
        
        if (avcodec_open2(enc_ctx_, encoder, nullptr) < 0) {
            std::cerr << "Failed to open audio encoder" << std::endl;
            return false;
        }
        
        // Initialize resampler if needed
        if (dec_ctx_) {
            initResampler();
        }
        
        // Initialize audio FIFO
        audio_fifo_ = av_audio_fifo_alloc(
            enc_ctx_->sample_fmt,
            enc_ctx_->ch_layout.nb_channels,
            enc_ctx_->frame_size * 2
        );
        
        std::cout << "Audio encoder initialized: AAC (" 
                  << config_.sample_rate << " Hz, " 
                  << config_.bit_rate / 1000 << " kbps)" << std::endl;
        
        return true;
    }
    
    // Initialize resampler for format conversion
    bool initResampler() {
        swr_ctx_ = swr_alloc();
        if (!swr_ctx_) return false;
        
        // Set input options
        av_opt_set_chlayout(swr_ctx_, "in_chlayout", &dec_ctx_->ch_layout, 0);
        av_opt_set_int(swr_ctx_, "in_sample_rate", dec_ctx_->sample_rate, 0);
        av_opt_set_sample_fmt(swr_ctx_, "in_sample_fmt", dec_ctx_->sample_fmt, 0);
        
        // Set output options
        AVChannelLayout out_layout = AV_CHANNEL_LAYOUT_STEREO;
        av_opt_set_chlayout(swr_ctx_, "out_chlayout", &out_layout, 0);
        av_opt_set_int(swr_ctx_, "out_sample_rate", config_.sample_rate, 0);
        av_opt_set_sample_fmt(swr_ctx_, "out_sample_fmt", enc_ctx_->sample_fmt, 0);
        
        if (swr_init(swr_ctx_) < 0) {
            std::cerr << "Failed to initialize resampler" << std::endl;
            return false;
        }
        
        return true;
    }
    
    // Decode an audio packet
    bool decodePacket(AVPacket* pkt, AVFrame* frame) {
        int ret = avcodec_send_packet(dec_ctx_, pkt);
        if (ret < 0) return false;
        
        ret = avcodec_receive_frame(dec_ctx_, frame);
        return ret >= 0;
    }
    
    // Resample decoded frame
    bool resampleFrame(AVFrame* in_frame, AVFrame* out_frame) {
        if (!swr_ctx_) return false;
        
        out_frame->format = enc_ctx_->sample_fmt;
        out_frame->sample_rate = config_.sample_rate;
        av_channel_layout_copy(&out_frame->ch_layout, &enc_ctx_->ch_layout);
        
        // Calculate output samples
        int out_samples = av_rescale_rnd(
            swr_get_delay(swr_ctx_, dec_ctx_->sample_rate) + in_frame->nb_samples,
            config_.sample_rate,
            dec_ctx_->sample_rate,
            AV_ROUND_UP
        );
        
        out_frame->nb_samples = out_samples;
        av_frame_get_buffer(out_frame, 0);
        
        int converted = swr_convert(
            swr_ctx_,
            out_frame->data, out_samples,
            (const uint8_t**)in_frame->data, in_frame->nb_samples
        );
        
        out_frame->nb_samples = converted;
        return converted > 0;
    }
    
    // Add samples to FIFO buffer
    bool addToFifo(AVFrame* frame) {
        if (!audio_fifo_) return false;
        
        if (av_audio_fifo_realloc(audio_fifo_, 
            av_audio_fifo_size(audio_fifo_) + frame->nb_samples) < 0) {
            return false;
        }
        
        return av_audio_fifo_write(audio_fifo_, 
            (void**)frame->data, frame->nb_samples) >= 0;
    }
    
    // Check if we have enough samples to encode
    bool hasEnoughSamples() {
        return audio_fifo_ && 
               av_audio_fifo_size(audio_fifo_) >= enc_ctx_->frame_size;
    }
    
    // Get frame from FIFO for encoding
    bool getFrameFromFifo(AVFrame* frame) {
        if (!hasEnoughSamples()) return false;
        
        frame->nb_samples = enc_ctx_->frame_size;
        frame->format = enc_ctx_->sample_fmt;
        frame->sample_rate = config_.sample_rate;
        av_channel_layout_copy(&frame->ch_layout, &enc_ctx_->ch_layout);
        
        if (av_frame_get_buffer(frame, 0) < 0) return false;
        
        return av_audio_fifo_read(audio_fifo_, 
            (void**)frame->data, enc_ctx_->frame_size) >= 0;
    }
    
    // Encode audio frame
    bool encodeFrame(AVFrame* frame, AVPacket* pkt) {
        frame->pts = pts_;
        pts_ += frame->nb_samples;
        
        int ret = avcodec_send_frame(enc_ctx_, frame);
        if (ret < 0) return false;
        
        ret = avcodec_receive_packet(enc_ctx_, pkt);
        return ret >= 0;
    }
    
    // Flush encoder
    bool flushEncoder(AVPacket* pkt) {
        avcodec_send_frame(enc_ctx_, nullptr);
        return avcodec_receive_packet(enc_ctx_, pkt) >= 0;
    }
    
    // Get encoder context for output stream
    AVCodecContext* getEncoderContext() { return enc_ctx_; }
    
    // Cleanup
    void cleanup() {
        if (dec_ctx_) {
            avcodec_free_context(&dec_ctx_);
            dec_ctx_ = nullptr;
        }
        if (enc_ctx_) {
            avcodec_free_context(&enc_ctx_);
            enc_ctx_ = nullptr;
        }
        if (swr_ctx_) {
            swr_free(&swr_ctx_);
            swr_ctx_ = nullptr;
        }
        if (audio_fifo_) {
            av_audio_fifo_free(audio_fifo_);
            audio_fifo_ = nullptr;
        }
    }
    
private:
    AudioConfig config_;
    AVCodecContext* dec_ctx_ = nullptr;
    AVCodecContext* enc_ctx_ = nullptr;
    SwrContext* swr_ctx_ = nullptr;
    AVAudioFifo* audio_fifo_ = nullptr;
    int64_t pts_ = 0;
};

}  // namespace clipmachine

#endif  // AUDIO_HANDLER_H
