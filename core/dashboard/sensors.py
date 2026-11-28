"""The numbers of a dashboard's PC info tile: load, temperature and memory.

The same readers the DisplayPad's PC info key uses (core/metrics.py: CPU
load, GPU load, RAM), plus the temperatures, which that key does not show:
from psutil's hardware sensors (k10temp and coretemp for the CPU, amdgpu,
nouveau and radeon for the GPU) and, for an NVIDIA card, `nvidia-smi` asked
in the background the way its load is.

`Sensors.read()` never blocks and never raises: what cannot be had is None.
"""
from core import metrics

CPU_SENSORS = ("k10temp", "coretemp", "zenpower", "cpu_thermal", "cpu-thermal", "acpitz")
GPU_SENSORS = ("amdgpu", "nouveau", "radeon")
#: Preferred label inside a sensor chip, in order (Tctl and the package are the CPU's own).
CPU_LABELS = ("tctl", "tdie", "package id 0", "cpu")
GPU_LABELS = ("edge", "junction")


class GpuTemp(metrics.GpuReader):
    """An NVIDIA card's temperature, read like GpuReader reads its load (the
    sysfs file of the load is not looked for)."""

    SYSFS = "/nonexistent/gpu_temp"
    NVIDIA = ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"]


def pick(chips, names, labels):
    """The temperature of the first chip of `names` that has one, preferring
    a reading whose label is in `labels`; None when none."""
    for name in names:
        entries = chips.get(name) or []
        best = None
        for e in entries:
            cur = getattr(e, "current", None)
            if cur is None:
                continue
            label = (getattr(e, "label", "") or "").lower()
            if label in labels:
                return float(cur)
            if best is None:
                best = float(cur)
        if best is not None:
            return best
    return None


class Sensors:
    def __init__(self, psutil=None, sampler=None, gpu_temp=None):
        self._psutil = psutil
        self._sampler = sampler or (metrics.SystemSampler(psutil=psutil) if psutil is not None
                                    else metrics.shared_sampler())
        self._gpu_temp = gpu_temp if gpu_temp is not None else GpuTemp()

    def _ps(self):
        return self._psutil or metrics._psutil()

    def _chips(self):
        ps = self._ps()
        try:
            return ps.sensors_temperatures() if ps is not None else {}
        except Exception:               # not on this platform
            return {}

    def read(self):
        got = self._sampler.sample(("cpu", "ram", "gpu"))
        chips = self._chips()
        gpu_temp = pick(chips, GPU_SENSORS, GPU_LABELS)
        if gpu_temp is None:
            try:
                gpu_temp = self._gpu_temp.read()
            except Exception:
                gpu_temp = None
        used = total = None
        try:
            mem = self._ps().virtual_memory()
            used, total = round(mem.used / 2 ** 30, 1), round(mem.total / 2 ** 30, 1)
        except Exception:
            pass
        return {"cpu": got.get("cpu"), "cpu_temp": pick(chips, CPU_SENSORS, CPU_LABELS),
                "gpu": got.get("gpu"), "gpu_temp": gpu_temp,
                "ram": got.get("ram"), "ram_used": used, "ram_total": total}

    def stop(self):
        for part in (self._sampler, self._gpu_temp):
            try:
                part.stop()
            except Exception:
                pass
