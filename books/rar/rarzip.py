#!/usr/bin/env python3
import sys, io, pathlib, shutil, tempfile, typing
sys.path.append(f"{pathlib.Path(__file__).parent.parent.parent.parent}")
from comicutils.utils import require
require({
    'rarfile': ('rarfile', 'rarfile'),
    # "rarfile": ("unrar.cffi.rarfile", "unrar2-cffi")
    }, __name__)
__all__ = ["RarZipInfo", "RarZipFile", "is_rarfile"]


def _configure_unrar_tool(bundled_exe: pathlib.Path | str | None = None) -> None:
    """
    Locate UnRAR.exe or 7z.exe automatically, preferring a bundled binary
    shipped inside your package so end-users don't need to configure PATH.
    """
    if bundled_exe and pathlib.Path(bundled_exe).is_file():
        rarfile.UNRAR_TOOL = str(bundled_exe)
        return

    # Fall back to common Windows install locations if not on PATH
    candidates = [
        shutil.which("UnRAR.exe"),
        shutil.which("unrar"),
        r"C:\Program Files\WinRAR\UnRAR.exe",
        r"C:\Program Files (x86)\WinRAR\UnRAR.exe",
        shutil.which("7z.exe"),
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
    ]
    for path in candidates:
        if path and pathlib.Path(path).is_file():
            rarfile.UNRAR_TOOL = str(path)
            return


def is_rarfile(path_in: pathlib.Path | str) -> bool:
    return rarfile.is_rarfile(str(path_in))


# -----------------------------------------------------------------------------
# RarZipInfo (Matches zipfile.ZipInfo API)
# -----------------------------------------------------------------------------
class RarZipInfo:
    def __init__(self, rar_info: rarfile.RarInfo):
        self._info = rar_info
        self.filename = rar_info.filename.replace("\\", "/")
        self.file_size = rar_info.file_size
        self.compress_size = rar_info.compress_size
        self.CRC = rar_info.CRC
        self.compress_type = rar_info.compress_type

    def is_dir(self) -> bool:
        return self._info.is_dir()

    def is_file(self) -> bool:
        return not self._info.is_dir()

    def __repr__(self) -> str:
        return f"<RarZipInfo filename={self.filename!r} file_size={self.file_size}>"


# -----------------------------------------------------------------------------
# RarZipFile (Single-Pass Extraction Wrapper Matching zipfile.ZipFile API)
# -----------------------------------------------------------------------------
class RarZipFile:
    """
    Wraps rarfile with a zipfile.ZipFile-compatible API.
    Extracts the archive in a single UnRAR pass to a local temp folder
    to eliminate per-page subprocess overhead and solid-archive slowdowns.
    """

    def __init__(
        self,
        file_in: pathlib.Path | str | io.BytesIO,
        mode: str = "r",
        unrar_tool: pathlib.Path | str | None = None,
    ):
        if mode != "r":
            raise ValueError(f"RarZipFile only supports read mode ('r'), got {mode!r}")

        if unrar_tool:
            _configure_unrar_tool(unrar_tool)

        self.__file = file_in
        self._tmpdir: tempfile.TemporaryDirectory | None = None
        self._extracted = False

        self._rf = rarfile.RarFile(
            file_in if isinstance(file_in, io.BytesIO) else str(file_in)
        )

        self._info_list: list[RarZipInfo] = [
            RarZipInfo(info) for info in self._rf.infolist()
        ]
        self._info_map: dict[str, RarZipInfo] = {
            info.filename: info for info in self._info_list
        }

    @property
    def file(self) -> pathlib.Path | str | io.BytesIO:
        return self.__file

    @property
    def filename(self) -> str:
        return str(self.__file)

    def _ensure_extracted(self) -> pathlib.Path:
        """Extract all files once to a local temp directory on first read."""
        if not self._extracted:
            self._tmpdir = tempfile.TemporaryDirectory(prefix="comicutils_rar_")
            self._rf.extractall(path=self._tmpdir.name)
            self._extracted = True
        return pathlib.Path(self._tmpdir.name)

    def _resolve_local_path(self, name_in: str | pathlib.Path | RarZipInfo) -> pathlib.Path:
        info = self.getinfo(name_in)
        root = self._ensure_extracted()
        local_path = root.joinpath(*info.filename.split("/"))
        if not local_path.is_file():
            raise FileNotFoundError(f"Extracted member not found: {info.filename}")
        return local_path

    # --- ZipFile Inspection Methods ---

    def namelist(self) -> list[str]:
        return [info.filename for info in self._info_list]

    def infolist(self) -> list[RarZipInfo]:
        return list(self._info_list)

    def dictlist(self) -> dict[str, RarZipInfo]:
        return dict(self._info_map)

    def getinfo(self, name_in: str | pathlib.Path | RarZipInfo) -> RarZipInfo:
        if isinstance(name_in, RarZipInfo):
            name = name_in.filename
        else:
            name = str(name_in).replace("\\", "/")
        if name not in self._info_map:
            raise KeyError(f"There is no item named {name!r} in the archive")
        return self._info_map[name]

    # --- ZipFile Reading & Extraction Methods ---

    def read(self, name_in: str | pathlib.Path | RarZipInfo) -> bytes:
        """Read a member's bytes instantaneously from the local extracted cache."""
        return self._resolve_local_path(name_in).read_bytes()

    def open(self, name_in: str | pathlib.Path | RarZipInfo, mode: str = "r") -> typing.BinaryIO:
        """Open a binary file handle directly from the local extracted cache."""
        if mode != "r":
            raise ValueError("RarZipFile.open() only supports mode='r'")
        return self._resolve_local_path(name_in).open("rb")

    def extract(
        self,
        member: str | pathlib.Path | RarZipInfo,
        path: pathlib.Path | str | None = None,
    ) -> str:
        src = self._resolve_local_path(member)
        target_dir = pathlib.Path(path) if path is not None else pathlib.Path.cwd()
        dest = target_dir.joinpath(*self.getinfo(member).filename.split("/"))
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return str(dest)

    def extractall(
        self,
        path: pathlib.Path | str | None = None,
        members: typing.Iterable[str | RarZipInfo] | None = None,
    ) -> None:
        target_dir = pathlib.Path(path) if path is not None else pathlib.Path.cwd()
        if members is None:
            self._rf.extractall(path=str(target_dir))
        else:
            for m in members:
                self.extract(m, path=target_dir)

    # --- Cleanup ---

    def close(self) -> None:
        if getattr(self, "_rf", None) is not None:
            self._rf.close()
        if getattr(self, "_tmpdir", None) is not None:
            self._tmpdir.cleanup()
            self._tmpdir = None
            self._extracted = False

    def __enter__(self) -> "RarZipFile":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        self.close()
        return False
