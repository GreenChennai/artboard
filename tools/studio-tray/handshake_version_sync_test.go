//go:build windows

package main

import (
	"os"
	"path/filepath"
	"regexp"
	"testing"
)

func TestProductVersionMatchesStudioScan(t *testing.T) {
	scanPath := filepath.Join("..", "studio", "studio_scan.py")
	data, err := os.ReadFile(scanPath)
	if err != nil {
		t.Fatalf("read %s: %v", scanPath, err)
	}
	re := regexp.MustCompile(`(?m)^PRODUCT_VERSION\s*=\s*["']([^"']+)["']`)
	m := re.FindSubmatch(data)
	if len(m) < 2 {
		t.Fatalf("PRODUCT_VERSION not found in %s", scanPath)
	}
	got := string(m[1])
	if got != ProductVersion {
		t.Fatalf("version drift: studio_scan.py=%q vs studio-tray handshake.go=%q", got, ProductVersion)
	}
}
