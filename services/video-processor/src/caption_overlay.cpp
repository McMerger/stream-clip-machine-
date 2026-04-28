// Caption Overlay - Burns captions onto video clips
// Supports TikTok-style animated captions

#include <iostream>
#include <string>
#include <vector>

extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersink.h>
#include <libavfilter/buffersrc.h>
#include <libavutil/opt.h>
}

namespace clipmachine {

// Caption segment with timing
struct CaptionSegment {
    std::string text;
    double start_time;  // seconds
    double end_time;    // seconds
    std::string style;  // "word_highlight", "full_line", "bounce"
};

// Caption style configuration
struct CaptionStyle {
    std::string font_family = "Arial";
    int font_size = 48;
    std::string text_color = "white";
    std::string outline_color = "black";
    int outline_width = 3;
    std::string shadow_color = "black@0.5";
    int shadow_offset = 2;
    std::string position = "center";  // "top", "center", "bottom"
    bool word_by_word = true;  // TikTok style word highlighting
    std::string highlight_color = "#FFD700";  // Gold for highlighted word
};

// Preset styles
CaptionStyle getTikTokStyle() {
    CaptionStyle style;
    style.font_family = "Montserrat";
    style.font_size = 56;
    style.text_color = "white";
    style.outline_color = "black";
    style.outline_width = 4;
    style.word_by_word = true;
    style.highlight_color = "#FFD700";
    style.position = "center";
    return style;
}

CaptionStyle getNewsStyle() {
    CaptionStyle style;
    style.font_family = "Arial";
    style.font_size = 36;
    style.text_color = "white";
    style.outline_color = "black";
    style.outline_width = 2;
    style.word_by_word = false;
    style.position = "bottom";
    return style;
}

CaptionStyle getMinimalStyle() {
    CaptionStyle style;
    style.font_family = "Helvetica";
    style.font_size = 32;
    style.text_color = "white";
    style.outline_color = "none";
    style.outline_width = 0;
    style.shadow_color = "black@0.7";
    style.shadow_offset = 3;
    style.word_by_word = false;
    style.position = "bottom";
    return style;
}

class CaptionOverlay {
public:
    CaptionOverlay() = default;
    
    // Generate FFmpeg filter string for captions
    std::string generateFilterString(
        const std::vector<CaptionSegment>& segments,
        const CaptionStyle& style,
        int video_width,
        int video_height
    ) {
        std::string filter;
        
        // Calculate Y position based on style.position
        int y_pos = calculateYPosition(style.position, video_height, style.font_size);
        
        // Build drawtext filter for each segment
        for (size_t i = 0; i < segments.size(); i++) {
            const auto& seg = segments[i];
            
            if (style.word_by_word) {
                // TikTok-style word-by-word highlighting
                filter += generateWordByWordFilter(seg, style, video_width, y_pos);
            } else {
                // Simple full text display
                filter += generateSimpleTextFilter(seg, style, video_width, y_pos);
            }
            
            if (i < segments.size() - 1) {
                filter += ",";
            }
        }
        
        return filter;
    }
    
    // Apply captions to a video file
    bool applyToVideo(
        const std::string& input_path,
        const std::string& output_path,
        const std::vector<CaptionSegment>& segments,
        const std::string& style_name = "tiktok"
    ) {
        CaptionStyle style;
        if (style_name == "tiktok") {
            style = getTikTokStyle();
        } else if (style_name == "news") {
            style = getNewsStyle();
        } else {
            style = getMinimalStyle();
        }
        
        // This would initialize the filter graph and process the video
        // Full implementation would use FFmpeg's filter API
        
        std::cout << "Applying " << style_name << " captions to " << input_path << std::endl;
        std::cout << "Output: " << output_path << std::endl;
        
        return true;
    }
    
private:
    int calculateYPosition(const std::string& position, int height, int font_size) {
        if (position == "top") {
            return height * 0.15;
        } else if (position == "bottom") {
            return height * 0.85 - font_size;
        } else {  // center
            return height * 0.5;
        }
    }
    
    std::string generateWordByWordFilter(
        const CaptionSegment& segment,
        const CaptionStyle& style,
        int video_width,
        int y_pos
    ) {
        // Split text into words
        std::vector<std::string> words;
        std::string word;
        for (char c : segment.text) {
            if (c == ' ') {
                if (!word.empty()) {
                    words.push_back(word);
                    word.clear();
                }
            } else {
                word += c;
            }
        }
        if (!word.empty()) {
            words.push_back(word);
        }
        
        if (words.empty()) return "";
        
        // Calculate timing per word
        double duration = segment.end_time - segment.start_time;
        double time_per_word = duration / words.size();
        
        // Build filter string
        std::string filter;
        double current_time = segment.start_time;
        
        for (size_t i = 0; i < words.size(); i++) {
            double word_end = current_time + time_per_word;
            
            // Format: drawtext=enable='between(t,start,end)':...
            filter += "drawtext=enable='between(t," + 
                      std::to_string(current_time) + "," + 
                      std::to_string(word_end) + ")'";
            
            // Build the display text with highlighted current word
            std::string display_text;
            for (size_t j = 0; j < words.size(); j++) {
                if (j == i) {
                    // Highlighted word (would use different color)
                    display_text += words[j];
                } else {
                    display_text += words[j];
                }
                if (j < words.size() - 1) {
                    display_text += " ";
                }
            }
            
            filter += ":text='" + escapeText(display_text) + "'";
            filter += ":fontfile=/usr/share/fonts/truetype/" + style.font_family + ".ttf";
            filter += ":fontsize=" + std::to_string(style.font_size);
            filter += ":fontcolor=" + style.text_color;
            filter += ":borderw=" + std::to_string(style.outline_width);
            filter += ":bordercolor=" + style.outline_color;
            filter += ":x=(w-text_w)/2";
            filter += ":y=" + std::to_string(y_pos);
            
            current_time = word_end;
            
            if (i < words.size() - 1) {
                filter += ",";
            }
        }
        
        return filter;
    }
    
    std::string generateSimpleTextFilter(
        const CaptionSegment& segment,
        const CaptionStyle& style,
        int video_width,
        int y_pos
    ) {
        std::string filter = "drawtext=enable='between(t," + 
                             std::to_string(segment.start_time) + "," + 
                             std::to_string(segment.end_time) + ")'";
        
        filter += ":text='" + escapeText(segment.text) + "'";
        filter += ":fontsize=" + std::to_string(style.font_size);
        filter += ":fontcolor=" + style.text_color;
        filter += ":borderw=" + std::to_string(style.outline_width);
        filter += ":bordercolor=" + style.outline_color;
        filter += ":x=(w-text_w)/2";
        filter += ":y=" + std::to_string(y_pos);
        
        return filter;
    }
    
    std::string escapeText(const std::string& text) {
        std::string escaped;
        for (char c : text) {
            if (c == '\'' || c == ':' || c == '\\') {
                escaped += '\\';
            }
            escaped += c;
        }
        return escaped;
    }
};

}  // namespace clipmachine
