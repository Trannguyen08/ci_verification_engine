package main

import (
	"os"

	"github.com/verigate/ci-verification-engine/cli/internal/cli"
)

func main() {
	os.Exit(cli.Run(os.Args[1:], os.Stdout, os.Stderr))
}
