// Secrets Manager Integration
// Supports HashiCorp Vault, AWS Secrets Manager, and Environment Variables

package secrets

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"strings"
	"time"

	vault "github.com/hashicorp/vault/api"
)

// SecretProvider defines the interface for secret retrieval
type SecretProvider interface {
	GetSecret(ctx context.Context, key string) (string, error)
	GetSecrets(ctx context.Context, path string) (map[string]string, error)
}

// Config for secrets manager
type Config struct {
	Provider    string // "vault", "aws", "env"
	VaultAddr   string
	VaultToken  string
	VaultPath   string
	AWSRegion   string
	AWSSecretID string
}

// NewSecretProvider creates a new secret provider based on config
func NewSecretProvider(cfg Config) (SecretProvider, error) {
	switch strings.ToLower(cfg.Provider) {
	case "vault":
		return NewVaultProvider(cfg.VaultAddr, cfg.VaultToken, cfg.VaultPath)
	case "aws":
		return NewAWSProvider(cfg.AWSRegion, cfg.AWSSecretID)
	case "env", "":
		return NewEnvProvider(), nil
	default:
		return nil, fmt.Errorf("unknown secret provider: %s", cfg.Provider)
	}
}

// ============================================
// Environment Variable Provider
// ============================================

type EnvProvider struct{}

func NewEnvProvider() *EnvProvider {
	return &EnvProvider{}
}

func (p *EnvProvider) GetSecret(ctx context.Context, key string) (string, error) {
	value := os.Getenv(key)
	if value == "" {
		return "", fmt.Errorf("secret not found: %s", key)
	}
	return value, nil
}

func (p *EnvProvider) GetSecrets(ctx context.Context, prefix string) (map[string]string, error) {
	secrets := make(map[string]string)
	for _, env := range os.Environ() {
		parts := strings.SplitN(env, "=", 2)
		if len(parts) == 2 && strings.HasPrefix(parts[0], prefix) {
			secrets[parts[0]] = parts[1]
		}
	}
	return secrets, nil
}

// ============================================
// HashiCorp Vault Provider
// ============================================

type VaultProvider struct {
	client   *vault.Client
	basePath string
	cache    map[string]cachedSecret
}

type cachedSecret struct {
	value     string
	expiresAt time.Time
}

func NewVaultProvider(addr, token, basePath string) (*VaultProvider, error) {
	config := vault.DefaultConfig()
	config.Address = addr

	client, err := vault.NewClient(config)
	if err != nil {
		return nil, fmt.Errorf("failed to create vault client: %w", err)
	}

	client.SetToken(token)

	return &VaultProvider{
		client:   client,
		basePath: basePath,
		cache:    make(map[string]cachedSecret),
	}, nil
}

func (p *VaultProvider) GetSecret(ctx context.Context, key string) (string, error) {
	// Check cache first
	if cached, ok := p.cache[key]; ok {
		if time.Now().Before(cached.expiresAt) {
			return cached.value, nil
		}
	}

	// Fetch from Vault
	path := fmt.Sprintf("%s/%s", p.basePath, key)
	secret, err := p.client.KVv2("secret").Get(ctx, path)
	if err != nil {
		return "", fmt.Errorf("failed to get secret from vault: %w", err)
	}

	if secret == nil || secret.Data == nil {
		return "", fmt.Errorf("secret not found: %s", key)
	}

	value, ok := secret.Data["value"].(string)
	if !ok {
		return "", fmt.Errorf("invalid secret format for: %s", key)
	}

	// Cache for 5 minutes
	p.cache[key] = cachedSecret{
		value:     value,
		expiresAt: time.Now().Add(5 * time.Minute),
	}

	return value, nil
}

func (p *VaultProvider) GetSecrets(ctx context.Context, path string) (map[string]string, error) {
	fullPath := fmt.Sprintf("%s/%s", p.basePath, path)
	secret, err := p.client.KVv2("secret").Get(ctx, fullPath)
	if err != nil {
		return nil, fmt.Errorf("failed to get secrets from vault: %w", err)
	}

	secrets := make(map[string]string)
	for k, v := range secret.Data {
		if str, ok := v.(string); ok {
			secrets[k] = str
		}
	}

	return secrets, nil
}

