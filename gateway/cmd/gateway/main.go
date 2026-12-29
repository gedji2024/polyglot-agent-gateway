// Command gateway routes questions to agent workers over gRPC and serves what
// it recorded over GraphQL. Settings are environment variables, see
// internal/config.
package main

import (
	"context"
	"errors"
	"expvar"
	"fmt"
	"log/slog"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
	"golang.org/x/sync/errgroup"
	"google.golang.org/grpc"
	"google.golang.org/grpc/backoff"
	"google.golang.org/grpc/credentials/insecure"
	"google.golang.org/grpc/health"
	healthpb "google.golang.org/grpc/health/grpc_health_v1"
	"google.golang.org/grpc/reflection"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agent"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/config"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/gateway"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/graph"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/rpc"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/store"
)

const (
	probeInterval = 5 * time.Second
	// shutdownGrace is how long calls in progress may continue after a signal.
	shutdownGrace = 20 * time.Second
)

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	if err := run(ctx); err != nil {
		slog.Error("gateway stopped", "error", err)
		os.Exit(1)
	}
}

// run holds everything main would do, so that errors return normally and the
// deferred calls are executed.
func run(ctx context.Context) error {
	cfg, err := config.Load(os.Getenv)
	if err != nil {
		return fmt.Errorf("configuration: %w", err)
	}

	pool, err := pgxpool.New(ctx, cfg.DatabaseURL)
	if err != nil {
		return fmt.Errorf("database: %w", err)
	}
	defer pool.Close()
	if err := pool.Ping(ctx); err != nil {
		return fmt.Errorf("database: %w", err)
	}

	agents := make([]*agent.Agent, 0, len(cfg.Agents))
	for _, a := range cfg.Agents {
		conn, err := dial(a.Addr)
		if err != nil {
			return fmt.Errorf("agent %q: %w", a.ID, err)
		}
		defer conn.Close()
		agents = append(agents, agent.New(a.ID, conn, cfg.AgentSlots, cfg.AgentQueue))
	}
	registry := agent.NewRegistry(agents, cfg.AutoAgents)
	db := store.New(pool)

	grpcServer := grpc.NewServer(grpc.StreamInterceptor(rpc.Interceptor))
	pb.RegisterGatewayServer(grpcServer, rpc.NewServer(gateway.New(registry, db, cfg.MaxCallTime), registry))
	healthServer := health.NewServer()
	healthpb.RegisterHealthServer(grpcServer, healthServer)
	reflection.Register(grpcServer) // lets grpcurl explore the API

	mux := http.NewServeMux()
	mux.Handle("POST /graphql", graph.NewHandler(db))
	mux.Handle("GET /debug/vars", expvar.Handler())
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		if err := pool.Ping(r.Context()); err != nil {
			http.Error(w, "database unreachable", http.StatusServiceUnavailable)
		}
	})
	httpServer := &http.Server{Addr: cfg.HTTPAddr, Handler: mux, ReadHeaderTimeout: 5 * time.Second}

	listener, err := net.Listen("tcp", cfg.GRPCAddr)
	if err != nil {
		return err
	}
	slog.Info("gateway listening", "grpc", cfg.GRPCAddr, "http", cfg.HTTPAddr, "agents", len(agents))

	// The first of these to fail cancels ctx, which stops the others.
	group, ctx := errgroup.WithContext(ctx)
	group.Go(func() error { return grpcServer.Serve(listener) })
	group.Go(func() error {
		if err := httpServer.ListenAndServe(); !errors.Is(err, http.ErrServerClosed) {
			return err
		}
		return nil
	})
	group.Go(func() error {
		registry.Watch(ctx, probeInterval)
		return nil
	})
	group.Go(func() error {
		<-ctx.Done()
		slog.Info("shutting down")
		healthServer.Shutdown()
		stopGRPC(grpcServer, shutdownGrace)
		closeCtx, cancel := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
		defer cancel()
		return httpServer.Shutdown(closeCtx)
	})
	return group.Wait()
}

// dial connects lazily: a worker may start after the gateway. The network
// between them is assumed to be private, so there is no TLS.
func dial(addr string) (*grpc.ClientConn, error) {
	retry := backoff.DefaultConfig
	retry.MaxDelay = probeInterval // find a restarted worker quickly
	return grpc.NewClient(addr,
		grpc.WithTransportCredentials(insecure.NewCredentials()),
		grpc.WithConnectParams(grpc.ConnectParams{Backoff: retry, MinConnectTimeout: 2 * time.Second}))
}

// stopGRPC lets calls in progress finish, then cuts them when grace has passed.
func stopGRPC(server *grpc.Server, grace time.Duration) {
	timer := time.AfterFunc(grace, server.Stop)
	defer timer.Stop()
	server.GracefulStop()
}
