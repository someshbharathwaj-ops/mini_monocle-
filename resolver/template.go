package resolver

import (
	"fmt"
	"mini-datadog/workload"
	"os"
	"path/filepath"
	"strings"

	"go.yaml.in/yaml/v3"
)

type TLSConfig struct {
	Enabled            bool   `yaml:"enabled" json:"enabled"`
	Insecure           bool   `yaml:"insecure" json:"insecure"`
	InsecureSkipVerify bool   `yaml:"insecure_skip_verify" json:"insecure_skip_verify"`
	CAFile             string `yaml:"ca_file,omitempty" json:"ca_file,omitempty"`
	CertFile           string `yaml:"cert_file,omitempty" json:"cert_file,omitempty"`
	KeyFile            string `yaml:"key_file,omitempty" json:"key_file,omitempty"`
}

type IntegrationTemplate struct {
	Technology         string   `json:"technology"`
	ReceiverName       string   `json:"receiver_name"`
	DefaultPort        uint16   `json:"default_port"`
	Scheme             string   `json:"scheme,omitempty"`
	Signal             string   `json:"signal"`
	CollectionInterval string   `json:"collection_interval"`
	RequiresAuth       bool     `json:"requires_auth"`
	Scrapers           []string `json:"scrapers,omitempty"`
	DBSystemSemantic   string   `json:"db_system,omitempty"`
}

type IntegrationOverride struct {
	CollectionInterval string    `yaml:"collection_interval"`
	Username           string    `yaml:"username"`
	PasswordEnv        string    `yaml:"password_env"`
	AuthDatabase       string    `yaml:"auth_database"`
	Databases          []string  `yaml:"databases"`
	ProtocolVersion    string    `yaml:"protocol_version"`
	TLS                TLSConfig `yaml:"tls"`
}

type IntegrationSettingsFile struct {
	DiscoveryMode      string                         `yaml:"discovery_mode"`
	DiscoveryInterval  string                         `yaml:"discovery_interval"`
	CollectionInterval string                         `yaml:"collection_interval"`
	Integrations       map[string]IntegrationOverride `yaml:"integrations"`
}

var DefaultTemplates = map[string]IntegrationTemplate{
	"redis": {
		Technology:         "redis",
		ReceiverName:       "redis",
		DefaultPort:        6379,
		Signal:             "metrics",
		CollectionInterval: "10s",
		RequiresAuth:       false,
		DBSystemSemantic:   "redis",
	},
	"postgresql": {
		Technology:         "postgresql",
		ReceiverName:       "postgresql",
		DefaultPort:        5432,
		Signal:             "metrics",
		CollectionInterval: "10s",
		RequiresAuth:       true,
		DBSystemSemantic:   "postgresql",
	},
	"mongodb": {
		Technology:         "mongodb",
		ReceiverName:       "mongodb",
		DefaultPort:        27017,
		Signal:             "metrics",
		CollectionInterval: "10s",
		RequiresAuth:       false,
		DBSystemSemantic:   "mongodb",
	},
	"rabbitmq": {
		Technology:         "rabbitmq",
		ReceiverName:       "rabbitmq",
		DefaultPort:        15672,
		Scheme:             "http",
		Signal:             "metrics",
		CollectionInterval: "10s",
		RequiresAuth:       true,
		DBSystemSemantic:   "rabbitmq",
	},
	"kafka": {
		Technology:         "kafka",
		ReceiverName:       "kafkametrics",
		DefaultPort:        9092,
		Signal:             "metrics",
		CollectionInterval: "10s",
		RequiresAuth:       false,
		Scrapers:           []string{"brokers", "topics", "consumers"},
		DBSystemSemantic:   "kafka",
	},
}

func LoadIntegrationSettings(path string) IntegrationSettingsFile {
	settings := IntegrationSettingsFile{
		DiscoveryMode:      "snapshot",
		DiscoveryInterval:  "15s",
		CollectionInterval: "10s",
		Integrations:       make(map[string]IntegrationOverride),
	}
	if path == "" {
		path = filepath.Join("configs", "integrations.yaml")
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		return settings
	}
	_ = yaml.Unmarshal(raw, &settings)
	if settings.Integrations == nil {
		settings.Integrations = make(map[string]IntegrationOverride)
	}
	if settings.CollectionInterval == "" {
		settings.CollectionInterval = "10s"
	}
	return settings
}

func sanitizeEnvToken(s string) string {
	var b strings.Builder
	for _, r := range strings.ToUpper(s) {
		if (r >= 'A' && r <= 'Z') || (r >= '0' && r <= '9') {
			b.WriteRune(r)
		} else {
			b.WriteByte('_')
		}
	}
	out := strings.Trim(b.String(), "_")
	if out == "" {
		return "DEFAULT"
	}
	return out
}

