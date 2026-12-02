#!/usr/bin/env python3
import struct, ctypes, enum, io, typing, types, os, zlib
from dataclasses import dataclass


class ByteStream(io.BytesIO):
    def __init__(self, data_in: bytes):
        try:
            super().__init__(data_in)
        except Exception as error:
            raise TypeError(
                f"Error: Invalid Data: {type(data_in).__name__}"
            ) from error

    def __sizeof__(self) -> int:
        return self.getbuffer().nbytes

    def __len__(self) -> int:
        return self.__sizeof__() - self.tell()

    def __getitem__(self, index_in: typing.Union[int, slice]) -> typing.Union[int, bytes]:
        if isinstance(index_in, int):
            if index_in < 0:
                return self.getvalue()[self.__sizeof__() + index_in]
            return self.getvalue()[self.tell() + index_in]

        elif isinstance(index_in, slice):
            if index_in.step is not None:
                raise ValueError(
                    "Stepped slicing is not supported")

            start = self.tell() + (index_in.start or 0)
            stop = self.tell() + (len(self) if index_in.stop is None else index_in.stop)

            if stop > self.__sizeof__():
                raise IndexError(
                    "Slice exceeds remaining stream length")

            self.seek(stop)
            return self.getvalue()[start:stop]

        else:
            raise TypeError(
                f"Invalid index type: "
                f"{type(index_in).__name__}")

    def __iter__(self) -> typing.Iterator[int]:
        return (b[0] for b in iter(lambda: self.read(1), b""))


# -------------------------------------------------------------------------
# Data Types (Byte, 16-, 32-, 64- bit unsigned integer in little endian format.)
# -------------------------------------------------------------------------
class VInt(bytearray):
    """
    Variable length integer. Can include one or more bytes, where lower 7
    bits of every byte contain integer data and highest bit in every byte
    is the continuation flag. If highest bit is 0, this is the last byte
    in sequence. So first byte contains 7 least significant bits of
    integer and continuation flag. Second byte, if present, contains next
    7 bits and so on.
    Currently RAR format uses vint to store up to 64 bit integers,
    resulting in 10 bytes maximum. This value may be increased in the
    future if necessary for some reason.
    Sometimes RAR needs to pre-allocate space for vint before knowing its
    exact value. In such situation it can allocate more space than really
    necessary and then fill several leading bytes with 0x80 hexadecimal,
    which means 0 with continuation flag set.
    """

    def __init__(self, data_in: ByteStream):
        super().__init__()
        for i, byte in enumerate(data_in):
            if i >= 10:
                raise OverflowError(
                    "RAR5 vint cannot exceed 10 bytes (64 bits)")
            self.append(byte)
            if not (byte & 0x80):
                break

    @property
    def value(self) -> int:
        result = 0
        for i, byte in enumerate(self):
            result |= (byte & 0x7F) << (7 * i)
        return result

    def bit(self, bit_in: int) -> bool:
        return bool(self.value & (1 << bit_in))

    def __int__(self) -> int:
        return self.value


class Byte(ctypes.c_ubyte):
    def __init__(self, data_in: ByteStream):
        super().__init__(struct.unpack("<B", data_in[:1])[0])

    def bit(self, bit_in: int) -> bool:
        return bool(self.value & (0x01 << bit_in))

    def __len__(self):
        return ctypes.sizeof(self)

    def __int__(self) -> int:
        return self.value


class UInt16(ctypes.c_uint16):
    def __init__(self, data_in: ByteStream):
        super().__init__(struct.unpack("<H", data_in[:2])[0])

    def bit(self, bit_in: int) -> bool:
        return bool(self.value & (0x0001 << bit_in))

    def __len__(self):
        return ctypes.sizeof(self)

    def __int__(self) -> int:
        return self.value


class UInt32(ctypes.c_uint32):
    def __init__(self, data_in: ByteStream):
        super().__init__(struct.unpack("<L", data_in[:len(self)])[0])

    def bit(self, bit_in: int) -> bool:
        return bool(self.value & (0x00000001 << bit_in))

    def __len__(self):
        return ctypes.sizeof(self)

    def __int__(self) -> int:
        return self.value


class UInt64(ctypes.c_uint64):
    def __init__(self, data_in: ByteStream):
        super().__init__(struct.unpack("<Q", data_in[:8])[0])

    def bit(self, bit_in: int) -> bool:
        return bool(self.value & (1 << bit_in))

    def __len__(self):
        return ctypes.sizeof(self)

    def __int__(self) -> int:
        return self.value


class EllipsisData(bytearray):
    def __init__(self, data_in: ByteStream, length_in: int):
        super().__init__(data_in[:length_in])

    @property
    def value(self) -> int:
        result = 0
        for i, byte in enumerate(self):
            result |= (byte & 0xFF) << (8 * i)
        return result

    def __int__(self) -> int:
        return self.value

    def __str__(self) -> str:
        return self.decode('utf-8')




