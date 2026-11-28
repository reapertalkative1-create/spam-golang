//go:build windows

package main

import (
	"context"
	"golang.org/x/sys/windows/svc"
)

type service struct {
	ctx context.Context
	err error
}

func (s *service) Execute(_ []string, changes <-chan svc.ChangeRequest, status chan<- svc.Status) (bool, uint32) {
	current := svc.Status{State: svc.StartPending, WaitHint: 15000}
	status <- current
	ctx, cancel := context.WithCancel(s.ctx)
	defer cancel()
	done := make(chan error, 1)
	ready := make(chan struct{})
	go func(ch chan<- struct{}) { done <- run(ctx, ch) }(ready)
	for {
		select {
		case <-ready:
			ready = nil
			if current.State == svc.StartPending {
				current = svc.Status{State: svc.Running, Accepts: svc.AcceptStop | svc.AcceptShutdown}
				status <- current
			}
		case err := <-done:
			s.err = err
			if err != nil {
				return false, 1
			}
			return false, 0
		case req := <-changes:
			switch req.Cmd {
			case svc.Interrogate:
				status <- current
			case svc.Stop, svc.Shutdown:
				current = svc.Status{State: svc.StopPending, WaitHint: 15000}
				status <- current
				cancel()
			}
		}
	}
}
func platformRun(ctx context.Context) error {
	managed, err := svc.IsWindowsService()
	if err != nil {
		return err
	}
	if !managed {
		return run(ctx, nil)
	}
	s := &service{ctx: ctx}
	if err := svc.Run("DEVYNGO", s); err != nil {
		return err
	}
	return s.err
}
