package detector

type EnvironmentReport struct {
	OS           OSinfo
	Docker       DockerInfo
	Capabilities Capabilities
	Permissions  Permissions
	Kubernetes   KubernetesInfo
}

func DetectEnvironment() EnvironmentReport {
	osInfo := DetectOS()
	dockerInfo := DetectDocker()
	return EnvironmentReport{
		OS:           osInfo,
		Docker:       dockerInfo,
		Capabilities: DetectCapabilities(dockerInfo.Accessible),
		Permissions:  DetectPermissions(dockerInfo),
		Kubernetes:   DetectKubernetes(),
	}
}