RAR4_SIGNATURE = b"\x52\x61\x72\x21\x1a\x07\x00"

class Rar4BaseHeader(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("head_crc", ctypes.c_uint16),
        ("head_type", ctypes.c_uint8),
        ("head_flags", ctypes.c_uint16),
        ("head_size", ctypes.c_uint16),
    ]

class Rar4FileHeader(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("pack_size", ctypes.c_uint32),
        ("unp_size", ctypes.c_uint32),
        ("host_os", ctypes.c_uint8),
        ("file_crc", ctypes.c_uint32),
        ("ftime", ctypes.c_uint32),
        ("unp_ver", ctypes.c_uint8),
        ("method", ctypes.c_uint8),      # 0x30 = Store (uncompressed), 0x31..0x35 = Compressed
        ("name_size", ctypes.c_uint16),
        ("attr", ctypes.c_uint32),
    ]



 # RAR 5.0 Signature
RAR5_SIGNATURE = b"\x52\x61\x72\x21\x1a\x07\x01\x00"

@dataclass
class ExtraRecord:
    # Size of record data starting from Type.
    size: VInt

    # Record type. Different archive blocks have different associated
    # extra area record types. Read the concrete archive block description
    # for details. New record types can be added in the future, so unknown
    # record types need to be skipped without interrupting an operation.
    class RecordType(enum.IntFlag):
        LOCATOR = FILE_ENCRYPTION = 0x01
        METADATA = FILE_HASH = 0x02
        FILE_VERSION = 0x03
        FILE_REDIRECTION = 0x04
        UNIX_OWNER = 0x05
        SERVICE_DATA = 0x06
    type: RecordType

    def __init__(self, data_in: ByteStream):
        self.size = VInt(data_in)
        self.type = RecordType(VInt(data_in))

    def __len__(self):
        return len(self.size) + len(self.type)


@dataclass
class LocatorRecord:
    """
    Contains positions of different service blocks, so they can be accessed
    quickly, without scanning the entire archive. This record is optional.
    If it is missing, it is still necessary to scan the entire archive to
    verify presence of service blocks.
    """
    header: ExtraRecord

    class LocatorFlags(enum.IntFlag):
        # Quick open record offset is present.
        QUICK_OPEN_OFFEST = 0x0001

        # Recovery record offset is present.
        RECOVERY_RECORD_OFFSET = 0x0002
    flags: LocatorFlags

    # Distance from beginning of quick open service block to beginning of
    # main archive header. Present only if 0x0001 flag is set. If equal to
    # 0, should be ignored. It can be set to zero if preallocated space
    # was not enough to store the resulting offset.
    quick_open_offset: typing.Union[VInt, None] = None  # QUICK_OPEN_OFFSET

    # Distance from beginning of recovery record service block to beginning
    # of main archive header. Present only if 0x0002 flag is set. If equal
    # to 0, should be ignored. It can be set to zero if preallocated space
    # was not enough to store the resulting offset.
    recovery_record_offset: typing.Union[VInt, None] = None  # RECOVERY_RECORD_OFFSET

    def __init__(self, header_in: ExtraRecord, data_in: ByteStream):
        self.header = header_in
        self.flags = LocatorFlags(VInt(data_in))
        self.quick_open_offset = VInt(data_in) if (
                self.flags & LocatorFlags.QUICK_OPEN) else None
        self.recovery_record_offset = VInt(data_in) if (
                self.flags & LocatorFlags.RECOVERY_RECORD) else None

    def __len__(self) -> int:
        return (len(self.header) + (0 if self.quick_open_offset is None else
                 len(self.quick_open_offset)) +
                (0 if self.recovery_record_offset is None else
                 len(self.recovery_record_offset)))


