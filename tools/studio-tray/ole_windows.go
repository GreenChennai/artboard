//go:build windows

package main

import (
	"encoding/binary"
	"fmt"
	"runtime"
	"strings"
	"sync"
	"syscall"
	"unsafe"
)

// COM objects (IDataObject / IDropSource / IEnumFORMATETC) are backed by
// non-moving Win32 fixed memory (GlobalAlloc GMEM_FIXED). Only the vtable
// pointer lives in that memory; Go-side state is looked up by the numeric
// address in comRegistry. Foreign memory (FORMATETC, STGMEDIUM, GUIDs, out
// pointers) is read/written exclusively via RtlMoveMemory helpers.

type comKind int

const (
	comKindDataObject comKind = iota
	comKindDropSource
	comKindEnumFormatEtc
)

type comObject struct {
	addr      uintptr
	kind      comKind
	refs      int32
	path      string
	enumIndex int32
}

var comRegistry = struct {
	mu      sync.Mutex
	objects map[uintptr]*comObject
}{objects: make(map[uintptr]*comObject)}

var (
	dataObjVtbl [12]uintptr
	dropSrcVtbl [5]uintptr
	enumVtbl    [7]uintptr

	dataObjVtblAddr uintptr
	dropSrcVtblAddr uintptr
	enumVtblAddr    uintptr
)

func init() {
	dataObjVtbl[0] = syscall.NewCallback(doQueryInterface)
	dataObjVtbl[1] = syscall.NewCallback(doAddRef)
	dataObjVtbl[2] = syscall.NewCallback(doRelease)
	dataObjVtbl[3] = syscall.NewCallback(doGetData)
	dataObjVtbl[4] = syscall.NewCallback(doGetDataHere)
	dataObjVtbl[5] = syscall.NewCallback(doQueryGetData)
	dataObjVtbl[6] = syscall.NewCallback(doGetCanonicalFormatEtc)
	dataObjVtbl[7] = syscall.NewCallback(doSetData)
	dataObjVtbl[8] = syscall.NewCallback(doEnumFormatEtc)
	dataObjVtbl[9] = syscall.NewCallback(doDAdvise)
	dataObjVtbl[10] = syscall.NewCallback(doDUnadvise)
	dataObjVtbl[11] = syscall.NewCallback(doEnumDAdvise)
	dataObjVtblAddr = uintptr(unsafe.Pointer(&dataObjVtbl[0]))

	dropSrcVtbl[0] = syscall.NewCallback(dsQueryInterface)
	dropSrcVtbl[1] = syscall.NewCallback(dsAddRef)
	dropSrcVtbl[2] = syscall.NewCallback(dsRelease)
	dropSrcVtbl[3] = syscall.NewCallback(dsQueryContinueDrag)
	dropSrcVtbl[4] = syscall.NewCallback(dsGiveFeedback)
	dropSrcVtblAddr = uintptr(unsafe.Pointer(&dropSrcVtbl[0]))

	enumVtbl[0] = syscall.NewCallback(enumQueryInterface)
	enumVtbl[1] = syscall.NewCallback(enumAddRef)
	enumVtbl[2] = syscall.NewCallback(enumRelease)
	enumVtbl[3] = syscall.NewCallback(enumNext)
	enumVtbl[4] = syscall.NewCallback(enumSkip)
	enumVtbl[5] = syscall.NewCallback(enumReset)
	enumVtbl[6] = syscall.NewCallback(enumClone)
	enumVtblAddr = uintptr(unsafe.Pointer(&enumVtbl[0]))
}

func readGUIDAt(addr uintptr) (GUID, bool) {
	if addr == 0 {
		return GUID{}, false
	}
	b := readBytesAt(addr, 16)
	if len(b) != 16 {
		return GUID{}, false
	}
	var g GUID
	g.Data1 = binary.LittleEndian.Uint32(b[0:4])
	g.Data2 = binary.LittleEndian.Uint16(b[4:6])
	g.Data3 = binary.LittleEndian.Uint16(b[6:8])
	copy(g.Data4[:], b[8:16])
	return g, true
}

func readFormatEtcAt(addr uintptr) (FORMATETC, bool) {
	if addr == 0 {
		return FORMATETC{}, false
	}
	b := readBytesAt(addr, 32)
	if len(b) != 32 {
		return FORMATETC{}, false
	}
	return FORMATETC{
		CfFormat: binary.LittleEndian.Uint16(b[0:2]),
		Ptd:      uintptr(binary.LittleEndian.Uint64(b[8:16])),
		DwAspect: binary.LittleEndian.Uint32(b[16:20]),
		Lindex:   int32(binary.LittleEndian.Uint32(b[20:24])),
		Tymed:    binary.LittleEndian.Uint32(b[24:28]),
	}, true
}

