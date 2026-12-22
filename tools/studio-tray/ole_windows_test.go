//go:build windows

package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"sync"
	"syscall"
	"testing"
)

func guidBytes(g GUID) []byte {
	b := make([]byte, 16)
	binary.LittleEndian.PutUint32(b[0:4], g.Data1)
	binary.LittleEndian.PutUint16(b[4:6], g.Data2)
	binary.LittleEndian.PutUint16(b[6:8], g.Data3)
	copy(b[8:16], g.Data4[:])
	return b
}

func allocGUIDMem(t *testing.T, g GUID) uintptr {
	t.Helper()
	p, err := fixedAlloc(16)
	if err != nil {
		t.Fatalf("allocGUIDMem: %v", err)
	}
	writeBytesAt(p, guidBytes(g))
	return p
}

func comVtableSlot(objAddr uintptr, slot int) uintptr {
	vt := uintptr(readU64At(objAddr))
	return uintptr(readU64At(vt + uintptr(slot)*8))
}

func callCOMRaw(fn uintptr, args ...uintptr) uintptr {
	r1, _, _ := syscall.SyscallN(fn, args...)
	return r1
}

func callCOMHR(fn uintptr, args ...uintptr) int32 {
	return int32(uint32(callCOMRaw(fn, args...)))
}

func writeFE(t *testing.T, p uintptr, fe FORMATETC) {
	t.Helper()
	writeFormatEtcAt(p, fe)
}

