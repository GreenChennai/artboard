//go:build windows

package main

import (
	"encoding/binary"
	"fmt"
	"os/exec"
	"runtime"
	"strconv"
	"syscall"
	"unsafe"
)

const (
	processSetQuota   = 0x0100
	processTerminate  = 0x0001
	processQueryLimit = 0x1000
)

func createKillOnCloseJob() (uintptr, error) {
	job, _, err := procCreateJobObjectW.Call(0, 0)
	if job == 0 {
		return 0, win32Err("CreateJobObjectW", err)
	}
	info := make([]byte, 144)
	// JOBOBJECT_EXTENDED_LIMIT_INFORMATION.BasicLimitInformation.LimitFlags
	// sits at offset 16 on amd64.
	binary.LittleEndian.PutUint32(info[16:20], JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE)
	var pin runtime.Pinner
	pin.Pin(&info[0])
	ok, _, setErr := procSetInfoJobObject.Call(
		job,
		JOB_OBJECT_EXTENDED_LIMIT_INFO,
		uintptr(unsafe.Pointer(&info[0])),
		uintptr(len(info)),
	)
	pin.Unpin()
	runtime.KeepAlive(info)
	if ok == 0 {
		procCloseHandle.Call(job)
		return 0, win32Err("SetInformationJobObject", setErr)
	}
	return job, nil
}

func assignProcessToJob(job uintptr, pid int) error {
	if job == 0 || pid <= 0 {
		return win32ErrCode("AssignProcessToJobObject", 87)
	}
	h, _, err := procOpenProcess.Call(processSetQuota|processTerminate, 0, uintptr(pid))
	if h == 0 {
		return win32Err("OpenProcess", err)
	}
	defer procCloseHandle.Call(h)
	ok, _, aerr := procAssignProcessToJob.Call(job, h)
	if ok == 0 {
		return win32Err("AssignProcessToJobObject", aerr)
	}
	return nil
}

func terminateJob(job uintptr, exitCode uint32) error {
	if job == 0 {
		return win32ErrCode("TerminateJobObject", 6)
	}
	ok, _, err := procTerminateJobObject.Call(job, uintptr(exitCode))
	if ok == 0 {
		return win32Err("TerminateJobObject", err)
	}
	return nil
}

func killProcessTreeFallback(pid int) error {
	if pid <= 0 {
		return nil
	}
	cmd := exec.Command("taskkill", "/T", "/F", "/PID", strconv.Itoa(pid))
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: CREATE_NO_WINDOW}
	return cmd.Run()
}

func processAlive(pid int) bool {
	if pid <= 0 {
		return false
	}
	h, _, _ := procOpenProcess.Call(processQueryLimit, 0, uintptr(pid))
	if h == 0 {
		return false
	}
	defer procCloseHandle.Call(h)
	code := new(uint32)
	ok, _, _ := procGetExitCodeProcess.Call(h, uintptr(unsafe.Pointer(code)))
	runtime.KeepAlive(code)
	return ok != 0 && *code == STILL_ACTIVE
}

// tryConsoleCtrlBreak sends CTRL_BREAK_EVENT to a hidden child process group.
// It only attempts the AttachConsole dance when the current process has no
// console (the normal GUI tray case), so it never detaches a developer shell
// or test runner console.
func tryConsoleCtrlBreak(pid int) (bool, string) {
	if pid <= 0 {
		return false, "invalid_pid"
	}
	gw, _, _ := procGetConsoleWindow.Call()
	if gw != 0 {
		return false, "console_already_attached"
	}
	// Ensure no stale console is attached.
	procFreeConsole.Call()
	r, _, aerr := procAttachConsole.Call(uintptr(pid))
	if r == 0 {
		code := errnoCode(aerr)
		if code == 0 {
			code = lastErrorCode()
		}
		return false, fmt.Sprintf("AttachConsole failed (win32_error=%d)", code)
	}
	procSetCtrlHandler.Call(0, 1) // ignore ctrl events in this process
	// Send CTRL_BREAK_EVENT to the child's process group (created with
	// CREATE_NEW_PROCESS_GROUP). The child exits promptly; the tray waits for
	// it before ever considering TerminateJobObject.
	ev, _, eerr := procGenerateCtrlEvent.Call(CTRL_BREAK_EVENT, uintptr(pid))
	if ev == 0 {
		code := errnoCode(eerr)
		if code == 0 {
			code = lastErrorCode()
		}
		procSetCtrlHandler.Call(0, 0)
		procFreeConsole.Call()
		return false, fmt.Sprintf("GenerateConsoleCtrlEvent failed (win32_error=%d)", code)
	}
	procSetCtrlHandler.Call(0, 0)
	procFreeConsole.Call()
	return true, "console_ctrl_break_sent"
}

func acquireSingleInstanceMutex(name string) (uintptr, bool, error) {
	p, err := newPinnedUTF16(name)
	if err != nil {
		return 0, false, err
	}
	h, _, callErr := procCreateMutexW.Call(0, 0, p.raw())
	p.release()
	if h == 0 {
		return 0, false, win32Err("CreateMutexW", callErr)
	}
	if errnoCode(callErr) == ERROR_ALREADY_EXISTS {
		return h, true, nil
	}
	return h, false, nil
}

func closeHandle(h uintptr) {
	if h != 0 {
		procCloseHandle.Call(h)
	}
}
