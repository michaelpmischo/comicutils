from .packages import require, PackageManager
from .resolver import ICONS, GTK, LIB
from .converter import Converter
from .attributes import copy_parent

__all__ = [
    'require',
    'PackageManager',
    'ICONS',
    'LIB'
    'GTK',
    'Converter',
    'copy_parent',
    'load_libarchive',
]

def load_libarchive() -> bool:
    import os, sys, re
    if "LIBARCHIVE" not in os.environ:
        if sys.platform.startswith("win"):
            for lib in sorted(
                    list(l for l in LIB.iterdir() if l.is_file() and re.search(
                        f'.*archive.*\.dll', l.name, re.IGNORECASE)),
                    reverse=True):
                candidate = (LIB / lib).resolve()
                if candidate.is_file():
                    os.environ["LIBARCHIVE"] = f'{candidate}'
                    if hasattr(os, "add_dll_directory"):
                        os.add_dll_directory(f'{LIB.resolve()}')
                    return True
        elif sys.platform.startswith("linux"):
            for lib in sorted(
                    list(l for l in LIB.iterdir() if l.is_file() and '.so' in l.suffixes),
                    reverse=True):
                candidate = (LIB / lib).resolve()
                if candidate.is_file():
                    os.environ["LIBARCHIVE"] = f'{candidate}'
                    return True
        raise FileNotFoundError(
            f"libarchive.dll/.so not found. "
            f"It is required for archives.")