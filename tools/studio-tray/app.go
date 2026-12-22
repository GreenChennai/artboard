//go:build windows

package main

import (
	"context"
	"fmt"
	"net"
	"net/http"
	"sync"
	"time"
)

type AppState struct {
	mu                  sync.Mutex
	repoRoot            string
	workspaceRoot       string
	trayPort            int
	requestedStudioPort int
	buildID             string
	expected            ExpectedIdentity
	validator           *IdentityValidator
	receipts            *ReceiptStore
	studio              *StudioManager
	current             *ValidatedFile

	// UI-owned fields (mostly touched on the UI thread, guarded for readers)
	trayHwnd      uintptr
	miniHwnd      uintptr
	dragCardHwnd  uintptr
	uiScale       float64
	fontTitle     uintptr
	fontBody      uintptr
	fontSmall     uintptr
	thumbImage    uintptr
	thumbPath     string
	thumbW        int
	thumbH        int
	gdiplusToken  uintptr
	trayIconAdded bool

	activationCount int
	startedAt       time.Time
	recentErrors    []string
	shutdownOnce    sync.Once
	shutdownRes     ShutdownResult
	shutdownCh      chan struct{}
	server          *http.Server
	listener        net.Listener
	mutexHandle     uintptr
}

var app = &AppState{
	receipts:   newReceiptStore(),
	shutdownCh: make(chan struct{}),
	startedAt:  time.Now(),
	uiScale:    1.0,
}

func (a *AppState) addError(scope, code, message string) {
	a.mu.Lock()
	defer a.mu.Unlock()
	entry := fmt.Sprintf("%s %s: %s: %s", time.Now().UTC().Format(time.RFC3339), scope, code, message)
	a.recentErrors = append(a.recentErrors, entry)
	if len(a.recentErrors) > 20 {
		a.recentErrors = a.recentErrors[len(a.recentErrors)-20:]
	}
}

func (a *AppState) recentErrorsCopy() []string {
	a.mu.Lock()
	defer a.mu.Unlock()
	return append([]string(nil), a.recentErrors...)
}

func (a *AppState) getCurrent() *ValidatedFile {
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.current == nil {
		return nil
	}
	c := *a.current
	if a.current.Identity.Revision != nil {
		v := *a.current.Identity.Revision
		c.Identity.Revision = &v
	}
	return &c
}

func (a *AppState) setCurrent(v *ValidatedFile) {
	a.mu.Lock()
	defer a.mu.Unlock()
	if v == nil {
		a.current = nil
		return
	}
	c := *v
	if v.Identity.Revision != nil {
		rv := *v.Identity.Revision
		c.Identity.Revision = &rv
	}
	a.current = &c
}

func (a *AppState) bumpActivation() int {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.activationCount++
	return a.activationCount
}

func (a *AppState) activationSnapshot() int {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.activationCount
}

// Shutdown stops only a tray-owned Studio child (borrowed instances are left
// untouched) and is idempotent; concurrent callers wait for the same result.
func (a *AppState) Shutdown() ShutdownResult {
	a.shutdownOnce.Do(func() {
		var res ShutdownResult
		if a.studio != nil {
			res = a.studio.StopOwned(context.Background())
		} else {
			res = ShutdownResult{Owned: false, BorrowedKept: false}
		}
		a.mu.Lock()
		a.shutdownRes = res
		a.mu.Unlock()
		close(a.shutdownCh)
	})
	<-a.shutdownCh
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.shutdownRes
}

func (a *AppState) ShutdownResult() (ShutdownResult, bool) {
	select {
	case <-a.shutdownCh:
		a.mu.Lock()
		defer a.mu.Unlock()
		return a.shutdownRes, true
	default:
		return ShutdownResult{}, false
	}
}
