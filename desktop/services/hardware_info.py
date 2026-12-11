from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from typing import Optional


MINIMUM_RAM_GB = 8


@dataclass
class HardwareReport:
    operating_system: str
    architecture: str
    ram_gb: Optional[float]
    processors: int
    graphics_adapters: list[str]
    graphics_type: str
    meets_ram_minimum: Optional[bool]
    has_graphics_adapter: bool
    execution_guidance: str
    notes: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def _windows_ram_gb() -> Optional[float]:
    if os.name != "nt":
        return None
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return round(status.ullTotalPhys / (1024 ** 3), 1)
    except (AttributeError, OSError, TypeError):
        return None
    return None


def _linux_ram_gb() -> Optional[float]:
    try:
        with open("/proc/meminfo", encoding="utf-8") as info:
            for line in info:
                if line.startswith("MemTotal:"):
                    kb = int(re.search(r"\d+", line).group())
                    return round(kb / (1024 ** 2), 1)
    except (OSError, ValueError, AttributeError):
        return None
    return None


def detect_ram_gb() -> Optional[float]:
    system = platform.system()
    if system == "Windows":
        return _windows_ram_gb()
    if system == "Linux":
        return _linux_ram_gb()
    if system == "Darwin":
        try:
            result = subprocess.run(
                ["sysctl", "-n", "hw.memsize"],
                capture_output=True, text=True, timeout=3, check=False,
            )
            if result.returncode == 0:
                return round(int(result.stdout.strip()) / (1024 ** 3), 1)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return None


def detect_graphics_adapters() -> list[str]:
    system = platform.system()
    if system == "Windows":
        command = (
            "Get-CimInstance Win32_VideoController | "
            "Select-Object -ExpandProperty Name"
        )
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                capture_output=True, text=True, timeout=6, check=False,
            )
            if result.returncode == 0:
                return list(dict.fromkeys(
                    line.strip() for line in result.stdout.splitlines() if line.strip()
                ))
        except (OSError, subprocess.TimeoutExpired):
            return []
    elif system == "Linux":
        if shutil.which("lspci"):
            try:
                result = subprocess.run(
                    ["lspci"], capture_output=True, text=True, timeout=4, check=False
                )
                if result.returncode == 0:
                    return [
                        line.split(": ", 1)[-1].strip()
                        for line in result.stdout.splitlines()
                        if re.search(r"VGA compatible controller|3D controller|Display controller", line, re.I)
                    ]
            except (OSError, subprocess.TimeoutExpired):
                pass
        try:
            names = []
            drm = "/sys/class/drm"
            if os.path.isdir(drm):
                for entry in os.listdir(drm):
                    vendor_file = os.path.join(drm, entry, "device", "vendor")
                    if os.path.isfile(vendor_file):
                        with open(vendor_file, encoding="utf-8") as f:
                            vendor = f.read().strip()
                        names.append(f"Graphics adapter (PCI vendor {vendor})")
            return list(dict.fromkeys(names))
        except OSError:
            return []
    elif system == "Darwin":
        try:
            result = subprocess.run(
                ["system_profiler", "SPDisplaysDataType"],
                capture_output=True, text=True, timeout=8, check=False,
            )
            if result.returncode == 0:
                return [
                    line.split(":", 1)[1].strip()
                    for line in result.stdout.splitlines()
                    if "Chipset Model:" in line
                ]
        except (OSError, subprocess.TimeoutExpired):
            pass
    return []


def classify_graphics(adapters: list[str]) -> str:
    if not adapters:
        return "Not detected"
    names = " ".join(adapters).lower()
    integrated_markers = ("intel", "uhd", "iris", "radeon graphics", "vega", "apple m")
    dedicated_markers = ("nvidia", "geforce", "quadro", "rtx", "radeon rx", "firepro")
    has_integrated = any(marker in names for marker in integrated_markers)
    has_dedicated = any(marker in names for marker in dedicated_markers)
    if has_integrated and has_dedicated:
        return "Integrated + dedicated"
    if has_dedicated:
        return "Dedicated"
    if has_integrated:
        return "Integrated"
    return "Detected (type unknown)"


def get_hardware_report() -> HardwareReport:
    ram = detect_ram_gb()
    adapters = detect_graphics_adapters()
    graphics_type = classify_graphics(adapters)
    meets_ram = None if ram is None else ram >= MINIMUM_RAM_GB
    notes = [
        "GPU detection confirms an adapter is listed; it does not prove that a particular AI runtime can accelerate it.",
        "The selected AI models and architecture are unchanged.",
        "Ollama + Qwen3-VL 2B is optional on minimum hardware and must be benchmarked for memory and speed.",
    ]
    if meets_ram is False:
        guidance = "Below the 8 GB minimum target. The app may open, but this device is not in the supported target range."
    elif meets_ram is None:
        guidance = "RAM could not be detected automatically. Check system settings before running AI workloads."
    elif not adapters:
        guidance = "RAM target met, but no graphics adapter was detected. Check the graphics driver/device manager."
    else:
        guidance = "Meets the documented RAM and graphics-adapter targets. AI performance and acceleration still require compatibility checks."
    return HardwareReport(
        operating_system=f"{platform.system()} {platform.release()}",
        architecture=platform.machine() or "Unknown",
        ram_gb=ram,
        processors=os.cpu_count() or 1,
        graphics_adapters=adapters,
        graphics_type=graphics_type,
        meets_ram_minimum=meets_ram,
        has_graphics_adapter=bool(adapters),
        execution_guidance=guidance,
        notes=notes,
    )
