"""Apply an operating-system memory limit before parsing PDF bytes."""

import sys


PDF_MEMORY_BYTES = 256 * 1024 * 1024


def limit_pdf_memory() -> None:
    if sys.platform == "win32":
        _limit_windows_memory()
    elif sys.platform == "linux":
        import resource

        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        limit = PDF_MEMORY_BYTES if hard == resource.RLIM_INFINITY else min(PDF_MEMORY_BYTES, hard)
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    else:
        raise OSError("PDF worker memory limit is unavailable on this platform")


def _limit_windows_memory() -> None:
    import ctypes as c
    from ctypes import wintypes as w

    class BasicLimit(c.Structure):
        _fields_ = [
            ("per_process_time", c.c_int64),
            ("per_job_time", c.c_int64),
            ("flags", w.DWORD),
            ("min_working_set", c.c_size_t),
            ("max_working_set", c.c_size_t),
            ("active_process_limit", w.DWORD),
            ("affinity", c.c_size_t),
            ("priority", w.DWORD),
            ("scheduling_class", w.DWORD),
        ]

    class ExtendedLimit(c.Structure):
        _fields_ = [
            ("basic", BasicLimit),
            ("io_counters", c.c_uint64 * 6),
            ("process_memory", c.c_size_t),
            ("job_memory", c.c_size_t),
            ("peak_process_memory", c.c_size_t),
            ("peak_job_memory", c.c_size_t),
        ]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = (c.c_void_p, w.LPCWSTR)
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.GetCurrentProcess.argtypes = ()
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.SetInformationJobObject.argtypes = (w.HANDLE, c.c_int, c.c_void_p, w.DWORD)
    kernel.SetInformationJobObject.restype = w.BOOL
    kernel.AssignProcessToJobObject.argtypes = (w.HANDLE, w.HANDLE)
    kernel.AssignProcessToJobObject.restype = w.BOOL
    kernel.CloseHandle.argtypes = (w.HANDLE,)
    kernel.CloseHandle.restype = w.BOOL
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise c.WinError(c.get_last_error())
    try:
        limits = ExtendedLimit()
        limits.basic.flags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
        limits.process_memory = PDF_MEMORY_BYTES
        if not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits)):
            raise c.WinError(c.get_last_error())
        if not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
            raise c.WinError(c.get_last_error())
    finally:
        # A job without KILL_ON_JOB_CLOSE retains its limits until its last process exits.
        kernel.CloseHandle(job)
