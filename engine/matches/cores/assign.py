"""Restrict only this controller's six QEMU vCPU threads on Windows."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
from time import perf_counter_ns
import ctypes as ct

from core_masks import ALL, expected, masks, require
from win_threads import api, current, inventory


@contextmanager
def observe(proc,threads,setting,stage,points):
    require(proc.poll() is None and Path(proc.args[0]).name=="qemu-system-x86_64.exe","QEMU child")
    require(len(threads)==len(set(threads))==6 and not points,"threads or records")
    require(inventory()==expected(),"processor topology")
    dll = api()
    target = masks(setting,stage)
    with ExitStack() as stack:
        handles = []
        for tid in threads:
            # THREAD_QUERY_LIMITED_INFORMATION | THREAD_SET_LIMITED_INFORMATION
            h = ct.c_void_p(dll.OpenThread(0x0c00,False,ct.c_ulong(tid)))
            require(h.value,"cannot open vCPU thread")
            stack.callback(dll.CloseHandle,h)
            handles.append(h)
        start = perf_counter_ns()

        def sample(phase):
            now = perf_counter_ns()-start
            state = [current(dll,h,proc.pid) for h in handles]
            values = [m for m,t in state]
            require(values==([ALL]*6 if phase=="initial" else target) and proc.poll() is None,
                    "changed mask or stopped process")
            points.append(dict(phase=phase,masks=values,threads_100ns=[t for m,t in state],at_ns=now))

        sample("initial")
        for h,value in zip(handles,target,strict=True):
            require(dll.SetThreadAffinityMask(h,ct.c_size_t(value))==ALL,"prior affinity")
        sample("assigned")
        yield sample
