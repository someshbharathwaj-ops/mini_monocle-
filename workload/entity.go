package workload

type EndPoint struct {
	IP       string
	Port     uint16
	Protocol string
	Network  string
}

type WorkLoad struct {
	ID         string
	Name       string
	Runtime    string
	Image      string
	State      string
	Command    string
	Technology string
	Labels     map[string]string
	Endpoints  []EndPoint
}