func resolveAuthRequirements(
	w workload.WorkLoad,
	tmpl IntegrationTemplate,
	override IntegrationOverride,
	cfg *CollectorConfig,
) (blockedReason string) {
	cfg.SecretRef = fmt.Sprintf("SOFY_SECRET_%s_%s", sanitizeEnvToken(tmpl.ReceiverName), sanitizeEnvToken(w.LogicalService))
	cfg.TLS = override.TLS
	if !cfg.TLS.Enabled && !cfg.TLS.Insecure && cfg.TLS.CAFile == "" {
		cfg.TLS.Insecure = true
	}

	switch tmpl.Technology {
	case "redis":
		if override.PasswordEnv != "" {
			if val := os.Getenv(override.PasswordEnv); val != "" {
				cfg.PasswordEnvVar = override.PasswordEnv
				cfg.setRuntimeSecret(override.PasswordEnv, val)
			}
		} else if p, ok := w.GetAuthorizedSecret("REDIS_PASSWORD"); ok && p != "" {
			cfg.PasswordEnvVar = cfg.SecretRef
			cfg.setRuntimeSecret(cfg.SecretRef, p)
		}
		return ""

	case "postgresql":
		user := firstNonEmpty(
			override.Username,
			os.Getenv("SOFY_POSTGRES_USER"),
			w.ConfigHints["POSTGRES_USER"],
			w.ConfigHints["PGUSER"],
		)
		db := firstNonEmpty(
			os.Getenv("SOFY_POSTGRES_DB"),
			w.ConfigHints["POSTGRES_DB"],
			w.ConfigHints["PGDATABASE"],
		)
		if len(override.Databases) > 0 {
			cfg.Databases = append([]string(nil), override.Databases...)
		} else if db != "" {
			cfg.Databases = []string{db}
		}

		trustAuth := strings.EqualFold(w.ConfigHints["POSTGRES_HOST_AUTH_METHOD"], "trust")
		pass := resolveSecretFromSources(
			override.PasswordEnv,
			"SOFY_POSTGRES_PASSWORD",
			w,
			"POSTGRES_PASSWORD",
			"PGPASSWORD",
		)

		if user == "" {
			return "missing authorized PostgreSQL username (POSTGRES_USER / SOFY_POSTGRES_USER)"
		}
		cfg.Username = user
		if !trustAuth {
			if pass == "" {
				return "missing authorized PostgreSQL password (POSTGRES_PASSWORD / SOFY_POSTGRES_PASSWORD)"
			}
			cfg.PasswordEnvVar = cfg.SecretRef
			cfg.setRuntimeSecret(cfg.SecretRef, pass)
		} else {
			cfg.TrustAuth = true
		}
		return ""

	case "mongodb":
		user := firstNonEmpty(
			override.Username,
			os.Getenv("SOFY_MONGODB_USER"),
			w.ConfigHints["MONGO_INITDB_ROOT_USERNAME"],
		)
		pass := resolveSecretFromSources(
			override.PasswordEnv,
			"SOFY_MONGODB_PASSWORD",
			w,
			"MONGO_INITDB_ROOT_PASSWORD",
		)
		if user != "" {
			if pass == "" {
				return "MongoDB username configured without authorized password"
			}
			cfg.Username = user
			cfg.PasswordEnvVar = cfg.SecretRef
			cfg.setRuntimeSecret(cfg.SecretRef, pass)
			cfg.AuthDatabase = firstNonEmpty(override.AuthDatabase, os.Getenv("SOFY_MONGODB_AUTH_DB"), "admin")
		}
		return ""

	case "rabbitmq":
		user := firstNonEmpty(
			override.Username,
			os.Getenv("SOFY_RABBITMQ_USER"),
			w.ConfigHints["RABBITMQ_DEFAULT_USER"],
		)
		pass := resolveSecretFromSources(
			override.PasswordEnv,
			"SOFY_RABBITMQ_PASSWORD",
			w,
			"RABBITMQ_DEFAULT_PASS",
		)
		if user == "" || pass == "" {
			return "missing authorized RabbitMQ management credentials (RABBITMQ_DEFAULT_USER/PASS or SOFY_RABBITMQ_*)"
		}
		cfg.Username = user
		cfg.PasswordEnvVar = cfg.SecretRef
		cfg.setRuntimeSecret(cfg.SecretRef, pass)
		return ""

	case "kafka":
		cfg.ProtocolVersion = firstNonEmpty(override.ProtocolVersion, os.Getenv("SOFY_KAFKA_PROTOCOL_VERSION"), "3.8.0")
		cfg.Scrapers = append([]string(nil), tmpl.Scrapers...)
		cfg.AdvertisedListeners = w.ConfigHints["KAFKA_ADVERTISED_LISTENERS"]
		if user := firstNonEmpty(override.Username, os.Getenv("SOFY_KAFKA_SASL_USER")); user != "" {
			pass := resolveSecretFromSources(override.PasswordEnv, "SOFY_KAFKA_SASL_PASSWORD", w, "KAFKA_SASL_PASSWORD")
			if pass == "" {
				return "Kafka SASL username provided without password"
			}
			cfg.Username = user
			cfg.PasswordEnvVar = cfg.SecretRef
			cfg.setRuntimeSecret(cfg.SecretRef, pass)
		}
		return ""
	}
	return ""
}

func resolveSecretFromSources(overrideEnvVar, operatorEnvVar string, w workload.WorkLoad, containerKeys ...string) string {
	if overrideEnvVar != "" {
		if v := os.Getenv(overrideEnvVar); v != "" {
			return v
		}
	}
	if operatorEnvVar != "" {
		if v := os.Getenv(operatorEnvVar); v != "" {
			return v
		}
	}
	for _, k := range containerKeys {
		if v, ok := w.GetAuthorizedSecret(k); ok && v != "" {
			return v
		}
	}
	return ""
}

func firstNonEmpty(vals ...string) string {
	for _, v := range vals {
		if strings.TrimSpace(v) != "" {
			return strings.TrimSpace(v)
		}
	}
	return ""
}
