package cli

import (
	"fmt"
	"io"
)

// Version is the base CLI version (overridable via -ldflags at build time).
var Version = "0.1.0"

// Run executes the VeriGate CLI base skeleton.
func Run(args []string, stdout, stderr io.Writer) int {
	if len(args) == 0 || args[0] == "-h" || args[0] == "--help" || args[0] == "help" {
		fmt.Fprintln(stdout, "VeriGate — CI Verification, Test Impact & Flaky Control CLI")
		fmt.Fprintln(stdout, "")
		fmt.Fprintln(stdout, "Usage:")
		fmt.Fprintln(stdout, "  verigate <command>")
		fmt.Fprintln(stdout, "")
		fmt.Fprintln(stdout, "Available Commands:")
		fmt.Fprintln(stdout, "  version     Show the VeriGate CLI version")
		return 0
	}

	switch args[0] {
	case "version", "--version", "-v":
		fmt.Fprintf(stdout, "verigate %s\n", Version)
		return 0
	default:
		fmt.Fprintf(stderr, "unknown command: %s\n", args[0])
		return 1
	}
}
