#!/usr/bin/env python3
import sys, io, pathlib, typing, types, zlib, zipfile, xml.etree.ElementTree, struct
sys.path.append(f"{pathlib.Path(__file__).parent.parent.parent.parent}")
from comicutils.utils import require
require({
    "pymupdf": ("pymupdf", "pymupdf"),
    "numpy": ("numpy", "numpy")},
    __name__)
__all__ = ["MuPdfInfo", "MuPdfFile", "is_mupdffile"]

# Supported document extensions in PyMuPDF
MUPDF_EXTS = {".pdf", ".epub", ".xps", ".fb2", ".mobi"}

MAGICS = (
    (60, 8, b"BOOKMOBI", ('.mobi', '.azw')),
    (60, 8, b"TEXtREAd", ('.mobi', '.azw')),
    (0, 4, b'%PDF', ('.pdf',)),
    (0, 5, b"<?xml", ('.fb2', )),
    (0, 8, b"\xef\xbb\xbf<?xml", ('.fb2',)),
    (0, 4, b'PK\x03\x04', ('.epub', '.xps')),
    (0, 4, b'PK\x05\x06', ('.epub', '.xps')),
    (0, 4, b'PK\x07\x08', ('.epub', '.xps')),)
MAGIC = lambda f: tuple(cmp for off, n, magic, ext in MAGICS if (
    (True if ext is None else pathlib.Path(f).suffix in ext) and
        pathlib.Path(f).read_bytes()[off:off+n] == magic))


def is_mupdffile(path_in: typing.Union[pathlib.Path, str]) -> bool:
    return bool(MAGIC(path_in))

# def is_mupdffile(path_in: typing.Union[pathlib.Path, str]) -> bool:
#     """Check if the file can be opened by PyMuPDF."""
#     path_in = pathlib.Path(path_in)
#     if not path_in.is_file():
#         return False
#     try:
#         with pymupdf.open(path_in) as doc:
#             return doc.page_count > 0
#     except Exception as _:
#         return False