@dataclass
class MetadataRecord:
    """
    Optional record storing archive metadata, which includes archive
    original name and time.
    """
    header: ExtraRecord

    class MetadataFlags(enum.IntFlag):
        # Archive name is present.
        NAME_PRESENT = 0x0001

        # Archive original creation time is present.
        TIME_PRESET = 0x0002

        # Use Unix time if 1, Windows FILETIME if 0.
        USE_UNIX_TIME = 0x0004

        # Defines Unix time as nanoseconds since 1970-01-01 if 1 and as
        # seconds since 1970-01-01 if 0.
        UTC_NANOSECONDS = 0x0008
    flags: MetadataFlags

    # Original archive name length. Present if flag 0x0001 is set.
    name_length: typing.Union[VInt, None] = None

    # Variable length field containing Name length bytes of original
    # archive name in UTF-8 format. Present if flag 0x0001 is set. In
    # general the trailing zero is missing, but if name length is changed
    # while archiving, one or more trailing zeroes can be present as result
    # of size overprovisioning. In this case the name shall be truncated at
    # the first trailing zero. Typically it happens in the first volume in
    # multivolume set.
    #
    # In rare case if initially reserved buffer size is not enough to store
    # the resulting name, the first byte of this buffer is set to zero. It
    # indicates that no name is stored even if its length is set to
    # non-zero.
    name: typing.Union[EllipsisData, None] = None

    # Original archive creation time either in 8 bytes Windows FILETIME
    # format if flag 0x0004 is 0, or in Unix format if 0x0004 is 1. Unix
    # format can be 4 bytes seconds since 1970-01-01 if flag 0x0008 is 0 or
    # 8 bytes nanoseconds since 1970-01-01 if 0x0008 is 1.
    time: typing.Union[UInt32, UInt64, None] = None

    def __init__(self, header_in: ExtraRecord, data_in: ByteStream):
        self.header = header_in
        self.flags = MetadataFlags(VInt(data_in))
        self.name_length = VInt(data_in) if (
                self.flags & MetadataFlags.NAME_LENGTH) else None
        self.name = EllipsisData(data_in, name_length) if (
                self.flags & MetadataFlags.NAME) else None
        if self.flags & MetadataFlags.TIME_PRESENT:
            if self.flags & MetadataFlags.USE_UNIX_TIME:
                if self.flags & MetadataFlags.UTC_NANOSECONDS:
                    self.time = UInt64(data_in)
                else:
                    self.time = UInt32(data_in)
            else:
                self.time = UInt64(data_in)
        else:
            self.time = None

    def __len__(self) -> int:
        return (len(self.header) + len(self.flags) +
                (0 if self.name_length is None else len(self.name_length)) +
                (0 if self.name is None else len(self.name)) +
                (0 if self.time is None else len(self.time)))


@dataclass
class FileEncryptionRecord:
    header: ExtraRecord

    # Version of encryption algorithm. Now only 0 version (AES-256) is supported.
    version: VInt
    class EncryptionFlags(enum.IntFlag):
        # Password check data is present.
        PASSWORD_PRESENT = 0x0001

        # Use tweaked checksums instead of plain checksums.
        # If flag 0x0002 is present, RAR transforms the checksum preserving
        # file or service data integrity, so it becomes dependent on
        # encryption key. It makes guessing file contents based on checksum
        # impossible. It affects both data CRC32 in file header and
        # checksums in file hash record in extra area.
        TWEAKED_CHECKSUM = 0x0002
    flags: EncryptionFlags

    # Binary logarithm of iteration number for PBKDF2 function. RAR can
    # refuse to process KDF count exceeding some threshold. Concrete value
    # of threshold is version dependent.
    kdf_count: UInt8

    # Salt value to set the decryption key for encrypted file.
    salt: EllipsisData # 16 bytes

    # AES-256 initialization vector.
    iv: EllipsisData # 16 bytes

    # Value used to verify the password validity. Present only if 0x0001
    # encryption flag is set. First 8 bytes are calculated using additional
    # PBKDF2 rounds, 4 last bytes is the additional checksum. Together with
    # the standard header CRC32 we have 64 bit checksum to reliably verify
    # this field integrity and distinguish invalid password and damaged
    # data. Further details can be found in UnRAR source code.
    check_value: typing.Union[EllipsisData, None] = None  # 12 bytes

    def __init__(self, header_in: ExtraRecord, data_in: ByteStream):
        self.header = header_in
        self.version = VInt(data_in)
        self.flags = EncryptionFlags(VInt(data_in))
        self.kdf_count = UInt8(data_in)
        self.salt = EllipsisData(data_in, 16)
        self.iv = EllipsisData(data_in, 16)
        self.check = EllipsisData(data_in, 12) if (
                self.flags & EncryptionFlags.PASSWORD_PRESENT) else None

    def __len__(self) -> int:
        return (len(self.header) + len(self.version) + len(self.flags) +
                len(self.kdf_count) + len(self.salt) + len(self.iv) +
                (0 if self.check is None else len(self.check)))

@dataclass
class FileHashRecord:
    header: ExtraRecord

    hash_type: VInt  # 0x00 = BLAKE2sp
    hash_data: EllipsisData  # 32 bytes for BLAKE2sp

    def __init__(self, header_in: ExtraRecord, data_in: ByteStream):
        self.header = header_in
        self.hash_type = VInt(data_in)
        self.hash_data = EllipsisData(data_in, 32)

    def __len__(self) -> int:
        return len(self.header) + len(self.hash_type) + len(self.hash_data)


