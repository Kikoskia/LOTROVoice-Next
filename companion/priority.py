"""Ask Windows not to slow us down while a game is in front.

Windows 11 saves power on programs that stay in the background: slower cores and
coarser clocks. For speech that has to keep up with the listener that is too slow.
Nothing here is needed to work, so every refusal is fine.
"""
import ctypes
import sys


def steady():
    """No power saving for this process. Returns whether Windows agreed."""
    if sys.platform != 'win32':
        return False

    class Throttling(ctypes.Structure):
        _fields_ = [('version', ctypes.c_ulong), ('control', ctypes.c_ulong), ('state', ctypes.c_ulong)]
    kernel = ctypes.WinDLL('kernel32')
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    for kinds in (1 | 4, 1):        # Speed and clocks. Windows 10 only knows the speed.
        wish = Throttling(1, kinds, 0)
        if kernel.SetProcessInformation(ctypes.c_void_p(kernel.GetCurrentProcess()), 4, ctypes.byref(wish), ctypes.sizeof(wish)):
            return True
    return False
