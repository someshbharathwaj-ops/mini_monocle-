package listener

import "context"

type Event struct {
	Source    string
	Action    string
	SubjectID string
}

type Listener interface {
	Name() string
	Watch(ctx context.Context) (<-chan Event, <-chan error)
}
