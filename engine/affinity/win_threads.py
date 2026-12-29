"""Host-side observations for the supervised child QEMU process. Windows x64 only."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
from time import perf_counter_ns
import ctypes as ct
import sys

from labels import ALL, expected, masks, require


class Processor(ct.Structure):
    _fields_ = [("mask",ct.c_size_t),("relation",ct.c_ulong),("pad",ct.c_ulong),
                ("bits",ct.c_ubyte*16)]


class Group(ct.Structure):
    _fields_ = [("mask",ct.c_size_t),("group",ct.c_ushort),("reserved",ct.c_ushort*3)]


def api():
    require(sys.platform=="win32" and ct.sizeof(Processor)==32,"expected 64-bit Windows")
    dll = ct.WinDLL("kernel32",use_last_error=True)
    dll.OpenThread.restype = ct.c_void_p
    dll.SetThreadAffinityMask.restype = ct.c_size_t
    return dll


def inventory():
    dll = api()
    n = ct.c_ulong()
    require(not dll.GetLogicalProcessorInformation(None,ct.byref(n)) and
            ct.get_last_error()==122 and n.value and n.value%32==0,"topology size")
    records = (Processor*(n.value//32))()
    require(dll.GetLogicalProcessorInformation(records,ct.byref(n)),"topology")

    def bits(value):
        return [i for i in range(64) if value>>i & 1]

    def select(relation,level=None):
        return sorted(bits(r.mask) for r in records if r.relation==relation
                      and (level is None or r.bits[0]==level))

    own,total = ct.c_size_t(),ct.c_size_t()
    require(dll.GetProcessAffinityMask(ct.c_void_p(-1),ct.byref(own),ct.byref(total)),"process mask")
    return dict(socket=select(3),cores=select(0),cache=select(2,3),allowed=bits(own.value),total=bits(total.value))


def current(dll,h,pid):
    require(dll.GetProcessIdOfThread(h)==pid,"thread owner")
    group = Group()
    require(dll.GetThreadGroupAffinity(h,ct.byref(group)) and group.group==0,"group")
    status = ct.c_ulong()
    require(dll.GetExitCodeThread(h,ct.byref(status)) and status.value==259,"stopped thread")
    birth,end,kernel,user = (ct.c_ulonglong() for _ in range(4))
    require(dll.GetThreadTimes(h,ct.byref(birth),ct.byref(end),
                               ct.byref(kernel),ct.byref(user)) and not end.value,"thread times")
    return group.mask,kernel.value+user.value


@contextmanager
def observe(proc,threads,setting,schedule,records):
    """Call on an active Popen child, once, before handing it the workload."""
    require(proc.poll() is None and Path(proc.args[0]).name=="qemu-system-x86_64.exe","expected child")
    require(len(threads)==len(set(threads))==6 and inventory()==expected(),"machine or threads")
    require(not records,"fresh record")
    dll = api()
    target = masks(setting,schedule)
    with ExitStack() as stack:
        handles = []
        rights = 0x0800  # THREAD_QUERY_LIMITED_INFORMATION
        if setting!="Any":
            rights |= 0x0400  # THREAD_SET_LIMITED_INFORMATION
        for index in threads:
            h = ct.c_void_p(dll.OpenThread(rights,False,ct.c_ulong(index)))
            require(h.value,"cannot open vCPU thread")
            stack.callback(dll.CloseHandle,h)
            handles.append(h)

        start = perf_counter_ns()

        def sample(phase):
            now = perf_counter_ns()-start
            observed = [current(dll,h,proc.pid) for h in handles]
            values = [m for m,t in observed]
            baseline = [ALL]*6 if phase=="initial" else target
            require(values==baseline and proc.poll() is None,"affinity changed")
            records.append(dict(phase=phase,masks=values,threads_100ns=[t for m,t in observed],at_ns=now))

        sample("initial")
        if setting!="Any":
            for h,value in zip(handles,target,strict=True):
                require(dll.SetThreadAffinityMask(h,ct.c_size_t(value))==ALL,"prior affinity")
        sample("assigned")
        yield sample


if __name__=="__main__":
    print(inventory())
