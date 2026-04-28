// RabbitMQ Integration for Video Processor
// Receives clip requests and sends back results

#ifndef RABBITMQ_CLIENT_H
#define RABBITMQ_CLIENT_H

#include <string>
#include <functional>
#include <memory>
#include <thread>
#include <atomic>

// Note: In production, would use amqp-cpp or rabbitmq-c library
// This is a simplified interface

namespace clipmachine {

struct RabbitMQConfig {
    std::string host = "localhost";
    int port = 5672;
    std::string user = "guest";
    std::string password = "guest";
    std::string vhost = "/";
};

// Message received callback
using MessageCallback = std::function<void(const std::string& body)>;

class RabbitMQClient {
public:
    RabbitMQClient(const RabbitMQConfig& config) : config_(config) {}
    
    bool connect() {
        // Would establish AMQP connection here
        // Using rabbitmq-c or amqp-cpp library
        std::cout << "Connecting to RabbitMQ: " << config_.host << ":" << config_.port << std::endl;
        connected_ = true;
        return true;
    }
    
    bool declareQueue(const std::string& queue_name) {
        if (!connected_) return false;
        std::cout << "Declared queue: " << queue_name << std::endl;
        return true;
    }
    
    bool publish(const std::string& queue_name, const std::string& message) {
        if (!connected_) return false;
        // Would publish message to queue
        std::cout << "Published to " << queue_name << ": " << message.size() << " bytes" << std::endl;
        return true;
    }
    
    void consume(const std::string& queue_name, MessageCallback callback) {
        if (!connected_) return;
        
        // Start consumer thread
        consumer_thread_ = std::thread([this, queue_name, callback]() {
            std::cout << "Started consuming from: " << queue_name << std::endl;
            
            while (running_) {
                // Would poll for messages here
                // For now, just sleep
                std::this_thread::sleep_for(std::chrono::milliseconds(100));
            }
        });
    }
    
    void stop() {
        running_ = false;
        if (consumer_thread_.joinable()) {
            consumer_thread_.join();
        }
    }
    
private:
    RabbitMQConfig config_;
    bool connected_ = false;
    std::atomic<bool> running_{true};
    std::thread consumer_thread_;
};

// JSON helper for message serialization
class JsonMessage {
public:
    static std::string createClipRequest(
        const std::string& clip_id,
        const std::string& stream_id,
        const std::string& video_data_base64,
        const std::string& title,
        const std::string& caption_style
    ) {
        // Simple JSON construction (would use nlohmann/json in production)
        std::string json = "{";
        json += "\"clip_id\":\"" + clip_id + "\",";
        json += "\"stream_id\":\"" + stream_id + "\",";
        json += "\"raw_video_data\":\"" + video_data_base64 + "\",";
        json += "\"title\":\"" + title + "\",";
        json += "\"caption_style\":\"" + caption_style + "\"";
        json += "}";
        return json;
    }
    
    static std::string createClipResult(
        const std::string& clip_id,
        bool success,
        const std::string& video_path,
        double processing_time_ms,
        const std::string& error_message = ""
    ) {
        std::string json = "{";
        json += "\"clip_id\":\"" + clip_id + "\",";
        json += "\"success\":" + std::string(success ? "true" : "false") + ",";
        json += "\"video_path\":\"" + video_path + "\",";
        json += "\"processing_time_ms\":" + std::to_string(processing_time_ms);
        if (!error_message.empty()) {
            json += ",\"error_message\":\"" + error_message + "\"";
        }
        json += "}";
        return json;
    }
};

}  // namespace clipmachine

#endif  // RABBITMQ_CLIENT_H