@dataclass
class FileTimeRecord:
    header: ExtraRecord

    class FileTimeFlags(enum.IntFlag):
        # Time is stored in Unix time_t format if this flags is set and in Windows FILETIME format otherwise
        UNIX_TIME = 0x0001

        # Modification time is present
        MTIME_PRESENT = 0x0002

        # Creation time is present
        CTIME_PRESENT = 0x0004

        # Last access time is present
        ATIME_PRESENT = 0x0008

        # Unix time format with nanosecond precision
        UNIX_NANOSECONDS = 0x0010
    flags: FileTimeFlags

    # Modification time. Present if 0x0002 flag is set. Depending on 0x0001
    # flag can be in Unix time_t or Windows FILETIME format.
    mtime: typing.Union[UInt32, UInt64, None] = None

    # Creation time. Present if 0x0004 flag is set. Depending on 0x0001
    # flag can be in Unix time_t or Windows FILETIME format.
    ctime: typing.Union[UInt32, UInt64, None] = None

    # Last access time. Present if 0x0008 flag is set. Depending on 0x0001
    # flag can be in Unix time_t or Windows FILETIME format.
    atime: typing.Union[UInt32, UInt64, None] = None

    # Nanoseconds added to mtime value. Present if 0x0001, 0x0002 and
    # 0x0010 flags are all set.
    mtime_nsec: typing.Union[UInt32, None] = None

    # Nanoseconds added to ctime value. Present if 0x0001, 0x0004 and
    # 0x0010 flags are all set.
    ctime_nsec: typing.Union[UInt32, None] = None

    # Nanoseconds added to atime value. Present if 0x0001, 0x0008 and
    # 0x0010 flags are all set.
    atime_nsec: typing.Union[UInt32, None] = None

    def __init__(self, header_in: ExtraRecord, data_in: ByteStream):
        self.header = header_in
        self.flags = FileTimeFlags(VInt(data_in))
        __T = UInt32 if self.flags & FileTimeFlags.UNIX_TIME else UInt64
        self.mtime = __T(data_in) if flags & FileTimeFlags.MTIME_PRESENT else None
        self.ctime = __T(data_in) if flags & FileTimeFlags.CTIME_PRESENT else None
        self.atime = __T(data_in) if flags & FileTimeFlags.ATIME_PRESENT else None
        if self.flags & (FileTimeFlags.UNIX_NANOSECONDS | FileTimeFlags.UNIX_TIME):
            self.mtime_nsec = UInt32(data_in) if (
                    self.flags & FileTimeFlags.MTIME_PRESENT) else None
            self.ctime_nsec = UInt32(data_in) if (
                    self.flags & FileTimeFlags.CTIME_PRESENT) else None
            self.atime_nsec = UInt32(data_in) if (
                    self.flags & FileTimeFlags.ATIME_PRESENT) else None

    def __len__(self) -> int:
        return (len(self.header) + len(self.flags) +
                (0 if self.mtime is None else len(self.mtime)) +
                (0 if self.ctime is None else len(self.ctime)) +
                (0 if self.atime is None else len(self.atime)) +
                (0 if self.mtime_nsec is None else len(self.mtime_nsec)) +
                (0 if self.ctime_nsec is None else len(self.ctime_nsec)) +
                (0 if self.atime_nsec is None else len(self.atime_nsec)))

@dataclass
class FileVersionRecord:
    header: ExtraRecord

    # No file version flags are defined yet, so it is set to 0.
    flags: VInt = VInt(b'\0')

    # File version number.
    version_number: VInt = VInt(b'\0')

    def __init__(self, header_in: ExtraRecord, data_in: ByteStream):
        self.header = header_in
        self.flags = VInt(data_in)
        self.version_number = VInt(data_in)

    def __len__(self) -> int:
        return len(self.header) + len(self.flags) + len(self.version_number)


@dataclass
class FileRedirectionRecord:
    """
    This record is used in archives created with -ver switch.
    """
    header: ExtraRecord

    class RedirectionType(enum.IntEnum):
        # Unix symlink
        UNIX_SYMLINK = 0x0001

        # Windows symlink
        WINDOWS_SYMLINK = 0x0002

        # Windows junction
        WINDOWS_JUNCTION = 0x0003

        # Hard link
        HARD_LINK = 0x0004

        # File copy
        FILE_COPY = 0x0005
    redirection_type: RedirectionType

    class RedirectionFlags(enum.IntFlag):
        # Link target is directory
        TARGET_DIRECTORY = 0x0001
    flags: RedirectionFlags

    # Length of link target name
    name_length: VInt

    # Link target name in UTF-8 format without trailing zero
    name: EllipsisData

    def __init__(self, header_in: ExtraRecord, data_in: ByteStream):
        self.header = header_in
        self.redirection_type = RedirectionType(VInt(data_in))
        self.flags = RedirectionFlags(VInt(data_in))
        self.name_length = VInt(data_in)
        self.name = EllipsisData(data_in, name_length)

    def __len__(self) -> int:
        return (len(self.header) + len(self.redirection_type) + len(self.flags) +
                len(self.name_length) + len(self.name))


