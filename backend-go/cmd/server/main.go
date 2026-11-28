package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/reapertalkative1-create/spam-golang/backend-go/internal/control"
	"github.com/reapertalkative1-create/spam-golang/backend-go/internal/secrets"
	"log/slog"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"runtime/pprof"
	"strconv"
	"strings"
	"syscall"
	"time"
)

func loopback(addr string) bool {
	host, port, err := net.SplitHostPort(addr)
	p, parseErr := strconv.Atoi(port)
	return err == nil && parseErr == nil && p > 0 && p <= 65535 && net.ParseIP(host).IsLoopback()
}
func run(ctx context.Context, ready chan<- struct{}) error {
	addr := flag.String("listen", "127.0.0.1:8788", "loopback address")
	dashboardDir := flag.String("dashboard-dir", "", "optional directory containing built Vite dashboard")
	cpu := flag.String("cpuprofile", "", "local CPU profile file (must not exist)")
	heap := flag.String("heapprofile", "", "local heap profile at shutdown (must not exist)")
	sample := flag.Duration("sample-interval", 0, "resource sample interval on stderr (zero disables)")
	flag.Parse()
	if *sample != 0 && *sample < time.Second {
		return errors.New("sample interval must be at least one second")
	}
	if !loopback(*addr) {
		return errors.New("listen requires a numeric loopback address and port")
	}
	box, err := secrets.Load(os.Getenv("TFCC_SESSION_ENCRYPTION_KEY"), os.Getenv("TFCC_SESSION_ENCRYPTION_KEY_FILE"))
	if err != nil {
		return err
	}
	if os.Getenv("TFCC_ENV") == "production" && (box == nil || len(os.Getenv("TFCC_SECRET_KEY")) < 32 || strings.Contains(os.Getenv("TFCC_ALLOWED_ORIGINS"), "*")) {
		return errors.New("production settings require encryption, a strong secret and explicit origins")
	}
	cfgLogin, err := control.LoginSettings()
	if err != nil {
		return err
	}
	_, listenPort, _ := net.SplitHostPort(*addr)
	mediaDir := os.Getenv("TFCC_MEDIA_DIR")
	if mediaDir != "" && !filepath.IsAbs(mediaDir) {
		mediaDir = ""
	}
	var upstream *url.URL
	if raw := os.Getenv("DEVYN_LEGACY_ORIGIN"); raw != "" {
		u, err := url.Parse(raw)
		if err != nil || u.Scheme != "http" || !loopback(u.Host) || u.User != nil || u.RawQuery != "" || u.Fragment != "" || (u.Path != "" && u.Path != "/") || u.Port() == listenPort {
			return errors.New("invalid local legacy origin")
		}
		upstream = u
	}
	leaseTTL, workerLimit := 60, 30
	for name, setting := range map[string]*int{"TFCC_ACCOUNT_LEASE_TTL_SECONDS": &leaseTTL, "TFCC_WORKER_AUTH_IP_MAX_ATTEMPTS": &workerLimit} {
		if v := os.Getenv(name); v != "" {
			n, err := strconv.Atoi(v)
			if err != nil || n < 1 || n > 10000 {
				return fmt.Errorf("invalid %s", name)
			}
			*setting = n
		}
	}
	grace := 600
	if v := os.Getenv("TFCC_WORKER_CREDENTIAL_GRACE_SECONDS"); v != "" {
		n, e := strconv.Atoi(v)
		if e != nil || n < 0 {
			return errors.New("invalid worker credential grace period")
		}
		grace = n
	}
	heartbeat := 60
	if value := os.Getenv("TFCC_HEARTBEAT_TIMEOUT_SECONDS"); value != "" {
		n, err := strconv.Atoi(value)
		if err != nil || n <= 0 {
			return errors.New("invalid heartbeat timeout")
		}
		heartbeat = n
	}
	idle := 7200
	if value := os.Getenv("TFCC_SESSION_IDLE_SECONDS"); value != "" {
		v, err := strconv.Atoi(value)
		if err != nil || v <= 0 {
			return errors.New("invalid session idle seconds")
		}
		idle = v
	}
	dsn := strings.Replace(os.Getenv("TFCC_DATABASE_URL"), "postgresql+asyncpg://", "postgresql://", 1)
	if dsn == "" {
		return errors.New("TFCC_DATABASE_URL required")
	}
	cfg, err := pgxpool.ParseConfig(dsn)
	if err != nil {
		return errors.New("invalid database configuration")
	}
	cfg.MaxConns = 4
	cfg.MinConns = 0
	cfg.MaxConnIdleTime = 2 * time.Minute
	cfg.ConnConfig.ConnectTimeout = 3 * time.Second
	cfg.ConnConfig.RuntimeParams["timezone"] = "UTC"

	pool, err := pgxpool.NewWithConfig(ctx, cfg)
	if err != nil {
		return errors.New("database pool initialization failed")
	}
	defer pool.Close()
	if *cpu != "" {
		f, err := os.OpenFile(*cpu, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if err != nil {
			return err
		}
		defer f.Close()
		if err = pprof.StartCPUProfile(f); err != nil {
			return err
		}
		defer pprof.StopCPUProfile()
	}
	handler := (control.API{InstallationID: os.Getenv("DEVYN_INSTALLATION_ID"), WorkerGrace: grace, MediaDir: mediaDir, LeaseTTL: leaseTTL, WorkerFailureLimit: workerLimit, Box: box, DB: pool, Origins: strings.Split(os.Getenv("TFCC_ALLOWED_ORIGINS"), ","), HeartbeatSeconds: heartbeat, Login: cfgLogin, IdleSeconds: idle}).Handler(upstream)
	if *dashboardDir != "" {
		root, err := os.OpenRoot(*dashboardDir)
		if err != nil {
			return errors.New("invalid dashboard directory")
		}
		defer root.Close()
		if _, err := root.Stat("index.html"); err != nil {
			return errors.New("dashboard index missing")
		}
		handler = withDashboard(handler, root)
	}
	srv := http.Server{Addr: *addr, Handler: handler, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 2 * time.Minute, IdleTimeout: 60 * time.Second, MaxHeaderBytes: 32768, BaseContext: func(net.Listener) context.Context { return ctx }}
	listener, err := net.Listen("tcp", *addr)
	if err != nil {
		return fmt.Errorf("listen: %w", err)
	}
	done := make(chan error, 1)
	go func() { done <- srv.Serve(listener) }()
	if ready != nil {
		close(ready)
	}
	slog.Info("listening", "address", *addr)
	var samples <-chan time.Time
	if *sample > 0 {
		ticker := time.NewTicker(*sample)
		defer ticker.Stop()
		samples = ticker.C
	}
serve:
	for {
		select {
		case err := <-done:
			return err
		case <-ctx.Done():
			break serve
		case <-samples:
			stats := pool.Stat()
			slog.Info("resource_sample", "goroutines", runtime.NumGoroutine(), "database_connections", stats.TotalConns(), "acquired_connections", stats.AcquiredConns())
		}
	}
	timeout, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := srv.Shutdown(timeout); err != nil {
		_ = srv.Close()
		return err
	}
	if *heap != "" {
		f, err := os.OpenFile(*heap, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if err != nil {
			return err
		}
		defer f.Close()
		return pprof.WriteHeapProfile(f)
	}
	return nil
}
func main() {
	slog.SetDefault(slog.New(slog.NewJSONHandler(os.Stderr, nil)))
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	if err := platformRun(ctx); err != nil {
		slog.Error("server stopped", "reason", err.Error())
		os.Exit(1)
	}
}
