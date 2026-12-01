import ctypes
from ctypes import wintypes
import sys, pathlib, io, os, typing, datetime, zlib
sys.path.append(f"{pathlib.Path(__file__).parent.parent.parent.parent}")
from comicutils.utils import LIB




class CRar:
    RAR_OM_EXTRACT = 1
    RAR_EXTRACT = 2
    UCM_PROCESSDATA = 1

    # Load RARLAB's official UnRAR64.dll from your local directory
    __UNRAR = ctypes.WinDLL(LIB / "UnRAR64.dll")

    class RAROpenArchiveData(ctypes.Structure):
        _fields_ = [
            ("ArcName", ctypes.c_char_p),
            ("ArcNameW", ctypes.c_wchar_p),
            ("OpenMode", wintypes.UINT),
            ("OpenResult", wintypes.UINT),
            ("CmtBuf", ctypes.c_char_p),
            ("CmtBufSize", wintypes.UINT),
            ("CmtSize", wintypes.UINT),
            ("CmtState", wintypes.UINT),
            ("Flags", wintypes.UINT),
            ("Callback", ctypes.c_void_p),
            ("UserData", ctypes.LPARAM),
            ("OpFlags", wintypes.UINT),
            ("CmtBufW", ctypes.c_wchar_p),
            ("Reserved", wintypes.UINT * 25),
        ]


    class RARHeaderData(ctypes.Structure):
        _fields_ = [
            ("ArcName", ctypes.c_char * 1024),
            ("ArcNameW", ctypes.c_wchar * 1024),
            ("FileName", ctypes.c_char * 1024),
            ("FileNameW", ctypes.c_wchar * 1024),
            ("Flags", wintypes.UINT),
            ("PackSize", wintypes.UINT),
            ("PackSizeHigh", wintypes.UINT),
            ("UnpSize", wintypes.UINT),
            ("UnpSizeHigh", wintypes.UINT),
            ("HostOS", wintypes.UINT),
            ("FileCRC", wintypes.UINT),
            ("FileTime", wintypes.UINT),
            ("UnpVer", wintypes.UINT),
            ("Method", wintypes.UINT),
            ("FileAttr", wintypes.UINT),
            ("CmtBuf", ctypes.c_char_p),
            ("CmtBufSize", wintypes.UINT),
            ("CmtSize", wintypes.UINT),
            ("CmtState", wintypes.UINT),
            ("DictSize", wintypes.UINT),
            ("HashType", wintypes.UINT),
            ("Hash", ctypes.c_char * 32),
            ("RedirType", wintypes.UINT),
            ("RedirName", ctypes.c_wchar_p),
            ("RedirNameSize", wintypes.UINT),
            ("DirTarget", wintypes.UINT),
            ("MtimeLow", wintypes.UINT),
            ("MtimeHigh", wintypes.UINT),
            ("CtimeLow", wintypes.UINT),
            ("CtimeHigh", wintypes.UINT),
            ("AtimeLow", wintypes.UINT),
            ("AtimeHigh", wintypes.UINT),
            ("ArcNameEx", ctypes.c_wchar_p),
            ("ArcNameExSize", wintypes.UINT),
            ("FileNameEx", ctypes.c_wchar_p),
            ("FileNameExSize", wintypes.UINT),
            ("Reserved", wintypes.UINT * 982),
        ]

    CALLBACK_FUNC = ctypes.WINFUNCTYPE(
        ctypes.c_int, wintypes.UINT, ctypes.LPARAM, ctypes.LPARAM, ctypes.LPARAM
    )

    def read_rar_in_memory(self, path_in: typing.Union[str, pathlib.Path]) -> dict[str, bytes]:
        """Reads all files from a RAR4/RAR5 archive directly into memory at C++ speed."""
        files: dict[str, bytes] = {}
        chunks: list[bytes] = []

        @CALLBACK_FUNC
        def callback(msg, user_data, p1, p2):
            if msg == UCM_PROCESSDATA:
                # Copy decompressed bytes directly from UnRAR's C buffer
                chunks.append(ctypes.string_at(p1, p2))
            return 1

        arc_data = RAROpenArchiveData()
        arc_data.ArcNameW = f'{path_in}'
        arc_data.OpenMode = RAR_OM_EXTRACT
        arc_data.Callback = ctypes.cast(callback, ctypes.c_void_p)

        handle = self.__UNRAR.RAROpenArchive(ctypes.byref(arc_data))
        if not handle or arc_data.OpenResult != 0:
            raise RuntimeError(f"Failed to open RAR (code {arc_data.OpenResult})")

        try:
            header = RARHeaderData()
            while self.__UNRAR.RARReadHeader(handle, ctypes.byref(header)) == 0:
                is_dir = bool(header.Flags & 0x20)
                chunks.clear()

                # Pass RAR_EXTRACT for files, 0 (RAR_SKIP) for directories
                op = 0 if is_dir else RAR_EXTRACT
                res = self.__UNRAR.RARProcessFileW(handle, op, None, None)
                if res != 0:
                    raise RuntimeError(f"RARProcessFileW failed (code {res}) on {header.FileNameW}")

                if not is_dir:
                    files[header.FileNameW] = b"".join(chunks)
        finally:
            _unrar.RARCloseArchive(handle)

        return files