@dataclass
class UnixOwnerRecord:
    header: ExtraRecord

    class UnixOwnerFlags(enum.IntFlag):
        # User name string is present
        UNAME_PRESENT = 0x0001

        # Group name string is present
        GNAME_PRESENT = 0x0002

        # Numeric user ID is present
        UID_PRESENT = 0x0003

        # Numeric group ID is present
        GID_PRESENT = 0x0004
    flags: UnixOwnerFlags

    # Length of owner user name. Present if 0x0001 flag is set.
    user_name_length: typing.Union[VInt, None] = None
    user_name: typing.Union[EllipsisData, None] = None
    group_name_length: typing.Union[VInt, None] = None
    group_name: typing.Union[EllipsisData, None] = None
    uid: typing.Union[VInt, None] = None
    gid: typing.Union[VInt, None] = None

    def __init__(self, header_in: ExtraRecord, data_in: ByteStream):
        header = header_in
        flags = UnixOwnerFlags(VInt(data_in))
        uname_length = VInt(data_in) if flags & UnixOwnerFlags.UNAME_PRESENT else None
        uname = EllipsisData(data_in, uname_length) if UnixOwnerFlags.UNAME_PRESENT else None
        gname_length = VInt(data_in) if flags & UnixOwnerFlags.GNAME_PRESENT else None
        gname = EllipsisData(data_in, gname_length) if flags & UnixOwnerFlags.GNAME_PRESENT else None
        uid = VInt(data_in) if flags & UnixOwnerFlags.UID_PRESENT else None
        gid = VInt(data_in) if flags & UnixOwnerFlags.GID_PRESENT else None

    def __len__(self) -> int:
        return (len(header) + len(flags) +
                (0 if uname_length is None else len(uname_length)) +
                (0 if uname is None else len(uname)) +
                (0 if gname_length is None else len(gname_length)) +
                (0 if gname is None else len(gname)) +
                (0 if uid is None else len(uid)) +
                (0 if gid is None else len(gid)))

@dataclass
class ServiceDataRecord:
    header: ExtraRecord
    data: bytes

@dataclass
class QuickOpenHeader:
    """
    Structure stored inside the QO service header's data area.

    Optional header storing the quick open record. Contains QO identifier
    in file name field. Placed after all file headers, but before the
    recovery record and end of archive header. It is possible to locate
    the quick open header with locator record in main archive header. Quick
    open record data is stored immediately after the quick open header. RAR
    does not use compression for quick open data, so packed and unpacked
    data sizes in header are equal and they both define the quick open data
    size. Compression method in header is set to 0. Quick open data is the
    array consisting of data cache structures. Every data cache structure
    stores a portion of archived data and has the following format:

    Normally RAR uses the quick open data to store copies of file and
    service headers. It can store either all headers or only a part of
    them. If required header is missing in quick open data or if structure
    CRC32 is invalid, data are read from its original archive position.
    Using the quick open data is optional. You can skip it completely and
    read only standard archive headers. But it is important to use the
    same access pattern when reading file names to display them to user
    and to extract files. Otherwise it would be possible to see one file
    name and extract another in case the quick open data and real archive
    data are intentionally created different. It could introduce a
    security threat. So if you use the quick open data when displaying
    the archive contents, use it when extracting. If you do not use it
    when displaying the archive contents, do not use it when extracting.
    """
    # CRC32 of structure data starting from Structure size field.
    structure_crc32: UInt32

    # Size of structure data starting from Flags field. This field must not
    # be longer than 3 bytes in current implementation, resulting in 2 MB
    # maximum size.
    structure_size: VInt

    # Currently set to 0.
    flags: VInt

    # Offset from beginning of quick open header to beginning of archive
    # data cached in current structure. We can use this value to calculate
    # the absolute position of archived data stored the current structure.
    # It is guaranteed that absolute archive positions referred by data
    # cache structures are always growing when going from beginning of
    # structure array to end.
    offset: VInt

    # Size of archive data stored in the current structure.
    data_size: VInt

    # Archive data stored in the current structure.
    data: EllipsisData

    def __init__(self, data_in: ByteStream):
        structure_crc32 = UInt32(data_in)
        scructure_size = VInt(data_in)
        flags = VInt(data_in)
        offset = VInt(data_in)
        data_size = VInt(data_in)
        data = EllipsisData(data_in, data_size)

    def __len__(self) -> int:
        return (len(structure_crc32) + len(flags) +
                len(offset) + len(data_size) + len(data))



