package detector

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"time"

	"github.com/moby/moby/client"
)

type EndpointCandidate struct {
	Endpoint   string
	Source     string
	TLSCertDir string
	TLSVerify  bool
}

type EndpointDiagnostic struct {
	Endpoint  string `json:"endpoint"`
	Source    string `json:"source"`
	Reachable bool   `json:"reachable"`
	Error     string `json:"error,omitempty"`
}

type DockerInfo struct {
	Accessible     bool
	Version        string
	APIVersion     string
	OS             string
	ARCH           string
	HostID         string
	Endpoint       string
	EndpointSource string
	Diagnostics    []EndpointDiagnostic
}

type dockerCLIConfig struct {
	CurrentContext string `json:"currentContext"`
}

type dockerContextMeta struct {
	Name      string `json:"Name"`
	Endpoints struct {
		Docker struct {
			Host          string `json:"Host"`
			SkipTLSVerify bool   `json:"SkipTLSVerify"`
		} `json:"docker"`
	} `json:"Endpoints"`
}

// ResolveDockerEndpoints discovers candidate Docker endpoints without modifying daemon security settings.
func ResolveDockerEndpoints() []EndpointCandidate {
	return resolveDockerEndpointsForEnv(runtime.GOOS, os.Getenv, userHomeDir())
}

func userHomeDir() string {
	home, err := os.UserHomeDir()
	if err != nil {
		return ""
	}
	return home
}

func resolveDockerEndpointsForEnv(goos string, getenv func(string) string, homeDir string) []EndpointCandidate {
	var candidates []EndpointCandidate
	seen := make(map[string]struct{})
	add := func(endpoint, source, certDir string, tlsVerify bool) {
		endpoint = strings.TrimSpace(endpoint)
		if endpoint == "" {
			return
		}
		if _, exists := seen[endpoint]; exists {
			return
		}
		seen[endpoint] = struct{}{}
		candidates = append(candidates, EndpointCandidate{
			Endpoint:   endpoint,
			Source:     source,
			TLSCertDir: certDir,
			TLSVerify:  tlsVerify,
		})
	}

	if host := getenv("DOCKER_HOST"); host != "" {
		tlsVerify := getenv("DOCKER_TLS_VERIFY") == "1" || strings.EqualFold(getenv("DOCKER_TLS_VERIFY"), "true")
		add(host, "env:DOCKER_HOST", getenv("DOCKER_CERT_PATH"), tlsVerify)
	}

	if remote := getenv("SOFY_DOCKER_ENDPOINT"); remote != "" {
		certDir := getenv("SOFY_DOCKER_CERT_PATH")
		if certDir == "" {
			certDir = getenv("DOCKER_CERT_PATH")
		}
		add(remote, "env:SOFY_DOCKER_ENDPOINT", certDir, certDir != "")
	}

	if homeDir != "" {
		if ctxEndpoint, ctxName := readActiveDockerContext(homeDir); ctxEndpoint != "" {
			add(ctxEndpoint, "docker_context:"+ctxName, "", false)
		}
	}

	switch goos {
	case "windows":
		add("npipe:////./pipe/dockerDesktopLinuxEngine", "windows_pipe:dockerDesktopLinuxEngine", "", false)
		add("npipe:////./pipe/docker_engine", "windows_pipe:docker_engine", "", false)
	case "darwin":
		add("unix:///var/run/docker.sock", "darwin_socket:default", "", false)
		if homeDir != "" {
			add("unix://"+filepath.ToSlash(filepath.Join(homeDir, ".docker", "run", "docker.sock")), "darwin_socket:docker_desktop_user", "", false)
			add("unix://"+filepath.ToSlash(filepath.Join(homeDir, "Library", "Containers", "com.docker.docker", "Data", "docker.sock")), "darwin_socket:docker_desktop_container", "", false)
		}
	default:
		add("unix:///var/run/docker.sock", "linux_socket:default", "", false)
		add("unix:///run/docker.sock", "linux_socket:run", "", false)
		if uid := os.Getuid(); uid > 0 {
			add(fmt.Sprintf("unix:///run/user/%d/docker.sock", uid), "linux_socket:rootless", "", false)
		}
	}

	return candidates
}

