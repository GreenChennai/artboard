//go:build windows

package main

import (
	"fmt"
	"sync"
	"time"
)

type ReceiptEvent struct {
	Seq        int    `json:"seq"`
	Time       string `json:"time"`
	Status     string `json:"status"`
	Detail     string `json:"detail,omitempty"`
	ErrorCode  string `json:"error_code,omitempty"`
	Win32Error uint32 `json:"win32_error,omitempty"`
}

type ClipboardReceipt struct {
	Requested  bool     `json:"requested"`
	Status     string   `json:"status"`
	OK         bool     `json:"ok"`
	Verified   bool     `json:"verified"`
	Paths      []string `json:"paths,omitempty"`
	Win32Error uint32   `json:"win32_error,omitempty"`
	ErrorCode  string   `json:"error_code,omitempty"`
	Error      string   `json:"error,omitempty"`
}

type DragReceipt struct {
	Attempted   bool   `json:"attempted"`
	Status      string `json:"status"`
	HRESULT     int32  `json:"hresult,omitempty"`
	HRESULTText string `json:"hresult_text,omitempty"`
	Effect      uint32 `json:"effect,omitempty"`
	EffectName  string `json:"effect_name,omitempty"`
	ErrorCode   string `json:"error_code,omitempty"`
	Error       string `json:"error,omitempty"`
	Win32Error  uint32 `json:"win32_error,omitempty"`
}

type Receipt struct {
	ReceiptID   string           `json:"receipt_id"`
	CreatedAt   string           `json:"created_at"`
	UpdatedAt   string           `json:"updated_at"`
	OK          bool             `json:"ok"`
	Status      string           `json:"status"`
	Identity    FileIdentity     `json:"identity"`
	File        *FileSnapshot    `json:"file,omitempty"`
	Title       string           `json:"title,omitempty"`
	WindowShown bool             `json:"window_shown"`
	Clipboard   ClipboardReceipt `json:"clipboard"`
	Drag        DragReceipt      `json:"drag"`
	Events      []ReceiptEvent   `json:"events"`
	ErrorCode   string           `json:"error_code,omitempty"`
	Error       string           `json:"error,omitempty"`
	Win32Error  uint32           `json:"win32_error,omitempty"`
}

type ReceiptStore struct {
	mu      sync.Mutex
	counter int
	current *Receipt
}

func newReceiptStore() *ReceiptStore {
	return &ReceiptStore{}
}

func nowRFC3339Nano() string {
	return time.Now().UTC().Format(time.RFC3339Nano)
}

func (r *Receipt) clone() *Receipt {
	if r == nil {
		return nil
	}
	c := *r
	if r.File != nil {
		f := *r.File
		c.File = &f
	}
	if r.Identity.Revision != nil {
		v := *r.Identity.Revision
		c.Identity.Revision = &v
	}
	c.Events = append([]ReceiptEvent(nil), r.Events...)
	c.Clipboard.Paths = append([]string(nil), r.Clipboard.Paths...)
	return &c
}

func (r *Receipt) appendEvent(status, detail, code string, winCode uint32) {
	seq := 1
	if len(r.Events) > 0 {
		seq = r.Events[len(r.Events)-1].Seq + 1
	}
	r.Events = append(r.Events, ReceiptEvent{
		Seq:        seq,
		Time:       nowRFC3339Nano(),
		Status:     status,
		Detail:     detail,
		ErrorCode:  code,
		Win32Error: winCode,
	})
}

func (r *Receipt) recomputeOK() {
	ok := r.Status != statusFailed && r.Status != statusDropCancelled
	if r.Clipboard.Requested && !r.Clipboard.OK {
		ok = false
	}
	if !r.WindowShown && r.Status == statusFailed {
		ok = false
	}
	r.OK = ok
}

func (s *ReceiptStore) Begin(identity FileIdentity, file *FileSnapshot, title string) *Receipt {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.current != nil {
		r := s.current
		if r.Status != statusFailed && r.Status != statusDropCancelled && r.Status != statusDropAccepted && r.Status != statusClipboardCopied && r.Status != statusWindowShown {
			r.Status = statusFailed
			r.OK = false
			r.ErrorCode = "SUPERSEDED"
			r.Error = "superseded by a newer delivery request"
			r.UpdatedAt = nowRFC3339Nano()
			r.appendEvent(statusFailed, "superseded by newer request", "SUPERSEDED", 0)
		}
	}
	s.counter++
	ts := nowRFC3339Nano()
	id := fmt.Sprintf("rcpt_%d_%d", time.Now().UnixNano(), s.counter)
	r := &Receipt{
		ReceiptID: id,
		CreatedAt: ts,
		UpdatedAt: ts,
		OK:        true,
		Status:    statusPending,
		Identity:  identity,
		File:      file,
		Title:     title,
		Clipboard: ClipboardReceipt{Requested: false, Status: "not_requested"},
		Drag:      DragReceipt{Attempted: false, Status: statusPending},
		Events:    []ReceiptEvent{},
	}
	s.current = r
	return r.clone()
}

func (s *ReceiptStore) mutate(fn func(r *Receipt)) *Receipt {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.current == nil {
		return nil
	}
	fn(s.current)
	s.current.UpdatedAt = nowRFC3339Nano()
	s.current.recomputeOK()
	return s.current.clone()
}

func (s *ReceiptStore) Current() *Receipt {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.current.clone()
}