# -------------------------------------------------------------------------
# Block Headers
# -------------------------------------------------------------------------
@dataclass
class BlockHeader:
    # CRC32 of header data starting from Header size field and up to and
    # including the optional extra area.
    crc: UInt32

    # Size of header data starting from Header type field and up to and
    # including the optional extra area. This field must not be longer
    # than 3 bytes in current implementation, resulting in 2 MB maximum
    # header size.
    size: VInt

    # Type of archive header.
    class HeaderType(enum.IntEnum):
        #  Main archive header.
        MAIN = 1

        # File header.
        FILE = 2

        # Service header.
        SERVICE = 3

        # Archive encryption header.
        ENCRYPTION = 4

        # End of archive header.
        END_OF_ARCHIVE = 5
    type: HeaderType

    # Flags common for all headers
    class HeaderFlags(enum.IntFlag):
        # Extra area is present in the end of header.
        EXTRA_AREA = 0x0001

        # Data area is present in the end of header.
        DATA_AREA = 0x0002

        # Blocks with unknown type and this flag must be skipped when
        # updating an archive.
        SKIP_IF_UNKNOWN = 0x0004

        # Data area is continuing from previous volume.
        SPLIT_BEFORE = 0x0008

        # Data area is continuing in next volume.
        SPLIT_AFTER = 0x0010

        # Block depends on preceding file block.
        DEPENDS_ON_PREV = 0x0020

        # Preserve a child block if host block is modified.
        PRESERVE_CHILD = 0x0040
    flags: HeaderFlags

    # Size of extra area. Optional field, present only if 0x0001 header
    # flag is set.
    extra_size: typing.Union[VInt, None] = None

    # Size of data area. Optional field, present only if 0x0002 header flag
    # is set.
    data_size: typing.Union[VInt, None] = None


    def __init__(self, data_in: ByteStream):
        self.crc = UInt32(data_in)
        self.size = VInt(data_in)
        self.type = HeaderType(VInt(data_in))
        self.flags = HeaderFlags(VInt(data_in))
        self.extra_size = VInt(data_in) if flags & HeaderFlags.EXTRA_AREA else None
        self.data_size = VInt(data_in) if flags & HeaderFlags.DATA_AREA else None

    def __len__(self) -> int:
        return (len(self.crc) + len(self.size) + len(self.type) + len(self.flags) +
                0 if self.extra_size is None else len(self.extra_size) +
                0 if self.data_size is None else len(self.data_size))


@dataclass
class MainArchiveHeader:
    header: BlockHeader

    class ArchiveFlags(enum.IntFlag):
        # Volume. Archive is a part of multivolume set.
        VOLUME = 0x0001

        # Volume number field is present. This flag is present in all
        # volumes except first.
        VOLUME_NUMBER = 0x0002

        # Solid archive.
        SOLID = 0x0004

        # Recovery record is present.
        RECOVERY_RECORD = 0x0008

        # Locked archive.
        LOCKED = 0x0010
    archive_flags: ArchiveFlags

    # Optional field, present only if 0x0002 archive flag is set. Not
    # present for first volume, 1 for second volume, 2 for third and
    # so on.
    volume_number: typing.Union[VInt, None] = None

    # Optional area containing additional header fields, present only if
    # 0x0001 header flag is set.
    extra_records: typing.Union[typing.List[typing.Union[
        LocatorRecord, MetadataRecord]], None] = None

    def __init__(self, header_in: BlockHeader, data_in: ByteStream):
        self.header = header_in
        self.archive_flags = ArchiveFlags(VInt(data_in))
        self.volume_number = VInt(data_in) if (
                self.archive_flags & ArchiveFlags.VOLUME_NUMBER) else None
        self.extra_records = None

    def __len__(self) -> int:
        return (len(self.header) + len(self.archive_flags) +
               (0 if self.volume_number is None else len(self.volume_number)))