func readActiveDockerContext(homeDir string) (string, string) {
	cfgPath := filepath.Join(homeDir, ".docker", "config.json")
	cfgBytes, err := os.ReadFile(cfgPath)
	if err != nil {
		return "", ""
	}
	var cfg dockerCLIConfig
	if err := json.Unmarshal(cfgBytes, &cfg); err != nil {
		return "", ""
	}
	ctxName := strings.TrimSpace(cfg.CurrentContext)
	if ctxName == "" || ctxName == "default" {
		return "", ""
	}

	sum := sha256.Sum256([]byte(ctxName))
	metaDir := hex.EncodeToString(sum[:])
	metaPath := filepath.Join(homeDir, ".docker", "contexts", "meta", metaDir, "meta.json")
	metaBytes, err := os.ReadFile(metaPath)
	if err != nil {
		return "", ""
	}
	var meta dockerContextMeta
	if err := json.Unmarshal(metaBytes, &meta); err != nil {
		return "", ""
	}
	if meta.Endpoints.Docker.Host == "" {
		return "", ""
	}
	return meta.Endpoints.Docker.Host, ctxName
}

func openClientForCandidate(candidate EndpointCandidate) (*client.Client, error) {
	opts := []client.Opt{
		client.WithHost(candidate.Endpoint),
		client.WithAPIVersionNegotiation(),
	}
	if candidate.TLSVerify && candidate.TLSCertDir != "" {
		opts = append(opts, client.WithTLSClientConfig(
			filepath.Join(candidate.TLSCertDir, "ca.pem"),
			filepath.Join(candidate.TLSCertDir, "cert.pem"),
			filepath.Join(candidate.TLSCertDir, "key.pem"),
		))
	}
	return client.New(opts...)
}

// NewDockerClient resolves and validates the first reachable Docker Engine endpoint.
func NewDockerClient(ctx context.Context) (*client.Client, DockerInfo, error) {
	var info DockerInfo
	candidates := ResolveDockerEndpoints()
	if len(candidates) == 0 {
		return nil, info, fmt.Errorf("no candidate Docker endpoints discovered")
	}

	for _, candidate := range candidates {
		cli, err := openClientForCandidate(candidate)
		if err != nil {
			info.Diagnostics = append(info.Diagnostics, EndpointDiagnostic{
				Endpoint:  candidate.Endpoint,
				Source:    candidate.Source,
				Reachable: false,
				Error:     err.Error(),
			})
			continue
		}

		pingCtx, cancel := context.WithTimeout(ctx, 3*time.Second)
		_, pingErr := cli.Ping(pingCtx, client.PingOptions{})
		cancel()
		if pingErr != nil {
			_ = cli.Close()
			info.Diagnostics = append(info.Diagnostics, EndpointDiagnostic{
				Endpoint:  candidate.Endpoint,
				Source:    candidate.Source,
				Reachable: false,
				Error:     pingErr.Error(),
			})
			continue
		}

		info.Accessible = true
		info.Endpoint = candidate.Endpoint
		info.EndpointSource = candidate.Source
		info.Diagnostics = append(info.Diagnostics, EndpointDiagnostic{
			Endpoint:  candidate.Endpoint,
			Source:    candidate.Source,
			Reachable: true,
		})

		verCtx, verCancel := context.WithTimeout(ctx, 3*time.Second)
		if ver, err := cli.ServerVersion(verCtx, client.ServerVersionOptions{}); err == nil {
			info.Version = ver.Version
			info.APIVersion = ver.APIVersion
			info.OS = ver.Os
			info.ARCH = ver.Arch
		}
		verCancel()

		sysCtx, sysCancel := context.WithTimeout(ctx, 3*time.Second)
		if sysInfo, err := cli.Info(sysCtx, client.InfoOptions{}); err == nil {
			info.HostID = sysInfo.Info.ID
		}
		sysCancel()

		return cli, info, nil
	}

	return nil, info, fmt.Errorf("unable to reach any Docker endpoint (tried %d candidates)", len(info.Diagnostics))
}

func DetectDocker() DockerInfo {
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	cli, info, err := NewDockerClient(ctx)
	if err != nil {
		return info
	}
	_ = cli.Close()
	return info
}
