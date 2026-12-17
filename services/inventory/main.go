package main

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"

	"mini-monocle/inventory/pb"

	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/health"
	healthpb "google.golang.org/grpc/health/grpc_health_v1"
	"google.golang.org/grpc/reflection"
	"google.golang.org/grpc/status"
)

type stockItem struct {
	ProductID string
	Name      string
	Available int32
}

type inventoryServer struct {
	pb.UnimplementedInventoryServiceServer
	mu         sync.RWMutex
	items      map[string]*stockItem
	rpcCounter atomic.Int64
	obsProfile string
}

func newInventoryServer(obsProfile string) *inventoryServer {
	return &inventoryServer{
		obsProfile: obsProfile,
		items: map[string]*stockItem{
			"prod-laptop":   {ProductID: "prod-laptop", Name: "Laptop", Available: 25},
			"prod-keyboard": {ProductID: "prod-keyboard", Name: "Keyboard", Available: 80},
			"prod-mouse":    {ProductID: "prod-mouse", Name: "Mouse", Available: 120},
			"prod-monitor":  {ProductID: "prod-monitor", Name: "Monitor", Available: 40},
			"prod-headset":  {ProductID: "prod-headset", Name: "Headset", Available: 55},
		},
	}
}

func (s *inventoryServer) logEvent(msg string) {
	if s.obsProfile == "infra" || s.obsProfile == "full" {
		payload, _ := json.Marshal(map[string]string{
			"timestamp": time.Now().UTC().Format(time.RFC3339),
			"level":     "INFO",
			"service":   "inventory-service",
			"message":   msg,
		})
		log.Println(string(payload))
	} else {
		log.Printf("[inventory-service] %s", msg)
	}
}

func (s *inventoryServer) CheckStock(_ context.Context, req *pb.StockRequest) (*pb.StockResponse, error) {
	s.rpcCounter.Add(1)
	s.mu.RLock()
	defer s.mu.RUnlock()

	item, ok := s.items[req.GetProductId()]
	if !ok {
		return nil, status.Errorf(codes.NotFound, "unknown product_id: %s", req.GetProductId())
	}
	return &pb.StockResponse{
		ProductId: item.ProductID,
		Name:      item.Name,
		Available: item.Available,
		InStock:   item.Available > 0,
	}, nil
}

func (s *inventoryServer) ReserveStock(_ context.Context, req *pb.ReserveRequest) (*pb.ReserveResponse, error) {
	s.rpcCounter.Add(1)
	if req.GetQuantity() <= 0 {
		return nil, status.Error(codes.InvalidArgument, "quantity must be positive")
	}

	s.mu.Lock()
	defer s.mu.Unlock()

	item, ok := s.items[req.GetProductId()]
	if !ok {
		return nil, status.Errorf(codes.NotFound, "unknown product_id: %s", req.GetProductId())
	}
	if item.Available < req.GetQuantity() {
		return &pb.ReserveResponse{
			Success:   false,
			ProductId: item.ProductID,
			Remaining: item.Available,
			Message:   "insufficient stock",
		}, nil
	}
	item.Available -= req.GetQuantity()
	s.logEvent(fmt.Sprintf("reserved %d of %s for order %s (remaining=%d)", req.GetQuantity(), item.ProductID, req.GetOrderId(), item.Available))
	return &pb.ReserveResponse{
		Success:   true,
		ProductId: item.ProductID,
		Remaining: item.Available,
		Message:   "reserved",
	}, nil
}

func (s *inventoryServer) ReleaseStock(_ context.Context, req *pb.ReserveRequest) (*pb.ReserveResponse, error) {
	s.rpcCounter.Add(1)
	if req.GetQuantity() <= 0 {
		return nil, status.Error(codes.InvalidArgument, "quantity must be positive")
	}

	s.mu.Lock()
	defer s.mu.Unlock()

	item, ok := s.items[req.GetProductId()]
	if !ok {
		return nil, status.Errorf(codes.NotFound, "unknown product_id: %s", req.GetProductId())
	}
	item.Available += req.GetQuantity()
	return &pb.ReserveResponse{
		Success:   true,
		ProductId: item.ProductID,
		Remaining: item.Available,
		Message:   "released",
	}, nil
}

func (s *inventoryServer) ListInventory(_ context.Context, _ *pb.Empty) (*pb.InventoryList, error) {
	s.rpcCounter.Add(1)
	s.mu.RLock()
	defer s.mu.RUnlock()

	list := make([]*pb.StockResponse, 0, len(s.items))
	for _, item := range s.items {
		list = append(list, &pb.StockResponse{
			ProductId: item.ProductID,
			Name:      item.Name,
			Available: item.Available,
			InStock:   item.Available > 0,
		})
	}
	return &pb.InventoryList{Items: list}, nil
}

func getEnv(key, fallback string) string {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" {
		return v
	}
	return fallback
}

func main() {
	log.SetFlags(0)
	grpcPort := getEnv("GRPC_PORT", "50051")
	httpPort := getEnv("HTTP_PORT", "8003")
	obsProfile := strings.ToLower(getEnv("OBSERVABILITY_PROFILE", "uninstrumented"))

	srv := newInventoryServer(obsProfile)

	lis, err := net.Listen("tcp", ":"+grpcPort)
	if err != nil {
		log.Fatalf("failed to listen on gRPC port %s: %v", grpcPort, err)
	}

	grpcServer := grpc.NewServer()
	pb.RegisterInventoryServiceServer(grpcServer, srv)

	healthSrv := health.NewServer()
	healthSrv.SetServingStatus("", healthpb.HealthCheckResponse_SERVING)
	healthSrv.SetServingStatus("inventory.InventoryService", healthpb.HealthCheckResponse_SERVING)
	healthpb.RegisterHealthServer(grpcServer, healthSrv)
	reflection.Register(grpcServer)

	mux := http.NewServeMux()
	mux.HandleFunc("/health", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"service":   "inventory-service",
			"runtime":   "go",
			"protocol":  "grpc",
			"grpc_port": grpcPort,
			"status":    "healthy",
		})
	})
	if obsProfile == "infra" || obsProfile == "full" {
		mux.HandleFunc("/metrics", func(w http.ResponseWriter, _ *http.Request) {
			w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
			fmt.Fprintf(w, "inventory_grpc_requests_total{service=\"inventory-service\"} %d\n", srv.rpcCounter.Load())
		})
	}

	httpServer := &http.Server{
		Addr:              ":" + httpPort,
		Handler:           mux,
		ReadHeaderTimeout: 5 * time.Second,
	}

	go func() {
		srv.logEvent(fmt.Sprintf("gRPC listening on :%s", grpcPort))
		if err := grpcServer.Serve(lis); err != nil {
			log.Fatalf("gRPC serve error: %v", err)
		}
	}()

	go func() {
		srv.logEvent(fmt.Sprintf("HTTP health listening on :%s", httpPort))
		if err := httpServer.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("HTTP serve error: %v", err)
		}
	}()

	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, syscall.SIGINT, syscall.SIGTERM)
	<-sigCh

	srv.logEvent("graceful shutdown initiated")
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = httpServer.Shutdown(ctx)
	grpcServer.GracefulStop()
}