@dataclass
class FileOrServiceHeader:
    header = BlockHeader

    # Flags specific for these header types:
    class FileFlags(enum.IntFlag):
        # Directory file system object (file header only).
        DIRECTORY = 0x0001

        # Time field in Unix format is present.
        UNIX_TIME = 0x0002

        # CRC32 field is present.
        CRC32_PRESENT = 0x0004

        # Unpacked size is unknown.
        # If flag 0x0008 is set, unpacked size field is still present, but
        # must be ignored and extraction must be performed until reaching
        # the end of compression stream. This flag can be set if actual
        # file size is larger than reported by OS or if file size is
        # unknown such as for all volumes except last when archiving from
        # stdin to multivolume archive.
        UNPACKED_SIZE_UNKNOWN = 0x0008
    file_flags: FileFlags

    # Unpacked file or service data size.
    unpacked_size: VInt

    # Operating system specific file attributes in case of file header.
    # Might be either used for data specific needs or just reserved and
    # set to 0 for service header.
    attributes: VInt

    #  File modification time in Unix time format. Optional, present if
    #  0x0002 file flag is set.
    mtime: typing.Union[UInt32, None]

    # CRC32 of unpacked file or service data. For files split between
    # volumes it contains CRC32 of file packed data contained in current
    # volume for all file parts except the last. Optional, present if
    # 0x0004 file flag is set.
    data_crc32: typing.Union[UInt32, None]

    class CompressionInfo(VInt):
        class CompressionMethod(enum.IntFlag):
            UNCOMPRESSED = 0

        def __init__(self, data_in: ByteStream):
            super().__init__(data_in)

        @property
        def version(self) -> int:
            """
            Lower 6 bits (0x003f mask) contain the version of compression
            algorithm, resulting in possible 0 - 63 values. Currently
            values 0 and 1 are possible. Version 0 archives can be
            unpacked by RAR 5.0 and newer. Version 1 archives can be
            unpacked by RAR 7.0 and newer.
            :return: int
            """
            # Bits 0..5 (0x003F)
            return int(self) & 0x3F >> 0

        @property
        def is_solid(self) -> bool:
            """
            7th bit (0x0040) defines the solid flag. If it is set, RAR
            continues to use the compression dictionary left after
            processing preceding files. It can be set only for file headers
            and is never set for service headers.
            :return: bool
            """
            # Bit 6 (0x0040)
            return self.bit(6)

        @property
        def method(self) -> CompressionMethod:
            """
            Bits 8 - 10 (0x0380 mask) define the compression method.
            Currently only values 0 - 5 are used. 0 means no compression.
            :return: CompressionMethod
            """
            # Bits 7..9 (0x0380) >> 7 (0 = uncompressed, 1..5 = compressed)
            return CompressionMethod((int(self) & 0x380) >> 7)

        @property
        def min_dict_size(self) -> int:
            """
            Bits 11 - 15 (0x7c00) specify the minimum dictionary size
            required to extract data. If we define these bits as N, the
            dictionary size is 128 KB * 2^N. So value 0 means 128 KB, 1 -
            256 KB, ..., 15 - 4096 MB, ..., 19 - 64 GB. 23 means 1 TB,
            which is the theoretical maximum allowed by this field. Actual
            compression and decompression implementation might have a
            lower limit. Values above 15 are used only if compression
            algorithm version is 1.
            :return: int
            """
            # Bits 10..14 (0x7C00) (+ v1 fractional bits 15..19)
            return (int(self) & 0x7C00) >> 10
    compression: typing.Union[CompressionInfo, None]

    # Type of operating system used to create the archive.
    class OSType(enum.IntFlag):
        WINDOWS = 0x0000
        UNIX = 0x0001
    host_os: OSType

    # File or service header name length.
    name_length: VInt

    # Variable length field containing Name length bytes in UTF-8 format
    # without trailing zero. For file header this is a name of archived
    # file. Forward slash character is used as the path separator both
    # for Unix and Windows names. Backslashes are treated as a part of
    # name for Unix names and as invalid character for Windows file names.
    # Type of name is defined by Host OS field. If Unix file name contains
    # any high ASCII characters which cannot be correctly converted to
    # Unicode and UTF-8, we map such characters to to 0xE080 - 0xE0FF
    # private use Unicode area and insert 0xFFFE Unicode non-character to
    # resulting string to indicate that it contains mapped characters,
    # which need to be converted back when extracting. Concrete position
    # of 0xFFFE is not defined, we need to search the entire string for it.
    # Such mapped names are not portable and can be correctly unpacked only
    # on the same system where they were created.
    #
    # For service header this field contains a name of service header. Now
    # the following names are used:
    # 'CMT'	Archive comment
    # 'QO'	Archive quick open data
    # 'ACL'	NTFS file permissions
    # 'STM'	NTFS alternate data stream
    # 'RR'	Recovery record
    name: EllipsisData

    # Optional area containing additional header fields, present only if
    # 0x0001 header flag is set.
    extra: typing.Union[typing.List[typing.Union[
        FileEncryptionRecord, FileHashRecord, FileTimeRecord,
        FileVersionRecored, RedirectionRecord, UnixOwnerRecord,
        ServiceData]], None] = None

    # Optional data area, present only if 0x0002 header flag is set. Store
    # file data in case of file header or service data for service header.
    # Depending on the compression method value in Compression information
    # can be either uncompressed (compression method 0) or compressed.
    data: typing.Union[VInt, None] = None

    def __init__(self, header_in: BlockHeader, data_in: ByteStream):
        self.header = header_in
        self.file_flags = FileFlags(VInt(data_in))
        self.unpacked_size = VInt(data_in)
        self.attributes = VInt(data_in)
        self.mtime = UInt32(data_in) if (
                self.file_flags & FileFlags.UNIX_TIME) else None
        self.data_crc32 = UInt32(data_in) if (
                self.file_flags & FileFlags.CRC32_PRESENT) else None
        self.compression = CompressionInfo(data_in)
        self.host_os = OSType(VInt(data_in))
        self.name_length = VInt(data_in)
        self.name = EllipsisData(data_in, name_length)
        if self.header.flags & self.header.HeaderFlags.EXTRA_AREA:
            self.extra =

        if self.header.flags & self.header.HeaderFlags.DATA_AREA:
            self.data =


    def __len__(self) -> int:
        return (len(self.header) + len(self.file_flags) +
                len(self.unpacked_size) + len(self.attributes) +
                (0 if self.mtime is None else len(self.mtime)) +
                (0 if self.data_crc32 is None else len(self.data_crc32)) +
                len(self.compression) + len(self.host_os) + len(self.name))


