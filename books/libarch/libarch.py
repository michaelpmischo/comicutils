#!/usr/bin/env python3
import sys, pathlib, io, os, typing, datetime, zlib
sys.path.append(f"{pathlib.Path(__file__).parent.parent.parent.parent}")
from comicutils.utils import require, load_libarchive
# Set BEFORE importing libarchive so ctypes loads your bundled DLL
load_libarchive()
require({
    'libarchive': ('libarchive', 'libarchive-c'),
    }, __name__)
from libarchive.exception import ArchiveError
__all__ = ['ArchiveError']
# <<< --------------------------- ENG IMPORTS ---------------------------- >>>


def is_libarchfile(path_in: typing.Union[pathlib.Path, str]) -> bool:
    """Check if libarchive can open and read entries from the file."""
    path_in = pathlib.Path(path_in)
    if not path_in.is_file():
        return False
    try:
        with libarchive.file_reader(f'{path_in}') as archive:
            for _ in archive:
                return True
        return False
    except ArchiveError as _:
        return False


# -----------------------------------------------------------------------------
# LibArchInfo (Matches zipfile.ZipInfo API)
# -----------------------------------------------------------------------------
class LibArchInfo:
    """Mimics zipfile.ZipInfo for an archive entry read via libarchive."""
    def __init__(self, info_in: libarchive.entry.ArchiveEntry, index_in: int = 0):
        self.__info = {
            'info': info_in,
            'index': index_in,
            'file': "",
            'data': b"",
        }

        # Set the values.
        self.info = info_in

    @property
    def info(self) -> libarchive.entry.ArchiveEntry:
        return self.__info["info"]

    @info.setter
    def info(self, info_in: libarchive.entry.ArchiveEntry):
        if isinstance(info_in, libarchive.entry.ArchiveEntry):
            self.__info["info"] = info_in
            self.__info["file"] = info_in.pathname.replace("\\", "/")
            if self.is_file():
                try:
                    self.__info["data"] = b"".join(
                        info_in.get_blocks())
                except ArchiveError as error:
                    print(
                        f'Error reading archive file: '
                        f'{self.filename}')

            else:
                self.__info["data"] = b""
        else:
            raise ValueError(
                f"Invalid Item: {type(info_in).__name__}")

    @property
    def index(self) -> int:
        return self.__info["index"]

    @property
    def data(self) -> bytes:
        return self.__info["data"]

    @property
    def filename(self) -> str:
        return self.__info["file"]

    @property
    def date_time(self) -> typing.Tuple[int, int, int, int, int, int]:
        dt = datetime.datetime.fromtimestamp(
            self.__info['info'].mtime,
            tz=datetime.timezone.utc)
        return dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second

    @property
    def compress_type(self) -> int:
        return 0

    @property
    def CRC(self) -> int:
        return zlib.crc32(self.__info["data"])

    @property
    def compress_size(self) -> int:
        return self.file_size

    @property
    def file_size(self) -> int:
        return self.__info['info'].size or 0

    def is_dir(self) -> bool:
        return self.__info['info'].isdir

    def is_file(self) -> bool:
        return self.__info['info'].isfile


# -----------------------------------------------------------------------------
# LibArchFile (libarchive-c wrapper matching zipfile.ZipFile API)
# -----------------------------------------------------------------------------
class LibArchFile:
    """
    Wraps libarchive-c with a zipfile.ZipFile-compatible API.
    Reads archive entries into memory in a single sequential C pass so
    random-access .read() and .open() calls are instantaneous.
    """

    def __init__(self, file_in: typing.Union[pathlib.Path,str], **kwargs_in):
        progress = kwargs_in.pop('progress') if 'progress' in kwargs_in.keys() else None
        self.__file, self.__info, self.__mode = (
            file_in, {},
            kwargs_in.pop("mode") if "mode" in kwargs_in.keys() else "r")
        if self.__mode not in ('r', 'rb'):
            raise ValueError(
                f"LibArchFile only supports read mode ('r'), "
                f"got {mode_in!r}")

        # We need to read the number of files... then do it again
        # to read the data and information.
        if progress is not None:
            with libarchive.file_reader(f'{self.__file}') as archive:
                progress.max = len(list(e for e in archive)) + 1

        with libarchive.file_reader(f'{self.__file}') as archive:
            for entry in archive:
                info = LibArchInfo(entry)
                if progress is not None:
                    progress.text = f'Loading: {info.filename}...'
                self.__info[info.filename] = info
                if progress is not None:
                    progress.progress()

    @property
    def file(self) -> pathlib.Path | str | io.BytesIO:
        return self.__file

    @property
    def filename(self) -> str:
        return str(self.__file)

    def namelist(self) -> list[str]:
        return list(self.__info.keys())

    def infolist(self) -> list[LibArchInfo]:
        return list(self.__info.values())

    def dictlist(self) -> dict[str, LibArchInfo]:
        return self.__info

    def getinfo(self, name_in: typing.Union[str, pathlib.Path, LibArchInfo]) -> LibArchInfo:
        name_in = name_in.filename if isinstance(
            name_in, LibArchInfo) else (
            f'{name_in}'.replace('\\', '/'))
        return self.__info[name_in]

    def read(self, name_in: typing.Union[str, pathlib.Path, LibArchInfo]) -> bytes:
        """Return the raw bytes of the requested archive member from RAM."""
        return self.getinfo(name_in).data

    def open(self, name_in: typing.Union[str, pathlib.Path, LibArchInfo],
             mode_in: str = "r") -> io.BytesIO:
        """Return an in-memory BytesIO binary stream for the requested member."""
        if mode_in not in ('r', 'rb'):
            raise ValueError(
                f"Error: Invalid mode: {mode_in!r}")
        return io.BytesIO(self.read(name_in))

    def extract(self, name_in: typing.Union[str, pathlib.Path, LibArchInfo],
                path_in: typing.Union[pathlib.Path, str, None] = None) -> str:
        """Write a single archive member to disk and return its path."""
        name_in = self.getinfo(name_in)
        path_in = pathlib.Path(path_in) if (
                path_in is not None) else pathlib.Path.cwd()
        path_in.mkdir(parents=True, exist_ok=True)
        (path_in / name_in.filename).write_bytes(name_in.data)
        return f'{path_in / name_in.filename}'

    def extractall(self, path_in: typing.Union[pathlib.Path, str, None] = None,
        members_in: typing.Union[typing.Iterable[typing.Union[str, LibArchInfo]], None] = None):
        """Render all (or selected) pages to disk."""
        path_in = pathlib.Path(path_in) if (
                path_in is not None) else pathlib.Path.cwd()
        path_in.mkdir(parents=True, exist_ok=True)
        members_in = members_in if members_in is not None else list(
            self.__info.values())
        for member in members_in:
            self.extract(member, path_in)

    # --- Context Manager & Cleanup ---

    def close(self) -> None:
        self.__info.clear()

    def __enter__(self) -> 'LibArchFile':
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        self.close()
        return False