func writeFormatEtcAt(addr uintptr, fe FORMATETC) {
	if addr == 0 {
		return
	}
	var b [32]byte
	binary.LittleEndian.PutUint16(b[0:2], fe.CfFormat)
	binary.LittleEndian.PutUint64(b[8:16], uint64(fe.Ptd))
	binary.LittleEndian.PutUint32(b[16:20], fe.DwAspect)
	binary.LittleEndian.PutUint32(b[20:24], uint32(fe.Lindex))
	binary.LittleEndian.PutUint32(b[24:28], fe.Tymed)
	writeBytesAt(addr, b[:])
}

func writeStgMediumAt(addr uintptr, tymed uint32, hGlobal uintptr) {
	if addr == 0 {
		return
	}
	var b [24]byte
	binary.LittleEndian.PutUint32(b[0:4], tymed)
	binary.LittleEndian.PutUint64(b[8:16], uint64(hGlobal))
	binary.LittleEndian.PutUint64(b[16:24], 0)
	writeBytesAt(addr, b[:])
}

func readStgMediumAt(addr uintptr) (STGMEDIUM, bool) {
	if addr == 0 {
		return STGMEDIUM{}, false
	}
	b := readBytesAt(addr, 24)
	if len(b) != 24 {
		return STGMEDIUM{}, false
	}
	return STGMEDIUM{
		Tymed:          binary.LittleEndian.Uint32(b[0:4]),
		HGlobal:        uintptr(binary.LittleEndian.Uint64(b[8:16])),
		PUnkForRelease: uintptr(binary.LittleEndian.Uint64(b[16:24])),
	}, true
}

func allocComObject(kind comKind, vtblAddr uintptr, path string) (uintptr, error) {
	addr, err := fixedAlloc(16)
	if err != nil {
		return 0, err
	}
	writeU64At(addr, vtblAddr)
	obj := &comObject{addr: addr, kind: kind, refs: 1, path: path}
	comRegistry.mu.Lock()
	comRegistry.objects[addr] = obj
	comRegistry.mu.Unlock()
	return addr, nil
}

func comLookup(addr uintptr) *comObject {
	if addr == 0 {
		return nil
	}
	comRegistry.mu.Lock()
	defer comRegistry.mu.Unlock()
	return comRegistry.objects[addr]
}

func comAddRef(addr uintptr) uint32 {
	comRegistry.mu.Lock()
	defer comRegistry.mu.Unlock()
	obj := comRegistry.objects[addr]
	if obj == nil {
		return 0
	}
	obj.refs++
	return uint32(obj.refs)
}

func comRelease(addr uintptr) uint32 {
	comRegistry.mu.Lock()
	obj := comRegistry.objects[addr]
	if obj == nil {
		comRegistry.mu.Unlock()
		return 0
	}
	obj.refs--
	if obj.refs > 0 {
		n := obj.refs
		comRegistry.mu.Unlock()
		return uint32(n)
	}
	delete(comRegistry.objects, addr)
	comRegistry.mu.Unlock()
	fixedFree(addr)
	return 0
}

func newDataObject(path string) (uintptr, error) {
	if strings.TrimSpace(path) == "" {
		return 0, fmt.Errorf("empty data object path")
	}
	return allocComObject(comKindDataObject, dataObjVtblAddr, path)
}

func newDropSource() (uintptr, error) {
	return allocComObject(comKindDropSource, dropSrcVtblAddr, "")
}

func newEnumFormatEtc() (uintptr, error) {
	return allocComObject(comKindEnumFormatEtc, enumVtblAddr, "")
}

func comQueryInterface(this, riid, ppv uintptr, wanted GUID, wantKind comKind) uintptr {
	if ppv == 0 || riid == 0 {
		return E_INVALIDARG
	}
	writeU64At(ppv, 0)
	obj := comLookup(this)
	if obj == nil || obj.kind != wantKind {
		return E_UNEXPECTED
	}
	id, ok := readGUIDAt(riid)
	if !ok {
		return E_INVALIDARG
	}
	if id == iidIUnknown || id == wanted {
		writeU64At(ppv, this)
		comAddRef(this)
		return S_OK
	}
	return E_NOINTERFACE
}

// --- IDataObject ---

func doQueryInterface(this, riid, ppv uintptr) uintptr {
	return comQueryInterface(this, riid, ppv, iidIDataObject, comKindDataObject)
}

func doAddRef(this uintptr) uintptr  { return uintptr(comAddRef(this)) }
func doRelease(this uintptr) uintptr { return uintptr(comRelease(this)) }

func formatEtcSupported(fe FORMATETC) bool {
	return fe.CfFormat == CF_HDROP &&
		fe.DwAspect == DVASPECT_CONTENT &&
		(fe.Lindex == -1 || fe.Lindex == 0) &&
		(fe.Tymed&TYMED_HGLOBAL) != 0
}