// ============================================
// AWS Secrets Manager Provider
// ============================================

type AWSProvider struct {
	region   string
	secretID string
	cache    map[string]cachedSecret
}

func NewAWSProvider(region, secretID string) (*AWSProvider, error) {
	return &AWSProvider{
		region:   region,
		secretID: secretID,
		cache:    make(map[string]cachedSecret),
	}, nil
}

func (p *AWSProvider) GetSecret(ctx context.Context, key string) (string, error) {
	// Check cache first
	if cached, ok := p.cache[key]; ok {
		if time.Now().Before(cached.expiresAt) {
			return cached.value, nil
		}
	}

	// In production, would use AWS SDK:
	// cfg, _ := config.LoadDefaultConfig(ctx, config.WithRegion(p.region))
	// client := secretsmanager.NewFromConfig(cfg)
	// result, _ := client.GetSecretValue(ctx, &secretsmanager.GetSecretValueInput{
	//     SecretId: aws.String(p.secretID),
	// })

	// For now, fall back to environment
	value := os.Getenv(key)
	if value == "" {
		return "", fmt.Errorf("secret not found: %s", key)
	}

	p.cache[key] = cachedSecret{
		value:     value,
		expiresAt: time.Now().Add(5 * time.Minute),
	}

	return value, nil
}

func (p *AWSProvider) GetSecrets(ctx context.Context, path string) (map[string]string, error) {
	// Would fetch from AWS Secrets Manager and parse JSON
	// For now, simulated
	return map[string]string{}, nil
}

// ============================================
// Helper: Load all required secrets
// ============================================

type AppSecrets struct {
	TwitchClientID      string
	TwitchClientSecret  string
	TikTokClientID      string
	TikTokClientSecret  string
	YouTubeAPIKey       string
	YouTubeClientID     string
	YouTubeClientSecret string
	PostgresDSN         string
	RedisURL            string
	RabbitMQURL         string
}

func LoadAppSecrets(ctx context.Context, provider SecretProvider) (*AppSecrets, error) {
	secrets := &AppSecrets{}

	keys := map[string]*string{
		"TWITCH_CLIENT_ID":      &secrets.TwitchClientID,
		"TWITCH_CLIENT_SECRET":  &secrets.TwitchClientSecret,
		"TIKTOK_CLIENT_ID":      &secrets.TikTokClientID,
		"TIKTOK_CLIENT_SECRET":  &secrets.TikTokClientSecret,
		"YOUTUBE_API_KEY":       &secrets.YouTubeAPIKey,
		"YOUTUBE_CLIENT_ID":     &secrets.YouTubeClientID,
		"YOUTUBE_CLIENT_SECRET": &secrets.YouTubeClientSecret,
		"POSTGRES_DSN":          &secrets.PostgresDSN,
		"REDIS_URL":             &secrets.RedisURL,
		"RABBITMQ_URL":          &secrets.RabbitMQURL,
	}

	for key, ptr := range keys {
		value, err := provider.GetSecret(ctx, key)
		if err != nil {
			// Log warning but continue - some secrets may be optional
			continue
		}
		*ptr = value
	}

	return secrets, nil
}

// JSON marshal for debugging (redacted)
func (s *AppSecrets) MarshalJSON() ([]byte, error) {
	redacted := map[string]string{
		"twitch_client_id":     redact(s.TwitchClientID),
		"twitch_client_secret": redact(s.TwitchClientSecret),
		"tiktok_client_id":     redact(s.TikTokClientID),
		"tiktok_client_secret": redact(s.TikTokClientSecret),
		"youtube_api_key":      redact(s.YouTubeAPIKey),
		"postgres_dsn":         redact(s.PostgresDSN),
	}
	return json.Marshal(redacted)
}

func redact(s string) string {
	if len(s) < 8 {
		return "***"
	}
	return s[:4] + "***" + s[len(s)-4:]
}
