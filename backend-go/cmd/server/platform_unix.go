//go:build !windows

package main

import "context"

func platformRun(ctx context.Context) error { return run(ctx, nil) }
