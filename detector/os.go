package detector

import (
	"fmt"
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
	Working_Directory, err := os.Getwd()
	if err != nil {
		info.WorkingDirectory = "error"
	} else {
		info.WorkingDirectory = Working_Directory
	}
	hostname, err := os.Hostname()
	if err != nil {
		info.Hostname = "error"
	} else {
		info.Hostname = hostname
	}
	return info
}

func printer(info OSinfo) {

	fmt.Println("OS       :", info.OS)
	fmt.Println("ARCH     :", info.ARCH)
	fmt.Println("LOGIC    :", info.LogicalCPUS)
	fmt.Println("PID      :", info.PID)
	fmt.Println("HOSTNAME :", info.Hostname)
	fmt.Println("WORKDIR :", info.WorkingDirectory)

}

func main() {
	printer(DetectOS())
}
