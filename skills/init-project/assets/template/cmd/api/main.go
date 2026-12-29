// neo-service entrypoint. main loads the config, initialises the global logger and
// hands over to Run. The wiring is in this package, the routing in
// internal/delivery/http/router and the config loader in config.
package main

import (
	"context"
	"os/signal"
	"syscall"

	"example.com/neo/service/config"
	"gitlab.awesome-poc-th.com/libero-engineering/core/common-lib.git/v2/logger"
)

func main() {
	cfg := config.MustLoad()
	logger.InitLogger(cfg.LoggerConfig)
	defer logger.Sync()
	defer logger.Info("server.terminated")

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	if err := Run(ctx, cfg); err != nil {
		logger.Fatal("service.exited", logger.Err(err, logger.CategoryConfiguration))
	}
}
