"""Ask Windows not to slow us down while a game is in front.

Windows 11 saves power on programs that stay in the background: slower cores and
coarser clocks. For speech that has to keep up with the listener that is too slow.
Nothing here is needed to work, so every refusal is fine.
"""
import ctypes
import sys

HIGH, ABOVE = 4, 3      # For work on the graphics card. Normal is 2.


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


def graphics():
    """Let this process go before the game on the graphics card, as recording programs do. Returns what was granted."""
    if sys.platform != 'win32':
        return 'normal'
    from ctypes import wintypes as w
    kernel, security, gdi = (ctypes.WinDLL(name) for name in ('kernel32', 'advapi32', 'gdi32'))
    kernel.GetCurrentProcess.restype = w.HANDLE
    this = w.HANDLE(kernel.GetCurrentProcess())
    kernel.SetPriorityClass(this, 0x8000)       # A little above normal, for handing out the work in time.

    class Privilege(ctypes.Structure):
        _fields_ = [('count', w.DWORD), ('id', ctypes.c_uint32*2), ('on', w.DWORD)]
    token, right = w.HANDLE(), Privilege(1, (0, 0), 2)
    security.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    security.AdjustTokenPrivileges.argtypes = [w.HANDLE, w.BOOL, ctypes.c_void_p, w.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    if security.OpenProcessToken(this, 0x28, ctypes.byref(token)):
        where = ctypes.byref(right, Privilege.id.offset)
        if security.LookupPrivilegeValueW(None, 'SeIncreaseBasePriorityPrivilege', where):
            security.AdjustTokenPrivileges(token, False, ctypes.byref(right), 0, None, None)
        kernel.CloseHandle(token)
    for level, name in ((HIGH, 'high'), (ABOVE, 'above normal')):
        try:
            if gdi.D3DKMTSetProcessSchedulingPriorityClass(this, level) == 0:
                return name
        except AttributeError:
            break
    return 'normal'