func TestCOMDataObjectVtableGetDataQueryEnum(t *testing.T) {
	dir := filepath.Join(t.TempDir(), "中文 空格 目录")
	filePath := filepath.Join(dir, "茶会 主视觉 成品 with spaces.png")
	original := writeMinimalPNG(t, filePath, []byte("com-payload-中文-空格-0123456789"))

	dataAddr, err := newDataObject(filePath)
	if err != nil {
		t.Fatalf("newDataObject: %v", err)
	}
	initialVtbl := readU64At(dataAddr)
	if initialVtbl == 0 || uintptr(initialVtbl) != dataObjVtblAddr {
		t.Fatalf("data object vtable = 0x%x want 0x%x", initialVtbl, dataObjVtblAddr)
	}
	freed := false
	defer func() {
		if !freed {
			comRelease(dataAddr)
		}
	}()

	qi := comVtableSlot(dataAddr, 0)
	addRef := comVtableSlot(dataAddr, 1)
	release := comVtableSlot(dataAddr, 2)
	getData := comVtableSlot(dataAddr, 3)
	getDataHere := comVtableSlot(dataAddr, 4)
	queryGetData := comVtableSlot(dataAddr, 5)
	getCanonical := comVtableSlot(dataAddr, 6)
	setData := comVtableSlot(dataAddr, 7)
	enumFE := comVtableSlot(dataAddr, 8)
	dAdvise := comVtableSlot(dataAddr, 9)

	for _, fn := range []uintptr{qi, addRef, release, getData, queryGetData, enumFE} {
		if fn == 0 {
			t.Fatal("vtable slot is null")
		}
	}

	// --- QueryInterface + refcounting ---
	iidObjMem := allocGUIDMem(t, iidIDataObject)
	defer fixedFree(iidObjMem)
	iidUnkMem := allocGUIDMem(t, iidIUnknown)
	defer fixedFree(iidUnkMem)
	iidSrcMem := allocGUIDMem(t, iidIDropSource)
	defer fixedFree(iidSrcMem)
	ppvMem, _ := fixedAlloc(8)
	defer fixedFree(ppvMem)

	if hr := callCOMHR(qi, dataAddr, iidObjMem, ppvMem); hr != hrWant(S_OK) {
		t.Fatalf("QI IDataObject hr=0x%08X", uint32(hr))
	}
	if got := uintptr(readU64At(ppvMem)); got != dataAddr {
		t.Fatalf("QI ppv=0x%x want 0x%x", got, dataAddr)
	}
	if n := callCOMRaw(release, dataAddr); n != 1 {
		t.Fatalf("release after QI = %d want 1", n)
	}
	if hr := callCOMHR(qi, dataAddr, iidUnkMem, ppvMem); hr != hrWant(S_OK) {
		t.Fatalf("QI IUnknown hr=0x%08X", uint32(hr))
	}
	if n := callCOMRaw(release, dataAddr); n != 1 {
		t.Fatalf("release after IUnknown QI = %d want 1", n)
	}
	writeU64At(ppvMem, 0xDEADBEEF)
	if hr := callCOMHR(qi, dataAddr, iidSrcMem, ppvMem); hr != hrWant(E_NOINTERFACE) {
		t.Fatalf("QI IDropSource hr=0x%08X want E_NOINTERFACE", uint32(hr))
	}
	if readU64At(ppvMem) != 0 {
		t.Fatalf("failed QI must null ppv")
	}
	if hr := callCOMHR(qi, dataAddr, iidObjMem, 0); hr != hrWant(E_INVALIDARG) {
		t.Fatalf("QI null ppv hr=0x%08X", uint32(hr))
	}

	// --- QueryGetData ---
	feMem, _ := fixedAlloc(32)
	defer fixedFree(feMem)
	validFE := FORMATETC{CfFormat: CF_HDROP, DwAspect: DVASPECT_CONTENT, Lindex: -1, Tymed: TYMED_HGLOBAL}
	writeFE(t, feMem, validFE)
	if hr := callCOMHR(queryGetData, dataAddr, feMem); hr != hrWant(S_OK) {
		t.Fatalf("QueryGetData valid hr=0x%08X", uint32(hr))
	}
	lindex0 := validFE
	lindex0.Lindex = 0
	writeFE(t, feMem, lindex0)
	if hr := callCOMHR(queryGetData, dataAddr, feMem); hr != hrWant(S_OK) {
		t.Fatalf("QueryGetData lindex 0 hr=0x%08X", uint32(hr))
	}
	badLindex := validFE
	badLindex.Lindex = 1
	writeFE(t, feMem, badLindex)
	if hr := callCOMHR(queryGetData, dataAddr, feMem); hr != hrWant(DV_E_FORMATETC) {
		t.Fatalf("QueryGetData bad lindex hr=0x%08X", uint32(hr))
	}
	badCf := validFE
	badCf.CfFormat = CF_UNICODETEXT
	writeFE(t, feMem, badCf)
	if hr := callCOMHR(queryGetData, dataAddr, feMem); hr != hrWant(DV_E_FORMATETC) {
		t.Fatalf("QueryGetData bad cf hr=0x%08X", uint32(hr))
	}
	badAspect := validFE
	badAspect.DwAspect = 2
	writeFE(t, feMem, badAspect)
	if hr := callCOMHR(queryGetData, dataAddr, feMem); hr != hrWant(DV_E_FORMATETC) {
		t.Fatalf("QueryGetData bad aspect hr=0x%08X", uint32(hr))
	}
	badTymed := validFE
	badTymed.Tymed = 0
	writeFE(t, feMem, badTymed)
	if hr := callCOMHR(queryGetData, dataAddr, feMem); hr != hrWant(DV_E_FORMATETC) {
		t.Fatalf("QueryGetData bad tymed hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(queryGetData, dataAddr, 0); hr != hrWant(E_INVALIDARG) {
		t.Fatalf("QueryGetData null hr=0x%08X", uint32(hr))
	}

	// --- GetCanonicalFormatEtc ---
	outFEMem, _ := fixedAlloc(32)
	defer fixedFree(outFEMem)
	withPtd := validFE
	withPtd.Ptd = 0x1234
	writeFE(t, feMem, withPtd)
	if hr := callCOMHR(getCanonical, dataAddr, feMem, outFEMem); hr != hrWant(DATA_S_SAMEFORMATETC) {
		t.Fatalf("GetCanonical hr=0x%08X", uint32(hr))
	}
	outFE, _ := readFormatEtcAt(outFEMem)
	if outFE.CfFormat != CF_HDROP || outFE.Ptd != 0 || outFE.Lindex != -1 || outFE.Tymed != TYMED_HGLOBAL {
		t.Fatalf("canonical out FE = %+v", outFE)
	}
	if hr := callCOMHR(getCanonical, dataAddr, feMem, 0); hr != hrWant(E_INVALIDARG) {
		t.Fatalf("GetCanonical null out hr=0x%08X", uint32(hr))
	}

	// --- unimplemented methods ---
	if hr := callCOMHR(getDataHere, dataAddr, feMem, 0); hr != hrWant(E_NOTIMPL) {
		t.Fatalf("GetDataHere hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(setData, dataAddr, feMem, 0, 1); hr != hrWant(E_NOTIMPL) {
		t.Fatalf("SetData hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(dAdvise, dataAddr, feMem, 0, 0, 0); hr != hrWant(OLE_E_ADVISENOTSUPPORTED) {
		t.Fatalf("DAdvise hr=0x%08X", uint32(hr))
	}

	// --- GetData: real HGLOBAL CF_HDROP + path + bytes restoration ---
	writeFE(t, feMem, validFE)
	smMem, _ := fixedAlloc(24)
	defer fixedFree(smMem)
	if hr := callCOMHR(getData, dataAddr, feMem, smMem); hr != hrWant(S_OK) {
		t.Fatalf("GetData hr=0x%08X", uint32(hr))
	}
	sm, ok := readStgMediumAt(smMem)
	if !ok || sm.Tymed != TYMED_HGLOBAL || sm.HGlobal == 0 || sm.PUnkForRelease != 0 {
		t.Fatalf("STGMEDIUM = %+v ok=%v", sm, ok)
	}
	paths, perr := parseHDropGlobal(sm.HGlobal)
	if perr != nil || len(paths) != 1 || paths[0] != filePath {
		t.Fatalf("GetData parsed paths = %q err=%v want %q", paths, perr, filePath)
	}
	shellPaths, qerr := queryHDropViaShell(sm.HGlobal)
	if qerr != nil || len(shellPaths) != 1 || shellPaths[0] != filePath {
		t.Fatalf("DragQueryFileW paths = %q err=%v", shellPaths, qerr)
	}
	// Raw byte inspection of the locked HGLOBAL.
	size := int(globalSize(sm.HGlobal))
	if size <= dropfilesHeaderSize {
		t.Fatalf("HGLOBAL size = %d", size)
	}
	ptr, lerr := lockHGlobal(sm.HGlobal)
	if lerr != nil {
		t.Fatalf("GlobalLock GetData hglobal: %v", lerr)
	}
	raw := readBytesAt(ptr, size)
	unlockHGlobal(sm.HGlobal)
	if binary.LittleEndian.Uint32(raw[0:4]) != dropfilesHeaderSize || binary.LittleEndian.Uint32(raw[16:20]) != 1 {
		t.Fatalf("DROPFILES header invalid: pFiles=%d fWide=%d", binary.LittleEndian.Uint32(raw[0:4]), binary.LittleEndian.Uint32(raw[16:20]))
	}
	rawPaths, rerr := parseHDROPFiles(raw)
	if rerr != nil || len(rawPaths) != 1 || rawPaths[0] != filePath {
		t.Fatalf("raw DROPFILES parse = %q err=%v", rawPaths, rerr)
	}
	restored := readFileBytes(t, rawPaths[0])
	if !bytes.Equal(restored, original) {
		t.Fatalf("restored file bytes mismatch: got %d bytes want %d", len(restored), len(original))
	}
	procGlobalFree.Call(sm.HGlobal) // simulate ReleaseStgMedium

	if hr := callCOMHR(getData, dataAddr, feMem, 0); hr != hrWant(E_INVALIDARG) {
		t.Fatalf("GetData null medium hr=0x%08X", uint32(hr))
	}
	badFeMem, _ := fixedAlloc(32)
	defer fixedFree(badFeMem)
	writeFE(t, badFeMem, badCf)
	otherSm, _ := fixedAlloc(24)
	defer fixedFree(otherSm)
	if hr := callCOMHR(getData, dataAddr, badFeMem, otherSm); hr != hrWant(DV_E_FORMATETC) {
		t.Fatalf("GetData bad format hr=0x%08X", uint32(hr))
	}

	// --- IEnumFORMATETC ---
	ppenum := fixedAllocPage(t, 8)
	defer fixedFree(ppenum)
	if hr := callCOMHR(enumFE, dataAddr, 2, ppenum); hr != hrWant(E_NOTIMPL) {
		t.Fatalf("EnumFormatEtc DATADIR_SET hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(enumFE, dataAddr, 0, 0); hr != hrWant(E_INVALIDARG) {
		t.Fatalf("EnumFormatEtc null ppenum hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(enumFE, dataAddr, DATADIR_GET, ppenum); hr != hrWant(S_OK) {
		t.Fatalf("EnumFormatEtc GET hr=0x%08X", uint32(hr))
	}
	enumAddr := uintptr(readU64At(ppenum))
	if enumAddr == 0 || comLookup(enumAddr) == nil {
		t.Fatalf("enum object missing: 0x%x", enumAddr)
	}
	enumQI := comVtableSlot(enumAddr, 0)
	enumAddRef := comVtableSlot(enumAddr, 1)
	enumRelease := comVtableSlot(enumAddr, 2)
	enumNext := comVtableSlot(enumAddr, 3)
	enumSkip := comVtableSlot(enumAddr, 4)
	enumReset := comVtableSlot(enumAddr, 5)
	enumClone := comVtableSlot(enumAddr, 6)

	iidEnumMem := allocGUIDMem(t, iidIEnumFORMATETC)
	defer fixedFree(iidEnumMem)
	if hr := callCOMHR(enumQI, enumAddr, iidEnumMem, ppvMem); hr != hrWant(S_OK) || uintptr(readU64At(ppvMem)) != enumAddr {
		t.Fatalf("enum QI hr=0x%08X ppv=0x%x", uint32(hr), readU64At(ppvMem))
	}
	if n := callCOMRaw(enumRelease, enumAddr); n != 1 {
		t.Fatalf("enum release after QI = %d want 1", n)
	}
	if hr := callCOMHR(enumQI, enumAddr, iidObjMem, ppvMem); hr != hrWant(E_NOINTERFACE) {
		t.Fatalf("enum QI IDataObject hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(enumClone, enumAddr, ppenum); hr != hrWant(E_NOTIMPL) {
		t.Fatalf("enum clone hr=0x%08X", uint32(hr))
	}

	rgelt := fixedAllocPage(t, 64)
	defer fixedFree(rgelt)
	fetchedMem := fixedAllocPage(t, 4)
	defer fixedFree(fetchedMem)
	if hr := callCOMHR(enumNext, enumAddr, 1, rgelt, fetchedMem); hr != hrWant(S_OK) {
		t.Fatalf("enum Next hr=0x%08X", uint32(hr))
	}
	if got := readU32At(fetchedMem); got != 1 {
		t.Fatalf("enum Next fetched=%d want 1", got)
	}
	feOut, _ := readFormatEtcAt(rgelt)
	if feOut.CfFormat != CF_HDROP || feOut.DwAspect != DVASPECT_CONTENT || feOut.Lindex != -1 || feOut.Tymed != TYMED_HGLOBAL || feOut.Ptd != 0 {
		t.Fatalf("enum FORMATETC = %+v", feOut)
	}
	if hr := callCOMHR(enumNext, enumAddr, 1, rgelt, fetchedMem); hr != hrWant(S_FALSE) {
		t.Fatalf("enum Next exhausted hr=0x%08X", uint32(hr))
	}
	if got := readU32At(fetchedMem); got != 0 {
		t.Fatalf("enum exhausted fetched=%d want 0", got)
	}
	if hr := callCOMHR(enumReset, enumAddr); hr != hrWant(S_OK) {
		t.Fatalf("enum Reset hr=0x%08X", uint32(hr))
	}
	writeU32At(fetchedMem, 99)
	if hr := callCOMHR(enumNext, enumAddr, 2, rgelt, fetchedMem); hr != hrWant(S_FALSE) {
		t.Fatalf("enum Next celt=2 hr=0x%08X", uint32(hr))
	}
	if got := readU32At(fetchedMem); got != 1 {
		t.Fatalf("enum Next celt=2 fetched=%d want 1", got)
	}
	if hr := callCOMHR(enumReset, enumAddr); hr != hrWant(S_OK) {
		t.Fatalf("enum reset2 hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(enumSkip, enumAddr, 1); hr != hrWant(S_OK) {
		t.Fatalf("enum Skip 1 hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(enumNext, enumAddr, 1, rgelt, fetchedMem); hr != hrWant(S_FALSE) {
		t.Fatalf("enum Next after Skip hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(enumSkip, enumAddr, 1); hr != hrWant(S_FALSE) {
		t.Fatalf("enum Skip beyond end hr=0x%08X", uint32(hr))
	}
	if n := callCOMRaw(enumAddRef, enumAddr); n != 2 {
		t.Fatalf("enum AddRef count = %d want 2", n)
	}
	if n := callCOMRaw(enumAddRef, enumAddr); n != 3 {
		t.Fatalf("enum AddRef count = %d want 3", n)
	}
	_ = enumReset
	_ = enumSkip
	if n := callCOMRaw(enumRelease, enumAddr); n != 2 {
		t.Fatalf("enum release count = %d want 2", n)
	}
	if n := callCOMRaw(enumRelease, enumAddr); n != 1 {
		t.Fatalf("enum release count = %d want 1", n)
	}
	if n := callCOMRaw(enumRelease, enumAddr); n != 0 {
		t.Fatalf("enum final release count = %d want 0", n)
	}
	if comLookup(enumAddr) != nil {
		t.Fatal("enum object still in registry after final release")
	}

	// --- final release of data object ---
	if n := callCOMRaw(release, dataAddr); n != 0 {
		t.Fatalf("data object final release = %d want 0", n)
	}
	freed = true
	if comLookup(dataAddr) != nil {
		t.Fatal("data object still in registry after release")
	}
	if readU64At(dataAddr) != initialVtbl {
		t.Fatal("vtable changed unexpectedly")
	}
}

func fixedAllocPage(t *testing.T, n uintptr) uintptr {
	t.Helper()
	p, err := fixedAlloc(n)
	if err != nil {
		t.Fatalf("fixedAlloc(%d): %v", n, err)
	}
	return p
}

func TestCOMDataObjectGCStressAndConcurrency(t *testing.T) {
	filePath := filepath.Join(t.TempDir(), "GC 压测 文件 with space.png")
	writeMinimalPNG(t, filePath, []byte("gc-stress"))
	dataAddr, err := newDataObject(filePath)
	if err != nil {
		t.Fatalf("newDataObject: %v", err)
	}
	initialVtbl := readU64At(dataAddr)
	initialGetData := comVtableSlot(dataAddr, 3)
	addRef := comVtableSlot(dataAddr, 1)
	release := comVtableSlot(dataAddr, 2)
	queryGetData := comVtableSlot(dataAddr, 5)
	getData := comVtableSlot(dataAddr, 3)
	enumFE := comVtableSlot(dataAddr, 8)

	feMem := fixedAllocPage(t, 32)
	defer fixedFree(feMem)
	writeFE(t, feMem, FORMATETC{CfFormat: CF_HDROP, DwAspect: DVASPECT_CONTENT, Lindex: -1, Tymed: TYMED_HGLOBAL})
	smMem := fixedAllocPage(t, 24)
	defer fixedFree(smMem)

	for i := 0; i < 250; i++ {
		if hr := callCOMHR(queryGetData, dataAddr, feMem); hr != hrWant(S_OK) {
			t.Fatalf("iteration %d QueryGetData hr=0x%08X", i, uint32(hr))
		}
		if hr := callCOMHR(getData, dataAddr, feMem, smMem); hr != hrWant(S_OK) {
			t.Fatalf("iteration %d GetData hr=0x%08X", i, uint32(hr))
		}
		sm, _ := readStgMediumAt(smMem)
		paths, perr := parseHDropGlobal(sm.HGlobal)
		if perr != nil || len(paths) != 1 || paths[0] != filePath {
			t.Fatalf("iteration %d paths=%q err=%v", i, paths, perr)
		}
		procGlobalFree.Call(sm.HGlobal)

		// Repeated AddRef/Release interleaved with GC.
		for j := 0; j < 3; j++ {
			if n := callCOMRaw(addRef, dataAddr); n == 0 {
				t.Fatalf("iteration %d AddRef returned 0", i)
			}
		}
		runtime.GC()
		runtime.Gosched()
		for j := 0; j < 3; j++ {
			if n := callCOMRaw(release, dataAddr); n == 0 {
				t.Fatalf("iteration %d Release dropped to 0 too early", i)
			}
		}
		if readU64At(dataAddr) != initialVtbl || comVtableSlot(dataAddr, 3) != initialGetData {
			t.Fatalf("iteration %d vtable corrupted after GC", i)
		}
	}

	// Concurrent callbacks from multiple goroutines with GC pressure.
	var wg sync.WaitGroup
	errCh := make(chan string, 16)
	for g := 0; g < 8; g++ {
		wg.Add(1)
		go func(id int) {
			defer wg.Done()
			smLocal, aerr := fixedAlloc(24)
			if aerr != nil {
				errCh <- fmt.Sprintf("g%d alloc: %v", id, aerr)
				return
			}
			defer fixedFree(smLocal)
			for i := 0; i < 60; i++ {
				if callCOMRaw(addRef, dataAddr) == 0 {
					errCh <- fmt.Sprintf("g%d i%d AddRef returned 0", id, i)
					return
				}
				if hr := callCOMHR(queryGetData, dataAddr, feMem); hr != hrWant(S_OK) {
					errCh <- fmt.Sprintf("g%d i%d QueryGetData hr=0x%08X", id, i, uint32(hr))
					return
				}
				if hr := callCOMHR(getData, dataAddr, feMem, smLocal); hr != hrWant(S_OK) {
					errCh <- fmt.Sprintf("g%d i%d GetData hr=0x%08X", id, i, uint32(hr))
					return
				}
				sm, _ := readStgMediumAt(smLocal)
				if sm.HGlobal != 0 {
					procGlobalFree.Call(sm.HGlobal)
				}
				if i%10 == 0 {
					runtime.GC()
				}
				callCOMRaw(release, dataAddr)
			}
		}(g)
	}
	wg.Wait()
	close(errCh)
	for msg := range errCh {
		t.Fatal(msg)
	}

	// Repeated create/release + EnumFormatEtc lifecycle with GC.
	for i := 0; i < 120; i++ {
		addr, err := newDataObject(filePath)
		if err != nil {
			t.Fatalf("loop data object %d: %v", i, err)
		}
		if hr := callCOMHR(comVtableSlot(addr, 5), addr, feMem); hr != hrWant(S_OK) {
			t.Fatalf("loop QGD %d hr=0x%08X", i, uint32(hr))
		}
		ppenum := fixedAllocPage(t, 8)
		if hr := callCOMHR(enumFE, addr, DATADIR_GET, ppenum); hr != hrWant(S_OK) {
			t.Fatalf("loop enum %d hr=0x%08X", i, uint32(hr))
		}
		enumAddr := uintptr(readU64At(ppenum))
		fixedFree(ppenum)
		enumRelease := comVtableSlot(enumAddr, 2)
		enumAddRef := comVtableSlot(enumAddr, 1)
		enumNext := comVtableSlot(enumAddr, 3)
		rg := fixedAllocPage(t, 32)
		fetched := fixedAllocPage(t, 4)
		if hr := callCOMHR(enumNext, enumAddr, 1, rg, fetched); hr != hrWant(S_OK) {
			t.Fatalf("loop enum Next %d hr=0x%08X", i, uint32(hr))
		}
		fixedFree(rg)
		fixedFree(fetched)
		callCOMRaw(enumAddRef, enumAddr)
		callCOMRaw(enumRelease, enumAddr)
		callCOMRaw(enumRelease, enumAddr)
		callCOMRaw(release, addr)
		if i%15 == 0 {
			runtime.GC()
		}
	}
	runtime.GC()

	if hr := callCOMHR(queryGetData, dataAddr, feMem); hr != hrWant(S_OK) {
		t.Fatalf("data object unusable after stress: hr=0x%08X", uint32(hr))
	}
	if n := callCOMRaw(release, dataAddr); n != 0 {
		t.Fatalf("final release after stress = %d want 0", n)
	}
	if comLookup(dataAddr) != nil {
		t.Fatal("data object leaked in registry")
	}
}

func TestCOMDropSourceVtableAndGCStress(t *testing.T) {
	srcAddr, err := newDropSource()
	if err != nil {
		t.Fatalf("newDropSource: %v", err)
	}
	qi := comVtableSlot(srcAddr, 0)
	release := comVtableSlot(srcAddr, 2)
	addRef := comVtableSlot(srcAddr, 1)
	qcd := comVtableSlot(srcAddr, 3)
	feedback := comVtableSlot(srcAddr, 4)

	iidSrcMem := allocGUIDMem(t, iidIDropSource)
	defer fixedFree(iidSrcMem)
	iidObjMem := allocGUIDMem(t, iidIDataObject)
	defer fixedFree(iidObjMem)
	ppv := fixedAllocPage(t, 8)
	defer fixedFree(ppv)
	if hr := callCOMHR(qi, srcAddr, iidSrcMem, ppv); hr != hrWant(S_OK) || uintptr(readU64At(ppv)) != srcAddr {
		t.Fatalf("drop source QI hr=0x%08X ppv=0x%x", uint32(hr), readU64At(ppv))
	}
	if n := callCOMRaw(release, srcAddr); n != 1 {
		t.Fatalf("drop source release after QI = %d", n)
	}
	if hr := callCOMHR(qi, srcAddr, iidObjMem, ppv); hr != hrWant(E_NOINTERFACE) {
		t.Fatalf("drop source QI IDataObject hr=0x%08X", uint32(hr))
	}
	if hr := callCOMHR(qcd, srcAddr, 1, MK_LBUTTON); hr != hrWant(DRAGDROP_S_CANCEL) {
		t.Fatalf("escape hr=0x%08X want DRAGDROP_S_CANCEL", uint32(hr))
	}
	if hr := callCOMHR(qcd, srcAddr, 0, 0); hr != hrWant(DRAGDROP_S_DROP) {
		t.Fatalf("buttons released hr=0x%08X want DRAGDROP_S_DROP", uint32(hr))
	}
	if hr := callCOMHR(qcd, srcAddr, 0, MK_LBUTTON); hr != hrWant(S_OK) {
		t.Fatalf("button held hr=0x%08X want S_OK", uint32(hr))
	}
	if hr := callCOMHR(feedback, srcAddr, DROPEFFECT_COPY); hr != hrWant(DRAGDROP_S_USEDEFAULTCURSORS) {
		t.Fatalf("GiveFeedback hr=0x%08X", uint32(hr))
	}
	for i := 0; i < 200; i++ {
		callCOMRaw(addRef, srcAddr)
		if i%20 == 0 {
			runtime.GC()
		}
		if hr := callCOMHR(qcd, srcAddr, 0, MK_LBUTTON); hr != hrWant(S_OK) {
			t.Fatalf("stress qcd %d hr=0x%08X", i, uint32(hr))
		}
		callCOMRaw(release, srcAddr)
	}
	if uintptr(readU64At(srcAddr)) != dropSrcVtblAddr {
		t.Fatal("drop source vtable corrupted after GC stress")
	}
	if n := callCOMRaw(release, srcAddr); n != 0 {
		t.Fatalf("drop source final release = %d want 0", n)
	}
	if comLookup(srcAddr) != nil {
		t.Fatal("drop source leaked")
	}
}

func TestCOMGetDataRejectsUnknownObject(t *testing.T) {
	// Callbacks must not crash on stale/unknown pointers (return E_UNEXPECTED).
	feMem := fixedAllocPage(t, 32)
	defer fixedFree(feMem)
	writeFE(t, feMem, FORMATETC{CfFormat: CF_HDROP, DwAspect: DVASPECT_CONTENT, Lindex: -1, Tymed: TYMED_HGLOBAL})
	smMem := fixedAllocPage(t, 24)
	defer fixedFree(smMem)
	if hr := callCOMHR(doGetDataCallback(), 0x12345678, feMem, smMem); hr != hrWant(E_UNEXPECTED) {
		t.Fatalf("unknown object GetData hr=0x%08X want E_UNEXPECTED", uint32(hr))
	}
	if hr := callCOMHR(doQueryGetDataCallback(), 0x12345678, feMem); hr != hrWant(E_UNEXPECTED) {
		t.Fatalf("unknown object QueryGetData hr=0x%08X want E_UNEXPECTED", uint32(hr))
	}
	_ = os.Getpid
}

func doGetDataCallback() uintptr      { return syscall.NewCallback(doGetData) }
func doQueryGetDataCallback() uintptr { return syscall.NewCallback(doQueryGetData) }

func hrWant(v uint32) int32 {
	return int32(v)
}

// TestIsolatedDropTargetAcceptsCFHDROP models an isolated drop-target consumer
// (a separate COM client) that accepts our IDataObject through the standard
// vtable contract: QueryGetData -> GetData -> decode DROPFILES -> read bytes.
func TestIsolatedDropTargetAcceptsCFHDROP(t *testing.T) {
	dir := filepath.Join(t.TempDir(), "隔离 拖放 目标 测试")
	filePath := filepath.Join(dir, "茶会 票面 最终 版 with spaces.png")
	original := writeMinimalPNG(t, filePath, []byte("isolated-drop-target-payload-中文-空格"))

	dataAddr, err := newDataObject(filePath)
	if err != nil {
		t.Fatalf("newDataObject: %v", err)
	}
	defer comRelease(dataAddr)

	feMem := fixedAllocPage(t, 32)
	defer fixedFree(feMem)
	writeFE(t, feMem, FORMATETC{CfFormat: CF_HDROP, DwAspect: DVASPECT_CONTENT, Lindex: -1, Tymed: TYMED_HGLOBAL})
	targetAllowEffect := uint32(DROPEFFECT_NONE)
	if hr := callCOMHR(comVtableSlot(dataAddr, 5), dataAddr, feMem); hr == hrWant(S_OK) {
		targetAllowEffect = DROPEFFECT_COPY
	}
	if targetAllowEffect != DROPEFFECT_COPY {
		t.Fatalf("drop target did not accept CF_HDROP, effect=0x%X", targetAllowEffect)
	}
	smMem := fixedAllocPage(t, 24)
	defer fixedFree(smMem)
	if hr := callCOMHR(comVtableSlot(dataAddr, 3), dataAddr, feMem, smMem); hr != hrWant(S_OK) {
		t.Fatalf("drop target GetData hr=0x%08X", uint32(hr))
	}
	sm, ok := readStgMediumAt(smMem)
	if !ok || sm.Tymed != TYMED_HGLOBAL || sm.HGlobal == 0 {
		t.Fatalf("drop target STGMEDIUM = %+v", sm)
	}
	paths, perr := parseHDropGlobal(sm.HGlobal)
	if perr != nil || len(paths) != 1 || paths[0] != filePath {
		t.Fatalf("drop target paths = %q err=%v", paths, perr)
	}
	gotBytes := readFileBytes(t, paths[0])
	if !bytes.Equal(gotBytes, original) {
		t.Fatalf("drop target bytes mismatch: got %d want %d", len(gotBytes), len(original))
	}
	procGlobalFree.Call(sm.HGlobal)

	out := classifyDragResult(hrWant(DRAGDROP_S_DROP), targetAllowEffect)
	if out.Status != statusDropAccepted || out.EffectName != "COPY" {
		t.Fatalf("outcome = %+v", out)
	}
}
