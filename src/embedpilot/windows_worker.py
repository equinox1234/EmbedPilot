"""Contain a trusted Windows worker and its children in a Job Object."""

import ctypes
from ctypes import wintypes
import subprocess
import sys


_LAUNCHER = """
import os, subprocess, sys
if os.read(0, 1) != b'1':
    sys.exit(1)
with open(sys.argv[1], 'rb') as source:
    sys.exit(subprocess.call(sys.argv[2:], stdin=source))
"""

_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
_kernel.CreateJobObjectW.restype = wintypes.HANDLE
_kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_kernel.OpenProcess.restype = wintypes.HANDLE
_kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
_kernel.AssignProcessToJobObject.restype = wintypes.BOOL
_kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
_kernel.TerminateJobObject.restype = wintypes.BOOL
_kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
_kernel.CloseHandle.restype = wintypes.BOOL


def run_in_job(command, source, response, timeout, env):
    job = _kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        with subprocess.Popen(
            (sys._base_executable, "-I", "-c", _LAUNCHER, str(source), *command),
            stdin=subprocess.PIPE, stdout=response, stderr=subprocess.DEVNULL, env=env,
        ) as process:
            assigned = False
            try:
                # Job assignment needs PROCESS_SET_QUOTA and PROCESS_TERMINATE.
                handle = _kernel.OpenProcess(0x0100 | 0x0001, False, process.pid)
                if not handle:
                    raise ctypes.WinError(ctypes.get_last_error())
                try:
                    if not _kernel.AssignProcessToJobObject(job, handle):
                        raise ctypes.WinError(ctypes.get_last_error())
                    assigned = True
                finally:
                    _kernel.CloseHandle(handle)
                # Release the launcher only after inherited job membership is guaranteed.
                process.stdin.write(b"1")
                process.stdin.close()
                return process.wait(timeout=timeout)
            finally:
                if assigned:
                    if not _kernel.TerminateJobObject(job, 1):
                        process.kill()
                        raise ctypes.WinError(ctypes.get_last_error())
                else:
                    process.kill()
    finally:
        _kernel.CloseHandle(job)
