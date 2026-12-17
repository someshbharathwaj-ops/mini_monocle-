package detector

import "os"

type KubernetesInfo struct {
	Detected       bool
	InCluster      bool
	KubeconfigPath string
}

// DetectKubernetes probes passive Kubernetes indicators (full K8s discovery belongs to a later phase).
func DetectKubernetes() KubernetesInfo {
	kubeconfig := os.Getenv("KUBECONFIG")
	inCluster := os.Getenv("KUBERNETES_SERVICE_HOST") != "" && os.Getenv("KUBERNETES_SERVICE_PORT") != ""
	return KubernetesInfo{
		Detected:       inCluster || kubeconfig != "",
		InCluster:      inCluster,
		KubeconfigPath: kubeconfig,
	}
}