# -----------------------------------------------------------------------------
# MuPdfInfo (PyMuPDF equivalent to zipfile.ZipInfo API)
# -----------------------------------------------------------------------------
class MuPdfInfo(pymupdf.Page):
    """Mimics zipfile.ZipInfo for a single rendered document page."""

    def __init__(self, info_in: pymupdf.Page,
                 filetype_in: typing.Union[str, None] = None,
                 name_in: typing.Union[pathlib.Path, str] = None):
        if isinstance(info_in, pymupdf.Page):
            super().__init__(page=info_in.this, document=info_in.parent)
            self.__info = {
                'info': info_in,
                "file": name_in,
                "data": b"",
                "type": filetype_in or '.pdf'
            }

            # Set the values.
            self.info = info_in
        else:
            raise TypeError(
                f"Error: Invalid Info: expected pymupdf.Page, "
                f"but got {type(info_in).__name__}")

    @property
    def info(self) -> pymupdf.Page:
        return self.__info["info"]

    @info.setter
    def info(self, info_in: pymupdf.Page):
        if isinstance(info_in, pymupdf.Page):
            self.__info["info"] = info_in
            self.__info["file"] = self.__page_name(info_in)
            self.__info["data"] = self.__extract_image(info_in)
        else:
            raise ValueError(
                f"Invalid Item: {type(info_in).__name__}")

    @property
    def index(self) -> int:
        return self.__info["info"].number

    @property
    def data(self) -> bytes:
        return self.__info["data"]

    @property
    def filename(self) -> str:
        return self.__info["file"]

    @property
    def text(self) -> str:
        return self.__info["data"].decode("utf-8")

    @property
    def file_size(self) -> int:
        return len(self.__info["data"])

    @property
    def compress_size(self) -> int:
        return self.file_size

    @property
    def CRC(self) -> int:
        return zlib.crc32(self.__info["data"])

    def is_dir(self) -> bool:
        return False

    def is_file(self) -> bool:
        return True

    @property
    def is_cover(self) -> bool:
        if self.__info["type"] in ('.epub',):
            keys, html = ((
                r'class="cover"',
                r'id="cover"',
                r'epub:type="cover"',
                r'role="cover"'),
                self.info.get_text('html').lower())

            # 1. Filter out deep pages immediately
            if self.index != 0:
                return False
            else:
                # Check for specific image markers or metadata indicators
                # A true cover usually has an image block and minimal to
                # no text blocks. Otherwise, search for the html tags.
                return ((self.info.get_image_info(xrefs=True) and
                        len(self.info.get_text("blocks")) <= 2) or
                        any(k for k in keys if k in html))

        else:
            return self.index == 0

    def __page_name(self, info_in: pymupdf.Page):
        if self.__info['file'] is not None:
            return self.__info['file']
        name = info_in.parent.metadata.get('title', None)
        if name not in (None, ""):
            return f"{name}_{info_in.number:0>4}.png"
        name = info_in.parent.name
        if name not in (None, ""):
            return f"{pathlib.Path(name).stem}_{info_in.number:0>4}.png"
        else:
            return f"page_{info_in.number:0>4}.png"

    def __extract_image(self, info_in: pymupdf.Page) -> bytes:
        if self.__info["type"] == '.pdf':
            return info_in.get_pixmap(
                matrix=pymupdf.Matrix(1.5, 1.5)).tobytes("png")
        elif self.__info["type"] in ('.epub', '.mobi'):
            images = [
                b.get("image") for b in
                info_in.get_text("dict").get("blocks", []) if (
                        b.get("type") == 1)]
            # Only trim pages with a single image and no text.
            # if len(images) == 1 and not self.info.get_text().strip():
            if self.is_cover and len(images) == 1:
                return pymupdf.Pixmap(images[0]).tobytes()
            else:
                return info_in.get_pixmap(dpi=300).tobytes('png')
        else:
            return info_in.get_pixmap(dpi=300).tobytes('png')


