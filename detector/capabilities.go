package detector

import (
	"os"
	"runtime"
)

type Capabilities struct {
	ProcFSReadable          bool
	DockerSocketOrPipeReady bool
	ContainerdSocketPresent bool
	KubernetesEnvPresent    bool
}

func DetectCapabilities(dockerAccessible bool) Capabilities {
	caps := Capabilities{
		DockerSocketOrPipeReady: dockerAccessible,
		KubernetesEnvPresent:    os.Getenv("KUBERNETES_SERVICE_HOST") != "",
	}
	if runtime.GOOS == "linux" {
		if _, err := os.Stat("/proc/1/stat"); err == nil {
			caps.ProcFSReadable = true
		}
		if _, err := os.Stat("/run/containerd/containerd.sock"); err == nil {
			caps.ContainerdSocketPresent = true
		}
	}
	return caps
}