func doGetData(this, pformatetc, pmedium uintptr) uintptr {
	if pformatetc == 0 || pmedium == 0 {
		return E_INVALIDARG
	}
	obj := comLookup(this)
	if obj == nil || obj.kind != comKindDataObject {
		return E_UNEXPECTED
	}
	fe, ok := readFormatEtcAt(pformatetc)
	if !ok || !formatEtcSupported(fe) {
		return DV_E_FORMATETC
	}
	if obj.path == "" {
		return E_FAIL
	}
	hMem, err := allocHDropGlobalPath(obj.path)
	if err != nil {
		if _, isWin := err.(*win32Error); isWin {
			return E_OUTOFMEMORY
		}
		return E_FAIL
	}
	writeStgMediumAt(pmedium, TYMED_HGLOBAL, hMem)
	return S_OK
}

func doGetDataHere(this, pformatetc, pmedium uintptr) uintptr { return E_NOTIMPL }

func doQueryGetData(this, pformatetc uintptr) uintptr {
	if pformatetc == 0 {
		return E_INVALIDARG
	}
	obj := comLookup(this)
	if obj == nil || obj.kind != comKindDataObject {
		return E_UNEXPECTED
	}
	fe, ok := readFormatEtcAt(pformatetc)
	if !ok || !formatEtcSupported(fe) {
		return DV_E_FORMATETC
	}
	return S_OK
}

func doGetCanonicalFormatEtc(this, pformatetcIn, pformatetcOut uintptr) uintptr {
	if pformatetcIn == 0 || pformatetcOut == 0 {
		return E_INVALIDARG
	}
	in, ok := readFormatEtcAt(pformatetcIn)
	if !ok {
		return E_INVALIDARG
	}
	out := in
	out.Ptd = 0
	writeFormatEtcAt(pformatetcOut, out)
	return DATA_S_SAMEFORMATETC
}

func doSetData(this, pformatetc, pmedium, fRelease uintptr) uintptr { return E_NOTIMPL }

func doEnumFormatEtc(this, dwDirection, ppenum uintptr) uintptr {
	if ppenum == 0 {
		return E_INVALIDARG
	}
	writeU64At(ppenum, 0)
	obj := comLookup(this)
	if obj == nil || obj.kind != comKindDataObject {
		return E_UNEXPECTED
	}
	if dwDirection != DATADIR_GET {
		return E_NOTIMPL
	}
	enumAddr, err := newEnumFormatEtc()
	if err != nil {
		return E_OUTOFMEMORY
	}
	writeU64At(ppenum, enumAddr)
	return S_OK
}

func doDAdvise(this, pformatetc, advf, pAdvSink, pdwConnection uintptr) uintptr {
	return OLE_E_ADVISENOTSUPPORTED
}
func doDUnadvise(this, dwConnection uintptr) uintptr   { return OLE_E_ADVISENOTSUPPORTED }
func doEnumDAdvise(this, ppenumAdvise uintptr) uintptr { return OLE_E_ADVISENOTSUPPORTED }

// --- IEnumFORMATETC ---

func enumQueryInterface(this, riid, ppv uintptr) uintptr {
	return comQueryInterface(this, riid, ppv, iidIEnumFORMATETC, comKindEnumFormatEtc)
}

func enumAddRef(this uintptr) uintptr  { return uintptr(comAddRef(this)) }
func enumRelease(this uintptr) uintptr { return uintptr(comRelease(this)) }

func enumNext(this, celt, rgelt, pceltFetched uintptr) uintptr {
	if celt == 0 {
		if pceltFetched != 0 {
			writeU32At(pceltFetched, 0)
		}
		return S_OK
	}
	if rgelt == 0 {
		return E_INVALIDARG
	}
	comRegistry.mu.Lock()
	obj := comRegistry.objects[this]
	if obj == nil || obj.kind != comKindEnumFormatEtc {
		comRegistry.mu.Unlock()
		return E_UNEXPECTED
	}
	var fetched uint32
	for i := uintptr(0); i < celt; i++ {
		if obj.enumIndex >= 1 {
			break
		}
		fe := FORMATETC{
			CfFormat: CF_HDROP,
			DwAspect: DVASPECT_CONTENT,
			Lindex:   -1,
			Tymed:    TYMED_HGLOBAL,
		}
		writeFormatEtcAt(rgelt+i*32, fe)
		obj.enumIndex = 1
		fetched++
	}
	comRegistry.mu.Unlock()
	if pceltFetched != 0 {
		writeU32At(pceltFetched, fetched)
	}
	if uint32(celt) == fetched {
		return S_OK
	}
	return S_FALSE
}