# -----------------------------------------------------------------------------
# MuPdfFile (pymupdf wrapper matching zipfile.ZipFile API)
# -----------------------------------------------------------------------------
class MuPdfFile(pymupdf.Document):
    """
    Wraps a PyMuPDF document (PDF, EPUB, XPS, etc.) with a zipfile.ZipFile-like API.
    Each page is exposed as a virtual image file (e.g. 'page_0001.png').
    """

    def __init__(self, file_in: typing.Union[pathlib.Path, str], **kwargs_in):
        progress = kwargs_in.pop('progress') if 'progress' in kwargs_in.keys() else None
        if isinstance(file_in, (str, pathlib.Path, types.NoneType)):
            self.__file, self.__info, self.__type, self.__mode = (
                pathlib.Path(file_in), {}, pathlib.Path(file_in).suffix,
                kwargs_in.pop("mode") if "mode" in kwargs_in.keys() else "r")
            if self.__file.exists():
                super().__init__(file_in, **kwargs_in)
            else:
                raise ValueError(
                    f"Error: {file_in} doesn't exist.")
        else:
            raise TypeError(
                f"Invalid File: {type(file_in).__name__}")

        # Reflow the document to the size of the cover.
        self.__reflow()

        # Process the pages.
        cover = self.__get_cover()
        pages = list(super().pages()) if cover is None else [cover] + list(super().pages())
        if progress is not None:
            progress.title(f"Loading: {self.file.name}...")
            progress.max = len(pages) + 1
        for page in pages:
            if progress is not None:
                progress.text = f"Opening Page: {page.number} of {len(pages)}..."
            info = MuPdfInfo(page, self.__type)
            self.__info[info.filename] = info
            if progress is not None:
                progress.progress()

    @property
    def file(self) -> pathlib.Path:
        return pathlib.Path(self.name)

    @property
    def type(self) -> str:
        return self.__type

    @property
    def title(self) -> str:
        try:
            return self.metadata["title"]
        except KeyError as _:
            return ""

    @property
    def author(self) -> str:
        try:
            return self.metadata["author"]
        except KeyError as _:
            return ""

    @property
    def pages(self) -> typing.Iterator[MuPdfInfo]:
        return iter(self.__info.values())

    def extractall(self, path_in: pathlib.Path = None):
        path_in = path_in if path_in is not None else (
                self.__file.parent / self.__file.stem)
        path_in.mkdir(parents=True, exist_ok=True)
        for path, info in [(path_in / i.filename, i) for i in self.infolist()]:
            print(f"Extracting: {path_in / path}...")
            self.save(info, path)

    def read(self, name_in: typing.Union[str, MuPdfInfo]) -> bytes:
        """
        Render the requested page and return raw image bytes (PNG/JPEG).

        """
        return self.getinfo(name_in).data

    def open(self, info_in: typing.Union[str, pathlib.Path, MuPdfInfo]) -> io.BytesIO:
        if isinstance(info_in, MuPdfInfo):
            return io.BytesIO(info_in.data)
        elif isinstance(info_in, (str, pathlib.Path)):
            try:
                return io.BytesIO(self.getifo(imfo_in).data)
            except AttributeError as _:
                raise FileNotFoundError(
                    f"Failed To File: {info_in}")
        else:
            raise ValueError(
                f"Invalid Info: {type(info_in).__name__}")

    def save(self, info_in: MuPdfInfo, file_in: pathlib.Path):
        file_in.parent.mkdir(parents=True, exist_ok=True)
        file_in.write_bytes(info_in.data)

    def namelist(self) -> list[str]:
        """Return a list of virtual page filenames in reading order."""
        return list(self.__info.keys())

    def infolist(self) -> list[MuPdfInfo]:
        """Return a list of MuPDFInfo objects for all pages."""
        return list(self.__info.values())

    def infodict(self) -> dict[str, MuPDFInfo]:
        """Return a dict mapping virtual filenames to MuPDFInfo objects."""
        return self.__info

    def getinfo(self, name_in: typing.Union[str, MuPdfInfo]) -> MuPdfInfo:
        """Return the MuPDFInfo object for a given virtual page filename."""
        name_in = name_in.filename if isinstance(
            name_in, MuPdfInfo) else f'{name_in}'
        return self.__info[name_in]

    def writestr(self, info_in: typing.Union[str, MuPdfInfo], data_in: bytes):
        """
        Write a file into the archive from a string or bytes payload.
        Mimics zipfile.ZipFile.writestr()

        :param info_in:
        :param data_in:
        """
        if self.__mode not in ('w', 'wb'):
            raise RuntimeError(
                "EPub opened in read mode")
        else:
            pass
        file_in = info_in.filename if isinstance(info_in, EPubInfo) else info_in

    def extract(self, name_in: typing.Union[str, MuPdfInfo],
                path_in: typing.Union[pathlib.Path, str, None] = None) -> str:
        """Render a single page to disk and return the extracted file path."""
        name_in = self.getinfo(name_in)
        path_in = pathlib.Path(path_in) if (
                path_in is not None) else pathlib.Path.cwd()
        path_in.mkdir(parents=True, exist_ok=True)
        (path_in / name_in.filename).write_bytes(name_in.data)
        return f'{path_in / name_in.filename}'

    def extractall(self, path_in: typing.Union[pathlib.Path, str, None] = None,
        members_in: typing.Union[typing.Iterable[typing.Union[str, MuPDFInfo]], None] = None):
        """Render all (or selected) pages to disk."""
        path_in = pathlib.Path(path_in) if (
                path_in is not None) else pathlib.Path.cwd()
        path_in.mkdir(parents=True, exist_ok=True)
        members_in = members_in if members_in is not None else list(
            self.__info.values())
        for member in members_in:
            self.extract(member, path_in)

    def __reflow(self):
        if self.is_reflowable:
            page = self.__get_cover()
            page = list(super().pages())[0] if page is None else page
            images = page.get_images()
            if images:
                # Attempt to re-flow the document to the size of the
                # cover image at index 0.
                bbox = images[0]["bbox"]
                # rect = pymupdf.Rect(self.margins())
                self.layout(#rect=rect,
                    width=(bbox[2] - bbox[0]),
                    height=(bbox[3] - bbox[1]))

    def __get_cover(self) -> typing.Union[pymupdf.Page, None]:
        if self.__type == '.epub':
            return self.__get_epub_cover()
        elif self.__type == '.mobi':
            return self.__get_pdb_cover()
        else:
            return None

    def __get_pdb_cover(self):
        data = self.__file.read_bytes()
        num_records = struct.unpack(">H", data[76:78])[0]
        offsets = [
            struct.unpack(">I", data[78 + i * 8: 82 + i * 8])[0]
            for i in range(num_records)
        ]
        offsets.append(len(data))
        rec0 = data[offsets[0]: offsets[1]]

        # Bit 6 (0x40) indicates an EXTH metadata block is present
        if not (struct.unpack(">I", rec0[128:132])[0] & 0x40):
            return None
        exth_start = 16 + struct.unpack(">I", rec0[20:24])[0]
        if rec0[exth_start: exth_start + 4] != b"EXTH":
            return None

        exth_count, pos = (struct.unpack(
            ">I", rec0[exth_start + 8: exth_start + 12])[0],
                exth_start + 12)
        first_image_index = struct.unpack(">I", rec0[108:112])[0]
        for _ in range(exth_count):
            rec_type, rec_len = struct.unpack(">II", rec0[pos: pos + 8])
            if rec_type == 201:  # 201 = CoverOffset
                cover_offset = struct.unpack(
                    ">I", rec0[pos + 8: pos + 12])[0]
                target_rec = first_image_index + cover_offset
                if target_rec < num_records:
                    return pymupdf.open(
                        stream=data[
                            offsets[target_rec]:
                            offsets[target_rec + 1]])[0]
            pos += rec_len
        return None

    def __get_epub_cover(self) -> typing.Union[pymupdf.Page, None]:
        with zipfile.ZipFile(self.__file, 'r') as z:
            # 1. Find the path to the .opf package file via container.xml
            opf_path = pathlib.Path(xml.etree.ElementTree.fromstring(
                z.read("META-INF/container.xml")).find(
                ".//{*}rootfile").attrib["full-path"])
            try:
                opf = xml.etree.ElementTree.fromstring(z.read(f'{opf_path}'))
            except KeyError as _:
                print(f'Failed gto open OPF: {opf_path}')
                return None

            # Method A: EPUB 3 standard (item with properties="cover-image")
            try:
                cover = opf.find(".//{*}manifest/{*}item[@properties='cover-image']").attrib["href"]
            except (AttributeError, KeyError) as _:
                # Method B: EPUB 2 standard (<meta name="cover" content="cover-id"/>)
                try:
                    cover_id = opf.find(".//{*}metadata/{*}meta[@name='cover']").attrib.get("content")
                    cover = opf.find(f".//{{*}}manifest/{{*}}item[@id='{cover_id}']").attrib["href"]
                except (AttributeError, KeyError) as _:
                    cover = None

            if cover is not None:
                # Create and return the pymupdf.Page
                return pymupdf.open(
                    stream=z.read((opf_path.parent / cover).as_posix()),
                    filetype=pathlib.Path(cover).suffix.lstrip("."))[0]
            else:
                return None

    def close(self):
        if self.__doc.is_closed:
            self.__doc.close()

    def __enter__(self) -> 'MuPdfFile':
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        self.close()
        return False
