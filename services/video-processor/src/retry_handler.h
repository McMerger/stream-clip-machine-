// Retry Logic for Video Processor
// Implements exponential backoff and failure recovery

#ifndef RETRY_HANDLER_H
#define RETRY_HANDLER_H

#include <functional>
#include <chrono>
#include <thread>
#include <random>
#include <iostream>

namespace clipmachine {

struct RetryConfig {
    int max_attempts = 3;
    int initial_delay_ms = 1000;
    int max_delay_ms = 30000;
    double backoff_multiplier = 2.0;
    double jitter_factor = 0.1;  // Add 10% random jitter
};

template<typename T>
class RetryHandler {
public:
    using Operation = std::function<T()>;
    using ShouldRetry = std::function<bool(const T&)>;
    
    RetryHandler(const RetryConfig& config = RetryConfig()) : config_(config) {}
    
    T execute(Operation op, ShouldRetry should_retry) {
        int attempt = 0;
        int delay_ms = config_.initial_delay_ms;
        
        while (attempt < config_.max_attempts) {
            attempt++;
            
            try {
                T result = op();
                
                if (!should_retry(result)) {
                    return result;  // Success
                }
                
                if (attempt >= config_.max_attempts) {
                    std::cerr << "Max retry attempts reached (" << config_.max_attempts << ")" << std::endl;
                    return result;
                }
                
                // Calculate delay with jitter
                int jitter = static_cast<int>(delay_ms * config_.jitter_factor * random_double());
                int actual_delay = delay_ms + jitter;
                
                std::cout << "Attempt " << attempt << " failed, retrying in " 
                          << actual_delay << "ms..." << std::endl;
                
                std::this_thread::sleep_for(std::chrono::milliseconds(actual_delay));
                
                // Exponential backoff
                delay_ms = std::min(
                    static_cast<int>(delay_ms * config_.backoff_multiplier),
                    config_.max_delay_ms
                );
                
            } catch (const std::exception& e) {
                std::cerr << "Attempt " << attempt << " threw exception: " << e.what() << std::endl;
                
                if (attempt >= config_.max_attempts) {
                    throw;
                }
                
                std::this_thread::sleep_for(std::chrono::milliseconds(delay_ms));
                delay_ms = std::min(
                    static_cast<int>(delay_ms * config_.backoff_multiplier),
                    config_.max_delay_ms
                );
            }
        }
        
        // Should never reach here
        return op();
    }
    
private:
    double random_double() {
        static std::random_device rd;
        static std::mt19937 gen(rd());
        static std::uniform_real_distribution<> dis(-1.0, 1.0);
        return dis(gen);
    }
    
    RetryConfig config_;
};

// Specialized retry for clip processing
class ClipRetryHandler {
public:
    ClipRetryHandler() : handler_(RetryConfig{3, 500, 5000, 2.0, 0.1}) {}
    
    template<typename ClipResult>
    ClipResult processWithRetry(std::function<ClipResult()> process_fn) {
        return handler_.execute(process_fn, [](const ClipResult& result) {
            return !result.success;  // Retry if not successful
        });
    }
    
private:
    RetryHandler<bool> handler_;
};

// Circuit breaker for external services
class CircuitBreaker {
public:
    CircuitBreaker(int failure_threshold = 5, int reset_timeout_seconds = 60)
        : failure_threshold_(failure_threshold)
        , reset_timeout_(reset_timeout_seconds)
        , failure_count_(0)
        , state_(State::CLOSED)
        , last_failure_time_(std::chrono::steady_clock::now()) {}
    
    enum class State { CLOSED, OPEN, HALF_OPEN };
    
    bool allowRequest() {
        if (state_ == State::CLOSED) {
            return true;
        }
        
        if (state_ == State::OPEN) {
            // Check if reset timeout has passed
            auto now = std::chrono::steady_clock::now();
            auto elapsed = std::chrono::duration_cast<std::chrono::seconds>(
                now - last_failure_time_
            ).count();
            
            if (elapsed >= reset_timeout_) {
                state_ = State::HALF_OPEN;
                return true;
            }
            return false;
        }
        
        // HALF_OPEN - allow one request for testing
        return true;
    }
    
    void recordSuccess() {
        failure_count_ = 0;
        state_ = State::CLOSED;
    }
    
    void recordFailure() {
        failure_count_++;
        last_failure_time_ = std::chrono::steady_clock::now();
        
        if (failure_count_ >= failure_threshold_) {
            state_ = State::OPEN;
            std::cerr << "Circuit breaker OPEN after " << failure_count_ << " failures" << std::endl;
        }
    }
    
    State getState() const { return state_; }
    
private:
    int failure_threshold_;
    int reset_timeout_;
    int failure_count_;
    State state_;
    std::chrono::steady_clock::time_point last_failure_time_;
};

}  // namespace clipmachine

#endif  // RETRY_HANDLER_H
