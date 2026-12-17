package detector

import (
	"os"
	"runtime"
)

type OSinfo struct {
	OS               string
	ARCH             string
	LogicalCPUS      int
	PID              int
	Hostname         string
	WorkingDirectory string
}

func DetectOS() OSinfo {
	var info OSinfo
	info.OS = runtime.GOOS
	info.ARCH = runtime.GOARCH
	info.LogicalCPUS = runtime.NumCPU()
	info.PID = os.Getpid()
	workingDirectory, err := os.Getwd()
	if err != nil {
		info.WorkingDirectory = "error"
	} else {
		info.WorkingDirectory = workingDirectory
	}
	hostname, err := os.Hostname()
	if err != nil {
		info.Hostname = "error"
	} else {
		info.Hostname = hostname
	}
	return info
}
