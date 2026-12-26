"""Turn a line of flatpak / rpm-ostree output into a completion fraction."""
import re

_PERCENT = re.compile(r"(?<![\d.])(\d{1,3})(?:\.\d+)?\s?%")
_BYTES = re.compile(r"([\d.]+)\s?([kKMGT]?i?B|bytes)\s*/\s*([\d.]+)\s?([kKMGT]?i?B|bytes)")
_ITEMS = re.compile(r"\b(\d+)/(\d+)\s*\[")
_UNIT = {"bytes": 1, "B": 1, "kB": 1e3, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12,
         "KiB": 2 ** 10, "MiB": 2 ** 20, "GiB": 2 ** 30, "TiB": 2 ** 40}


def fraction(line):
    """0..1, or None when the line carries no progress figure."""
    line = line.replace("\xa0", " ")
    m = _PERCENT.search(line)
    if m:
        return min(int(m.group(1)), 100) / 100
    if "delta parts" in line:          # "... 3.1 MB/s 40.0 MB/120.0 MB" (speed ends in /s)
        m = _BYTES.search(line)
        if m:
            total = float(m.group(3)) * _UNIT.get(m.group(4), 1)
            done = float(m.group(1)) * _UNIT.get(m.group(2), 1)
            return min(done / total, 1.0) if total else None
    m = _ITEMS.search(line)
    if m and int(m.group(2)):
        return min(int(m.group(1)) / int(m.group(2)), 1.0)
    return None


def new_phase(line):
    return line.endswith(("...", "…")) or line.startswith(("Receiving metadata", "Writing objects",
                                                           "Scanning metadata", "Staging"))