@dataclass
class ArchiveEncryptionHeader:
    header: BlockHeader

    # Version of encryption algorithm. Now only 0 version (AES-256) is
    # supported.
    encryption_version: VInt

    class EncryptionFlags(enum.IntFlag):
        # Password check data is present.
        PASSWORD_PRESENT = 0x0001
    encryption_flags: EmcryptionFlags

    # Binary logarithm of iteration number for PBKDF2 function. RAR can
    # refuse to process KDF count exceeding some threshold. Concrete value
    # of threshold is a version dependent.
    kdf_count: Byte

    # Salt value used globally for all encrypted archive headers.
    salt: EllipsisData

    # Value used to verify the password validity. Present only if 0x0001
    # encryption flag is set. First 8 bytes are calculated using additional
    # PBKDF2 rounds, 4 last bytes is the additional checksum. Together with
    # the standard header CRC32 we have 64 bit checksum to reliably verify
    # this field integrity and distinguish invalid password and damaged
    # data. Further details can be found in UnRAR source code.
    check_value: typing.Union[EllipsisData, None]

    def __init__(self, header_in: BlockHeader, data_in: ByteStream):
        self.header = header_in
        self.encryption_version = VInt(data_in)
        self.encryption_flags = EmcryptionFlags(VInt(data_in))
        self.kdf_count = Byte(data_in)
        self.salt = EllipsisData(data_in, 16)
        self.check_value = EllipsisData(data_in, 12) if (
                self.encryption_flags & EmcryptionFlags.PASSWORD_PRESENT) else None

    def __len__(self):
        return (len(self.header) + len(self.encryption_version) +
                len(self.encryption_flags) + len(self.kdf_count) +
                len(self.salt) + (0 if self.check_value else len(self.check_value)))


@dataclass
class EndOfArchiveHeader:
    header: BlockHeader

    class EndOfArchiveFlags(enum.IntFlag):
        # Archive is volume and it is not last volume in the se
        NOT_LAST_VOLUME = 0x0001
    end_flags: EndOfArchiveFlags

    def __init__(self, header_in: BlockHeader, data_in: ByteStream):
        self.header = header_in
        self.end_flags = EndOfArchiveFlags(VInt(data_in))

    def __len__(self) -> int:
        return len(self.header) + len(self.end_flags)


class RAR5:
    """
    General archive layout
    * Self-extracting module (optional)
    * RAR 5.0 signature
    * Archive encryption header (optional)
    * Main archive header
    * Archive comment service header (optional)

    * File header 1
    * Service headers (NTFS ACL, streams, etc.) for preceding file (optional).
    ...
    * File header N
    * Service headers (NTFS ACL, streams, etc.) for preceding file (optional).

    * Recovery record (optional).
    * End of archive header.
    """

    def __init__(self, file_in: typing.Union[str, pathlib.Path]):
        self.__file = pathlib.Path(path_in)
        self.__data = self.__file.read_bytes()


    def extract_stored_file(self, file_hdr: FileOrServiceHeader, output_dir: str):
        comp_method = file_hdr.compression.method
        if comp_method != 0:
            raise NotImplementedError(
                f"Cannot unpack compressed method {comp_method} "
                f"in pure Python (only Method 0 / Store).")

        # Verify CRC32 checksum if present
        if file_hdr.data_crc32 is not None:
            actual_crc = zlib.crc32(file_hdr.data) & 0xFFFFFFFF
            if actual_crc != file_hdr.data_crc.value:
                raise ValueError(f"CRC mismatch for {file_hdr.name}")

        # Prevent path traversal vulnerabilities (e.g., "../../evil.txt")
        safe_path = os.path.normpath(os.path.join(output_dir, file_hdr.name))
        if not safe_path.startswith(os.path.abspath(output_dir)):
            raise ValueError(f"Unsafe archive path detected: {file_hdr.name}")

        if file_hdr.file_flags & file_hdr.FileFlags.DIRECTORY:
            os.makedirs(safe_path, exist_ok=True)
        else:
            os.makedirs(os.path.dirname(safe_path), exist_ok=True)
            with open(safe_path, "wb") as out_f:
                out_f.write(file_hdr.data)





