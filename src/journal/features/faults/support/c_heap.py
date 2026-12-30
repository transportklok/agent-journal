import ctypes
import ctypes.util

from journal.features.faults.support.c_heap_use import CHeapUse
from journal.features.faults.support.mall_info2 import MallInfo2

# mallopt's parameter for the most arenas glibc's malloc keeps
M_ARENA_MAX = -8

# arenas enough for a server whose threads mostly wait on the GIL; one per thread kept a gigabyte free inside them
ARENA_MAX = 2


class CHeap:
    """glibc's malloc under the server: its arenas capped, so threads that come and go share a few arenas instead of each keeping its own, and its use read. Outside glibc neither is done."""

    def __init__(self) -> None:
        name = ctypes.util.find_library("c")
        self.libc = ctypes.CDLL(name) if name else None
        self.is_glibc = hasattr(self.libc, "mallinfo2") and hasattr(self.libc, "malloc_info")
        if self.is_glibc:
            self.libc.mallinfo2.restype = MallInfo2
            self.libc.open_memstream.restype = ctypes.c_void_p
            self.libc.open_memstream.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_size_t)]
            self.libc.malloc_info.argtypes = [ctypes.c_int, ctypes.c_void_p]
            self.libc.fclose.argtypes = [ctypes.c_void_p]
            self.libc.free.argtypes = [ctypes.c_void_p]

    def capped(self) -> None:
        if self.is_glibc:
            self.libc.mallopt(M_ARENA_MAX, ARENA_MAX)

    def trimmed(self) -> None:
        """Hand the pages that lie free inside the heap back to the system, which glibc otherwise keeps after a spike."""
        if self.is_glibc:
            self.libc.malloc_trim(0)

    def use(self) -> CHeapUse | None:
        if not self.is_glibc:
            return None
        info = self.libc.mallinfo2()
        return CHeapUse((info.arena + info.hblkhd) // 1024, (info.uordblks + info.hblkhd) // 1024, info.fordblks // 1024, self.arenas())

    def arenas(self) -> int:
        buffer, size = ctypes.c_void_p(), ctypes.c_size_t()
        stream = self.libc.open_memstream(ctypes.byref(buffer), ctypes.byref(size))
        self.libc.malloc_info(0, stream)
        self.libc.fclose(stream)
        report = ctypes.string_at(buffer, size.value)
        self.libc.free(buffer)
        return report.count(b"<heap nr=")