func enumSkip(this, celt uintptr) uintptr {
	comRegistry.mu.Lock()
	obj := comRegistry.objects[this]
	if obj == nil || obj.kind != comKindEnumFormatEtc {
		comRegistry.mu.Unlock()
		return E_UNEXPECTED
	}
	if celt == 0 {
		comRegistry.mu.Unlock()
		return S_OK
	}
	if obj.enumIndex == 0 && celt >= 1 {
		obj.enumIndex = 1
		comRegistry.mu.Unlock()
		return S_OK
	}
	comRegistry.mu.Unlock()
	return S_FALSE
}

func enumReset(this uintptr) uintptr {
	comRegistry.mu.Lock()
	defer comRegistry.mu.Unlock()
	obj := comRegistry.objects[this]
	if obj == nil || obj.kind != comKindEnumFormatEtc {
		return E_UNEXPECTED
	}
	obj.enumIndex = 0
	return S_OK
}

func enumClone(this, ppenum uintptr) uintptr { return E_NOTIMPL }

// --- IDropSource ---

func dsQueryInterface(this, riid, ppv uintptr) uintptr {
	return comQueryInterface(this, riid, ppv, iidIDropSource, comKindDropSource)
}

func dsAddRef(this uintptr) uintptr  { return uintptr(comAddRef(this)) }
func dsRelease(this uintptr) uintptr { return uintptr(comRelease(this)) }

func dsQueryContinueDrag(this, fEscapePressed, grfKeyState uintptr) uintptr {
	if fEscapePressed != 0 {
		return DRAGDROP_S_CANCEL
	}
	if (grfKeyState & (MK_LBUTTON | MK_RBUTTON)) == 0 {
		return DRAGDROP_S_DROP
	}
	return S_OK
}

func dsGiveFeedback(this, dwEffect uintptr) uintptr {
	return DRAGDROP_S_USEDEFAULTCURSORS
}

// --- DoDragDrop driver ---

type oleDragResult struct {
	Outcome       dragOutcome
	DragAttempted bool
}

func performOleFileDrag(filePath string) oleDragResult {
	if strings.TrimSpace(filePath) == "" {
		return oleDragResult{
			Outcome: dragOutcome{
				Status:    statusFailed,
				ErrorCode: "EMPTY_DRAG_PATH",
				Error:     "file path is empty",
			},
		}
	}
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()

	hrInit, _, initErr := procOleInitialize.Call(0)
	if int32(uint32(hrInit)) < 0 {
		code := errnoCode(initErr)
		if code == 0 {
			code = lastErrorCode()
		}
		hr := int32(uint32(hrInit))
		return oleDragResult{
			Outcome: dragOutcome{
				Status:      statusFailed,
				HRESULT:     hr,
				HRESULTText: fmt.Sprintf("0x%08X", uint32(hr)),
				Effect:      DROPEFFECT_NONE,
				EffectName:  "NONE",
				ErrorCode:   "OLE_INIT_FAILED",
				Error:       fmt.Sprintf("OleInitialize failed: HRESULT=0x%08X", uint32(hr)),
				Win32Error:  code,
			},
		}
	}
	defer procOleUninitialize.Call()

	dataAddr, err := newDataObject(filePath)
	if err != nil {
		return oleDragResult{
			Outcome: dragOutcome{
				Status:     statusFailed,
				Effect:     DROPEFFECT_NONE,
				EffectName: "NONE",
				ErrorCode:  "DATA_OBJECT_ALLOC_FAILED",
				Error:      "failed to allocate IDataObject: " + err.Error(),
			},
		}
	}
	defer comRelease(dataAddr)

	dropAddr, err := newDropSource()
	if err != nil {
		return oleDragResult{
			Outcome: dragOutcome{
				Status:     statusFailed,
				Effect:     DROPEFFECT_NONE,
				EffectName: "NONE",
				ErrorCode:  "DROP_SOURCE_ALLOC_FAILED",
				Error:      "failed to allocate IDropSource: " + err.Error(),
			},
		}
	}
	defer comRelease(dropAddr)

	effectAddr, err := fixedAlloc(4)
	if err != nil {
		return oleDragResult{
			Outcome: dragOutcome{
				Status:     statusFailed,
				Effect:     DROPEFFECT_NONE,
				EffectName: "NONE",
				ErrorCode:  "EFFECT_ALLOC_FAILED",
				Error:      "failed to allocate effect buffer: " + err.Error(),
			},
		}
	}
	defer fixedFree(effectAddr)
	writeU32At(effectAddr, DROPEFFECT_COPY)

	hrRaw, _, callErr := procDoDragDrop.Call(dataAddr, dropAddr, DROPEFFECT_COPY, effectAddr)
	effect := readU32At(effectAddr)
	hr := int32(uint32(hrRaw))
	out := classifyDragResult(hr, effect)
	if out.Status == statusFailed {
		if c := errnoCode(callErr); c != 0 {
			out.Win32Error = c
		}
	}
	return oleDragResult{Outcome: out, DragAttempted: true}
}
