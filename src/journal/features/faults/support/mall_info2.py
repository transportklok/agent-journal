import ctypes


class MallInfo2(ctypes.Structure):
    """glibc's struct mallinfo2, what mallinfo2() returns."""

    _fields_ = [(name, ctypes.c_size_t) for name in ("arena", "ordblks", "smblks", "hblks", "hblkhd", "usmblks", "fsmblks", "uordblks", "fordblks", "keepcost")]
