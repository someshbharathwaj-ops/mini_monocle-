package resolver

import (
	"errors"
	"fmt"
	"strings"
	"sync"
)

type ReceiverBuilder interface {
	Name() string
	Build(config CollectorConfig) (map[string]interface{}, error)
}

type BuilderRegistry struct {
	mu       sync.RWMutex
	builders map[string]ReceiverBuilder
}

func NewBuilderRegistry() *BuilderRegistry {
	return &BuilderRegistry{
		builders: make(map[string]ReceiverBuilder),
	}
}

func NewDefaultBuilderRegistry() *BuilderRegistry {
	reg := NewBuilderRegistry()
	reg.Register(RedisBuilder{})
	reg.Register(PostgreSQLBuilder{})
	reg.Register(MongoDBBuilder{})
	reg.Register(RabbitMQBuilder{})
	reg.Register(KafkaMetricsBuilder{})
	return reg
}

func (r *BuilderRegistry) Register(b ReceiverBuilder) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.builders[b.Name()] = b
}

func (r *BuilderRegistry) Get(name string) (ReceiverBuilder, bool) {
	r.mu.RLock()
	defer r.mu.RUnlock()
	b, ok := r.builders[name]
	return b, ok
}

func (r *BuilderRegistry) SupportedReceivers() []string {
	r.mu.RLock()
	defer r.mu.RUnlock()
	names := make([]string, 0, len(r.builders))
	for k := range r.builders {
		names = append(names, k)
	}
	return names
}

func effectiveInterval(config CollectorConfig) string {
	if strings.TrimSpace(config.CollectionInterval) != "" {
		return config.CollectionInterval
	}
	return "10s"
}

func buildTLSBlock(tls TLSConfig) map[string]interface{} {
	block := map[string]interface{}{}
	if tls.CAFile != "" {
		block["ca_file"] = tls.CAFile
	}
	if tls.CertFile != "" {
		block["cert_file"] = tls.CertFile
	}
	if tls.KeyFile != "" {
		block["key_file"] = tls.KeyFile
	}
	if tls.InsecureSkipVerify {
		block["insecure_skip_verify"] = true
	}
	if len(block) == 0 || tls.Insecure {
		block["insecure"] = true
	}
	return block
}

// RedisBuilder generates OTel redisreceiver configuration.
type RedisBuilder struct{}

func (r RedisBuilder) Name() string {
	return "redis"
}

func (r RedisBuilder) Build(config CollectorConfig) (map[string]interface{}, error) {
	if config.Endpoint == "" {
		return nil, errors.New("redis endpoint is required")
	}
	out := map[string]interface{}{
		"endpoint":            config.Endpoint,
		"collection_interval": effectiveInterval(config),
	}
	if config.PasswordEnvVar != "" {
		out["password"] = fmt.Sprintf("${env:%s}", config.PasswordEnvVar)
	}
	return out, nil
}

// PostgreSQLBuilder generates OTel postgresqlreceiver configuration.
type PostgreSQLBuilder struct{}

func (p PostgreSQLBuilder) Name() string {
	return "postgresql"
}

func (p PostgreSQLBuilder) Build(config CollectorConfig) (map[string]interface{}, error) {
	if config.Endpoint == "" {
		return nil, errors.New("postgresql endpoint is required")
	}
	if config.Username == "" {
		return nil, errors.New("postgresql username is required")
	}
	if !config.TrustAuth && config.PasswordEnvVar == "" {
		return nil, errors.New("postgresql password reference is required unless trust auth is enabled")
	}
	out := map[string]interface{}{
		"endpoint":            config.Endpoint,
		"transport":           "tcp",
		"username":            config.Username,
		"collection_interval": effectiveInterval(config),
		"tls":                 buildTLSBlock(config.TLS),
	}
	if config.PasswordEnvVar != "" {
		out["password"] = fmt.Sprintf("${env:%s}", config.PasswordEnvVar)
	}
	if len(config.Databases) > 0 {
		out["databases"] = config.Databases
	}
	return out, nil
}

// MongoDBBuilder generates OTel mongodbreceiver configuration.
type MongoDBBuilder struct{}

func (m MongoDBBuilder) Name() string {
	return "mongodb"
}

func (m MongoDBBuilder) Build(config CollectorConfig) (map[string]interface{}, error) {
	if config.Endpoint == "" {
		return nil, errors.New("mongodb endpoint is required")
	}
	out := map[string]interface{}{
		"hosts": []map[string]interface{}{
			{"endpoint": config.Endpoint},
		},
		"direct_connection":   true,
		"collection_interval": effectiveInterval(config),
		"tls":                 buildTLSBlock(config.TLS),
	}
	if config.Username != "" {
		if config.PasswordEnvVar == "" {
			return nil, errors.New("mongodb password reference is required when username is set")
		}
		out["username"] = config.Username
		out["password"] = fmt.Sprintf("${env:%s}", config.PasswordEnvVar)
		if config.AuthDatabase != "" {
			out["auth_database"] = config.AuthDatabase
		}
	}
	return out, nil
}

// RabbitMQBuilder generates OTel rabbitmqreceiver configuration using the Management HTTP API.
type RabbitMQBuilder struct{}

func (r RabbitMQBuilder) Name() string {
	return "rabbitmq"
}

func (r RabbitMQBuilder) Build(config CollectorConfig) (map[string]interface{}, error) {
	if config.Endpoint == "" {
		return nil, errors.New("rabbitmq management endpoint is required")
	}
	if !strings.HasPrefix(config.Endpoint, "http://") && !strings.HasPrefix(config.Endpoint, "https://") {
		return nil, fmt.Errorf("rabbitmq endpoint must be HTTP/HTTPS management URL, got %q", config.Endpoint)
	}
	if config.Username == "" || config.PasswordEnvVar == "" {
		return nil, errors.New("rabbitmq management username and password reference are required")
	}
	out := map[string]interface{}{
		"endpoint":            config.Endpoint,
		"username":            config.Username,
		"password":            fmt.Sprintf("${env:%s}", config.PasswordEnvVar),
		"collection_interval": effectiveInterval(config),
	}
	if strings.HasPrefix(config.Endpoint, "https://") {
		out["tls"] = buildTLSBlock(config.TLS)
	}
	return out, nil
}

// KafkaMetricsBuilder generates OTel kafkametricsreceiver configuration.
type KafkaMetricsBuilder struct{}

func (k KafkaMetricsBuilder) Name() string {
	return "kafkametrics"
}

func (k KafkaMetricsBuilder) Build(config CollectorConfig) (map[string]interface{}, error) {
	if config.Endpoint == "" {
		return nil, errors.New("kafka broker endpoint is required")
	}
	scrapers := config.Scrapers
	if len(scrapers) == 0 {
		scrapers = []string{"brokers", "topics", "consumers"}
	}
	protoVer := config.ProtocolVersion
	if protoVer == "" {
		protoVer = "3.8.0"
	}
	out := map[string]interface{}{
		"brokers":             []string{config.Endpoint},
		"protocol_version":    protoVer,
		"scrapers":            scrapers,
		"collection_interval": effectiveInterval(config),
	}
	if config.Username != "" && config.PasswordEnvVar != "" {
		out["auth"] = map[string]interface{}{
			"sasl": map[string]interface{}{
				"username":  config.Username,
				"password":  fmt.Sprintf("${env:%s}", config.PasswordEnvVar),
				"mechanism": "PLAIN",
			},
		}
	}
	return out, nil
}
