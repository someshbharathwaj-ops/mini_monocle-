FROM golang:1.22-bookworm AS builder

RUN apt-get update && apt-get install -y --no-install-recommends protobuf-compiler && \
    rm -rf /var/lib/apt/lists/* && \
    go install google.golang.org/protobuf/cmd/protoc-gen-go@v1.35.1 && \
    go install google.golang.org/grpc/cmd/protoc-gen-go-grpc@v1.5.1

WORKDIR /src

COPY proto ./proto
COPY services/inventory/go.mod ./
RUN mkdir -p pb && \
    protoc -I proto \
      --go_out=pb --go_opt=paths=source_relative \
      --go-grpc_out=pb --go-grpc_opt=paths=source_relative \
      proto/inventory.proto

COPY services/inventory/main.go ./
RUN go mod tidy && CGO_ENABLED=0 GOOS=linux go build -o /inventory-service .

FROM alpine:3.20

RUN adduser -D -H appuser
USER appuser

COPY --from=builder /inventory-service /usr/local/bin/inventory-service

EXPOSE 50051 8003
CMD ["inventory-service"]
