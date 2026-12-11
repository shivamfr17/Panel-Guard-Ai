from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from typing import Optional


@dataclass
class HardwareReport:
    operating_system: str
    architecture: str
    ram_gb: Optional[float]
    processors: int
    graphics_adapters: list[str]
    graphics_type: str
    # Kept for compatibility with older UI code. Panel Guard AI has no hard RAM gate.
    meets_ram_minimum: Optional[bool]
    has_graphics_adapter: bool
    execution_guidance: str
    notes: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def _windows_ram_gb() -> Optional[float]:
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return round(status.ullTotalPhys / (1024 ** 3), 1)
    except (AttributeError, OSError, TypeError):
        pass
    return None


def _linux_ram_gb() -> Optional[float]:
    try:
        with open("/proc/meminfo", encoding="utf-8") as info:
            for line in info:
                if line.startswith("MemTotal:"):
                    match = re.search(r"\d+", line)
                    if match:
                        return round(int(match.group()) / (1024 ** 2), 1)
    except (OSError, ValueError):
        pass
    return None


def detect_ram_gb() -> Optional[float]:
    system = platform.system()
    if system == "Windows":
        return _windows_ram_gb()
    if system == "Linux":
        return _linux_ram_gb()
    if system == "Darwin":
        try:
            result = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True,
                                    text=True, timeout=3, check=False)
            if result.returncode == 0:
                return round(int(result.stdout.strip()) / (1024 ** 3), 1)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return None


def _run_graphics_command(command: list[str], timeout: int = 6) -> list[str]:
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                timeout=timeout, check=False, errors="replace")
        if result.returncode == 0:
            return [line.strip() for line in result.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return []


def detect_graphics_adapters() -> list[str]:
    system = platform.system()
    names: list[str] = []
    if system == "Windows":
        # Prefer CIM, but fall back to WMIC on older Windows installations.
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if ps:
            names = _run_graphics_command([
                ps, "-NoProfile", "-NonInteractive", "-Command",
                "Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name }",
            ])
        if not names and shutil.which("wmic"):
            names = _run_graphics_command(["wmic", "path", "win32_VideoController",
                                           "get", "name", "/value"])
            names = [line.split("=", 1)[-1].strip() for line in names
                     if line.lower().startswith("name=")]
    elif system == "Linux":
        if shutil.which("lspci"):
            lines = _run_graphics_command(["lspci"], timeout=4)
            names = [line.split(": ", 1)[-1].strip() for line in lines
                     if re.search(r"VGA compatible controller|3D controller|Display controller",
                                  line, re.I)]
        if not names and os.path.isdir("/sys/class/drm"):
            for entry in os.listdir("/sys/class/drm"):
                vendor_file = os.path.join("/sys/class/drm", entry, "device", "vendor")
                if os.path.isfile(vendor_file):
                    try:
                        with open(vendor_file, encoding="utf-8") as handle:
                            vendor = handle.read().strip()
                        names.append(f"Graphics adapter (PCI vendor {vendor})")
                    except OSError:
                        continue
    elif system == "Darwin":
        lines = _run_graphics_command(["system_profiler", "SPDisplaysDataType"], timeout=10)
        names = [line.split(":", 1)[1].strip() for line in lines if "Chipset Model:" in line]
    return list(dict.fromkeys(names))


def classify_graphics(adapters: list[str]) -> str:
    if not adapters:
        return "Not detected (CPU mode remains available)"
    names = " ".join(adapters).lower()
    integrated_markers = ("intel", "uhd", "iris", "radeon graphics", "vega", "apple m")
    dedicated_markers = ("nvidia", "geforce", "quadro", "rtx", "radeon rx", "firepro")
    integrated = any(marker in names for marker in integrated_markers)
    dedicated = any(marker in names for marker in dedicated_markers)
    if integrated and dedicated:
        return "Integrated + dedicated"
    if dedicated:
        return "Dedicated"
    if integrated:
        return "Integrated"
    return "Detected (type unknown)"


def get_hardware_report() -> HardwareReport:
    ram = detect_ram_gb()
    adapters = detect_graphics_adapters()
    guidance = (
        "Hardware scan completed. The application has no fixed RAM or dedicated-GPU gate. "
        "Optional AI workloads will be enabled only when their runtime and available resources support them."
    )
    notes = [
        "Hardware information is advisory; it does not determine whether the application can start.",
        "CPU execution is the baseline fallback. GPU acceleration is optional and depends on the installed runtime and device support.",
        "A listed graphics adapter does not prove that CUDA, DirectML, Metal or another acceleration backend is available.",
        "Optional vision-language and detection models may require substantially more memory and storage; check resources before installing them.",
    ]
    if ram is None:
        notes.append("System RAM could not be detected automatically.")
    if not adapters:
        notes.append("No graphics adapter was identified; CPU mode remains the supported fallback.")
    return HardwareReport(
        operating_system=f"{platform.system()} {platform.release()}",
        architecture=platform.machine() or "Unknown",
        ram_gb=ram,
        processors=os.cpu_count() or 1,
        graphics_adapters=adapters,
        graphics_type=classify_graphics(adapters),
        meets_ram_minimum=None,
        has_graphics_adapter=bool(adapters),
        execution_guidance=guidance,
        notes=notes,
    )
