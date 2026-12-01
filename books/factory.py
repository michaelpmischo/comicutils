#/usr/bin/env python3
import sys, pathlib, typing
sys.path.append(f"{pathlib.Path(__file__).parent.parent.parent}")
from comicutils.books.epub import EPubFile, EPubInfo
from comicutils.books.pdf import PdfFile, PdfInfo
from comicutils.books.rar import RarFile, RarInfo
from comicutils.books.sevenzip import SevenZipFile, SevenZipInfo
from comicutils.books.tar import TarFile, TarInfo
from comicutils.books.zip import ZipFile, ZipInfo
from comicutils.books.mupdf import MuPdfFile, MuPdfInfo
from comicutils.books.libarch import LibArchFile, LibArchInfo

# <<< --------------------------- ENG IMPORTS ---------------------------- >>>


# -----------------------------------------------------------------------------
# Protected Module Types
# -----------------------------------------------------------------------------
_archT = typing.Union[EPubFile, PdfFile, RarFile,
                      TarFile, SevenZipFile, ZipFile,
                      MuPdfFile, LibArchFile]
_modes = ['r', 'rb', 'w', 'a']
_modeT = typing.Literal['r', 'rb', 'w', 'a']



# -----------------------------------------------------------------------------
# Private Magic Number Based Constructor List
# -----------------------------------------------------------------------------
__CONSTRUCTORS = (
    # --------------------------------- EPubs ---------------------------------
    (0, 4, b'PK\x03\x04', (".epub",), EPubFile),
    (0, 4, b'PK\x05\x06', (".epub",), EPubFile),
    (0, 4, b'PK\x07\x08', (".epub",), EPubFile),
    # --------------------------------- PDFs ----------------------------------
    # (0, 4, b'%PDF', None, PdfFile), # pdf
    (0, 4, b'%PDF', None, MuPdfFile),  # pdf
    # --------------------------------- Modi ----------------------------------
    (60, 8, b"BOOKMOBI", ('.mobi', '.azw', '.azw3'), MuPdfFile),  # mobi
    (60, 8, b"TEXtREAd", ('.mobi', '.azw', '.azw3'), MuPdfFile),  # mobi
    # --------------------------------- RARs ----------------------------------
    (0, 7, b'Rar!\x1A\x07\x00', None, RarFile), # RAR[1-4]
    (0, 8, b'Rar!\x1A\x07\x01\x00', None, RarFile), # RAR5+
    # --------------------------------- 7zip ----------------------------------
    (0, 6, b'7z\xBC\xAF\x27\x1C', None, SevenZipFile),
    # ------------------------------- Tarballs --------------------------------
    (257, 8, b'ustar\x00\x30\x30', None, TarFile), # Uncompressed
    (257, 8, b'ustar\x20\x20\x00', None, TarFile), # Uncompressed
    (0, 6, b'\xFD\x37\x7A\x58\x5A\x00', ('.cbt', '.xz'),
     lambda f, m, p: TarFile(f, mode=f"{m}:xz", progress=p)), # xz (lzma) compressed
    (0, 2, b'\x1F\x8B', ('.cbt', '.gz'),
     lambda f, m, p: TarFile(f, mode=f"{m}:gz", progress=p)), # gz, (GZip) compressed
    (0, 3, b'BZh', ('.cbt', 'bz2'),
     lambda f, m, p: TarFile(f, mode=f"{m}:bz2", progress=p)), # Bzip2 compressed
    # --------------------------------- Zip ---------------------------------
    (0, 4, b'PK\x03\x04', None, ZipFile),
    (0, 4, b'PK\x05\x06', None, ZipFile),
    (0, 4, b'PK\x07\x08', None, ZipFile),
)