func (s *ReceiptStore) RecordWindowShown(shown bool, detail string) *Receipt {
	return s.mutate(func(r *Receipt) {
		r.WindowShown = shown
		r.UpdatedAt = nowRFC3339Nano()
		if shown {
			r.appendEvent(statusWindowShown, detail, "", 0)
			if r.Status == statusPending || r.Status == statusValidated {
				r.Status = statusWindowShown
			}
		} else {
			r.appendEvent(statusFailed, detail, "WINDOW_SHOW_FAILED", 0)
			if r.ErrorCode == "" {
				r.ErrorCode = "WINDOW_SHOW_FAILED"
				r.Error = detail
			}
			r.Status = statusFailed
		}
	})
}

func (s *ReceiptStore) RecordClipboard(res clipboardCopyResult) *Receipt {
	return s.mutate(func(r *Receipt) {
		if res.OK {
			r.Clipboard = ClipboardReceipt{
				Requested: true,
				Status:    statusClipboardCopied,
				OK:        true,
				Verified:  res.Verified,
				Paths:     append([]string(nil), res.Paths...),
			}
			r.appendEvent(statusClipboardCopied, "CF_HDROP written and read-back verified", "", 0)
			if r.WindowShown {
				r.Status = statusClipboardCopied
			}
		} else {
			code := res.ErrorCode
			if code == "" {
				code = "CLIPBOARD_FAILED"
			}
			r.Clipboard = ClipboardReceipt{
				Requested:  true,
				Status:     statusFailed,
				OK:         false,
				Verified:   false,
				Paths:      append([]string(nil), res.Paths...),
				Win32Error: res.Win32Error,
				ErrorCode:  code,
				Error:      res.Error,
			}
			r.appendEvent(statusFailed, res.Error, code, res.Win32Error)
			if r.ErrorCode == "" {
				r.ErrorCode = code
				r.Error = res.Error
				r.Win32Error = res.Win32Error
			}
			r.Status = statusFailed
		}
	})
}

func (s *ReceiptStore) RecordClipboardSkipped() *Receipt {
	return s.mutate(func(r *Receipt) {
		r.Clipboard = ClipboardReceipt{Requested: false, Status: "skipped"}
		if r.Status == statusPending {
			r.Status = statusWindowShown
		}
	})
}

func (s *ReceiptStore) RecordFailure(code, message string, winCode uint32) *Receipt {
	return s.mutate(func(r *Receipt) {
		r.appendEvent(statusFailed, message, code, winCode)
		r.Status = statusFailed
		r.ErrorCode = code
		r.Error = message
		r.Win32Error = winCode
	})
}

func (s *ReceiptStore) RecordDrag(out dragOutcome) *Receipt {
	return s.mutate(func(r *Receipt) {
		r.Drag = DragReceipt{
			Attempted:   true,
			Status:      out.Status,
			HRESULT:     out.HRESULT,
			HRESULTText: out.HRESULTText,
			Effect:      out.Effect,
			EffectName:  out.EffectName,
		}
		if out.Status == statusFailed {
			r.Drag.ErrorCode = out.ErrorCode
			r.Drag.Error = out.Error
			r.Drag.Win32Error = out.Win32Error
			r.appendEvent(statusFailed, out.Error, out.ErrorCode, out.Win32Error)
			if r.ErrorCode == "" {
				r.ErrorCode = out.ErrorCode
				r.Error = out.Error
				r.Win32Error = out.Win32Error
			}
		} else if out.Status == statusDropCancelled {
			r.Drag.ErrorCode = out.ErrorCode
			r.Drag.Error = out.Error
			r.appendEvent(statusDropCancelled, out.Error, out.ErrorCode, 0)
		} else {
			r.appendEvent(statusDropAccepted, "DoDragDrop accepted (effect="+out.EffectName+")", "", 0)
		}
		r.Status = out.Status
	})
}

func (s *ReceiptStore) RecordDragPreflightFailure(code, message string, winCode uint32) *Receipt {
	return s.mutate(func(r *Receipt) {
		r.Drag = DragReceipt{
			Attempted:  false,
			Status:     statusFailed,
			ErrorCode:  code,
			Error:      message,
			Win32Error: winCode,
		}
		r.appendEvent(statusFailed, message, code, winCode)
		r.Status = statusFailed
		r.ErrorCode = code
		r.Error = message
		r.Win32Error = winCode
	})
}

func (s *ReceiptStore) RecordDragWin32Failure(code, message string, winCode uint32) *Receipt {
	return s.mutate(func(r *Receipt) {
		r.Drag = DragReceipt{
			Attempted:  true,
			Status:     statusFailed,
			ErrorCode:  code,
			Error:      message,
			Win32Error: winCode,
		}
		r.appendEvent(statusFailed, message, code, winCode)
		r.Status = statusFailed
		r.ErrorCode = code
		r.Error = message
		r.Win32Error = winCode
	})
}

// RecordRejected records a failed validation attempt so /receipt truthfully
// reflects rejections even when no file was ever accepted.
func (s *ReceiptStore) RecordRejected(identity FileIdentity, code, message string, winCode uint32) *Receipt {
	return s.mutate(func(r *Receipt) {
		r.Identity = identity
		r.appendEvent(statusFailed, message, code, winCode)
		r.Status = statusFailed
		r.ErrorCode = code
		r.Error = message
		r.Win32Error = winCode
		r.OK = false
	})
}
