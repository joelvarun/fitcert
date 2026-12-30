"""Read RT_STRING tables out of a PE or MUI file using the Windows loader itself.

Resource ids are passed as raw integers (MAKEINTRESOURCE), so every name
parameter is typed c_void_p to stop ctypes dereferencing them as strings.
"""
import ctypes as C
from ctypes import wintypes

k32 = C.WinDLL("kernel32", use_last_error=True)

LOAD_LIBRARY_AS_DATAFILE = 0x00000002
LOAD_LIBRARY_AS_IMAGE_RESOURCE = 0x00000020
RT_STRING = 6
STRINGS_PER_BLOCK = 16
MAX_BLOCK = 4096

k32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
k32.LoadLibraryExW.restype = wintypes.HMODULE
k32.FreeLibrary.argtypes = [wintypes.HMODULE]
k32.FreeLibrary.restype = wintypes.BOOL
k32.FindResourceW.argtypes = [wintypes.HMODULE, C.c_void_p, C.c_void_p]
k32.FindResourceW.restype = wintypes.HANDLE
k32.LoadResource.argtypes = [wintypes.HMODULE, wintypes.HANDLE]
k32.LoadResource.restype = wintypes.HANDLE
k32.LockResource.argtypes = [wintypes.HANDLE]
k32.LockResource.restype = C.c_void_p
k32.SizeofResource.argtypes = [wintypes.HMODULE, wintypes.HANDLE]
k32.SizeofResource.restype = wintypes.DWORD


def _parse_block(raw, block_id):
    """A string block holds 16 length-prefixed UTF-16 runs, empty slots included."""
    out = {}
    off = 0
    for i in range(STRINGS_PER_BLOCK):
        if off + 2 > len(raw):
            break
        n = int.from_bytes(raw[off:off + 2], "little")
        off += 2
        if n:
            out[(block_id - 1) * STRINGS_PER_BLOCK + i] = raw[off:off + 2 * n].decode("utf-16-le", "replace")
            off += 2 * n
    return out


def read_strings(path):
    """Return {string_id: text} for every RT_STRING entry in the file."""
    h = k32.LoadLibraryExW(str(path), None,
                           LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE)
    if not h:
        raise OSError("LoadLibraryExW failed %d for %s" % (C.get_last_error(), path))
    try:
        out = {}
        for blk in range(1, MAX_BLOCK + 1):
            hres = k32.FindResourceW(h, blk, RT_STRING)
            if not hres:
                continue
            size = k32.SizeofResource(h, hres)
            ptr = k32.LockResource(k32.LoadResource(h, hres))
            if ptr and size:
                out.update(_parse_block(C.string_at(ptr, size), blk))
        return out
    finally:
        k32.FreeLibrary(h)