__CONSTRUCTORS_ALT = (
    # --------------------------------- MuPdf ---------------------------------
    (0, 4, b'PK\x03\x04', (".epub",), MuPdfFile),
    (0, 4, b'PK\x05\x06', (".epub",), MuPdfFile),
    (0, 4, b'PK\x07\x08', (".epub",), MuPdfFile),
    (0, 4, b'%PDF', None, MuPdfFile),  # pdf
    (60, 8, b"BOOKMOBI", ('.mobi', '.azw', '.azw3'), MuPdfFile),  # mobi
    (60, 8, b"TEXtREAd", ('.mobi', '.azw', '.azw3'), MuPdfFile),  # mobi
    (0, 4, b'%PDF', ('.fp2',), MuPdfFile),
    (0, 5, b"<?xml", ('.fp2',), MuPdfFile),
    # --------------------------------- LibArch -------------------------------
    (0, 7, b'Rar!\x1A\x07\x00', None, LibArchFile), # RAR[1-4]
    (0, 8, b'Rar!\x1A\x07\x01\x00', None, LibArchFile), # RAR5+
    (0, 6, b'7z\xBC\xAF\x27\x1C', None, LibArchFile),
    (257, 8, b'ustar\x00\x30\x30', None, LibArchFile),
    (257, 8, b'ustar\x20\x20\x00', None, LibArchFile),
    (0, 6, b'\xFD\x37\x7A\x58\x5A\x00', ('.cbt', '.xz'), LibArchFile),
    (0, 2, b'\x1F\x8B', ('.cbt', '.gz'), LibArchFile),
    (0, 3, b'BZh', ('.cbt', 'bz2'), LibArchFile),
    # ----------------------------------- Zip ---------------------------------
    (0, 4, b'PK\x03\x04', None, ZipFile),
    (0, 4, b'PK\x05\x06', None, ZipFile),
    (0, 4, b'PK\x07\x08', None, ZipFile),
)

# -----------------------------------------------------------------------------
# Private Magic Number Based Constructor Lambda Function
# -----------------------------------------------------------------------------
def get(file_in: typing.Union[str, pathlib.Path],
                mode_in: str = 'r',
                progress_in: typing.Any = None):
    if isinstance(file_in, (str, pathlib.Path)):
        if isinstance(mode_in, str):
            for (off, len, magic, ext, call) in __CONSTRUCTORS_ALT:
                with pathlib.Path(file_in).open('rb') as f:
                    if magic == f.read(512)[off:off+len] and (
                            True if ext is None else pathlib.Path(
                                file_in).suffix in ext):
                        return call(file_in, mode=mode_in, progress=progress_in)
            raise ValueError(
                f'Error: Unknown File Type: {file_in}')
        else:
            raise TypeError(
                f"Error: Invalid Mode: {mode_in}")
    else:
        raise TypeError(
            f"Error: Invalid File: "
            f"{type(file_in).__name__}")

__CONSTRUCTOR = lambda f, m, p: list(
    _cll(f, m, p) for _off, _n, _mgk, _cnd, _cll in __CONSTRUCTORS if (
            pathlib.Path(f).read_bytes()[_off:_off+_n] == _mgk and _cnd(f)))[0]


# -----------------------------------------------------------------------------
# Public Module Methods
# -----------------------------------------------------------------------------
def open_data(file_in: typing.Union[str, pathlib.Path],
              mode_in: _modeT = _modes[0],
              progress_in = None) -> _archT:
    if isinstance(file_in, (str, pathlib.Path)):
        if isinstance(mode_in, str): #and mode_in is _modes:
            try:
                return __CONSTRUCTOR(file_in, mode_in, progress_in)
            except IndexError as _:
                raise ValueError(
                    f"Error: Unknown File Type: {file_in}")
        else:
            raise TypeError(
                f"Error: Invalid Mode: {mode_in}")
    else:
        raise TypeError(
            f"Error: Invalid File: "
            f"{type(file_in).__name__}")


if __name__ == "__main__":
    files = [
        pathlib.Path(__file__).parent.parent /
        "test" / "AX3LBRAVO - Damsels in Distress.cbz",
        pathlib.Path(__file__).parent.parent /
        "test" / "Ay-Papi 1.cbr",
        pathlib.Path(__file__).parent.parent /
        "test" / "National Geographic 2010-06-01.cb7",
        pathlib.Path(__file__).parent.parent /
        "test" / "[1995] The Calvin and Hobbes Tenth Anniversary Book.cbt",
        pathlib.Path(__file__).parent.parent /
        "test" / "Masou Gakuen HxH vol.01.epub",
        pathlib.Path(__file__).parent.parent /
        "test" / "Space Visual Encyclopedia By DK.pdf",
    ]

    for file in files:
        arc = open_data(file)
        pass
