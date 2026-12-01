#!/usr/bin/env python3
import subprocess, sys, pathlib, shutil
sys.path.append(f"{pathlib.Path(__file__).parent.parent.parent.parent}")
from comicutils.books.libarch import LibArchFile, LibArchInfo
from comicutils.utils import require
require({
    'rarfile': ('rarfile', 'rarfile'),
    # "rarfile": ("unrar.cffi.rarfile", "unrar2-cffi")
    }, __name__)
# <<< --------------------------- ENG IMPORTS ---------------------------- >>>


# -----------------------------------------------------------------------------
# Magic Numbers
# -----------------------------------------------------------------------------
MAGICS = (
    (0, 7, b'Rar!\x1A\x07\x00', None),
    (0, 8, b'Rar!\x1A\x07\x01\x00', None))
MAGIC = lambda f: tuple(cmp for off, n, magic, ext in MAGICS if (
    (True if ext is None else pathlib.Path(f).suffix in ext) and
        pathlib.Path(f).read_bytes()[off:off+n] == magic))


def is_rarfile(path_in: pathlib.Path | str) -> bool:
    return bool(MAGIC(path_in))


# -----------------------------------------------------------------------------
# RarInfo
# -----------------------------------------------------------------------------
# Define RarInfo Class in this module.
RarInfo = LibArchInfo

# !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
# rarfile from unrar.cffi and rarfile dont work, or dont work well
# !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
#RarInfo = rarfile.RarInfo



# -----------------------------------------------------------------------------
# RarFile
# -----------------------------------------------------------------------------
RarFile = LibArchFile


# !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
# rarfile from unrar.cffi and rarfile dont work, or dont work well
# !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
# class RarFile(rarfile.RarFile):
#     __RAR = ('rar' if (
#         sys.platform.startswith('linux')) else
#                  r'C:\Program Files\WinRAR\Rar.exe')
#     __UNRAR = ('unrar' if (
#         sys.platform.startswith('linux')) else
#                r'C:\Program Files\WinRAR\UnRAR.exe')
#     __ECHO = "echo"
#     __APPEND = ".append"
#     __OPTIONS = {
#         "ADD": "u",
#         "CWD": "-w",
#         "DATA_IN": "-si",
#         "DELETE": "d",
#         "NO_PATH": "-ep",
#         "RENAME": "rm",
#         "STORE": "-m5"}
#
#     def __init__(self, file_in: pathlib.Path, **args_in):
#         progress = args_in.pop("progress") if "progress" in args_in.keys() else None
#         self.__file, self.__first_write, self.__mode = (file_in, True,
#             args_in.pop('mode') if 'mode' in args_in.keys() else 'r')
#         if not pathlib.Path(self.__UNRAR).exists():
#             raise rarfile.RarFileError(
#                 "No Tool Present: Please install rar/WinRAR...")
#         else:
#             rarfile.UNRAR_TOOL = self.__UNRAR
#         if not pathlib.Path(self.__RAR).exists():
#             raise rarfile.RarFileError(
#                 "No Tool Present: Please install rar/WinRAR...")
#         else:
#             pass
#         try:
#             super().__init__(file_in, **args_in)
#         except Exception as _:
#             pass
#
#     def extract(self):
#         # TODO: Finish this function.
#         pass
#
#     def write(self, file_in: str | pathlib.Path, arcname: str=None, compress_type=None):
#         if self.__mode == "r":
#             raise ValueError(
#                 f"Cannot Write to RarFile opened with mode=\"{self.__mode}\'")
#         try:
#             self.__check_first_write()
#             self.__execute([
#                 self.__COMMAND,
#                 self.__OPTIONS["ADD"],
#                 self.__OPTIONS["STORE"],
#                 self.__OPTIONS["NO_PATH"],
#                 f"{self.__file}",
#                 f"{file_in}"])
#             if arcname is not None:
#                 self.__execute([
#                     self.__COMMAND,
#                     self.__OPTIONS["RENAME"],
#                     f"{file_in}",
#                     f"{arcname}"])
#         except subprocess.CalledProcessError as error:
#             print(error.stdout)
#             print(error.stderr)
#
#     def writestr(self, info_in: typing.Union[rarfile.RarInfo, str],
#                  data_in: bytes, **kwargs_in):
#         if self.__mode == "r":
#             raise ValueError(
#                 f"Cannot Write to RarFile opened with mode=\"{self.__mode}\'")
#         if isinstance(info_in, str):
#             file_in = info_in
#         else:
#             file_in = info_in.filename
#         command = [
#             self.__RAR,
#             self.__OPTIONS["ADD"],
#             self.__OPTIONS["STORE"],
#             self.__OPTIONS["NO_PATH"],
#             f"{self.__OPTIONS['DATA_IN']}'{file_in}'",
#             f"{self.__file}"]
#         self.__check_first_write()
#         process = subprocess.Popen(command,
#             stdin=subprocess.PIPE,
#             stdout=subprocess.PIPE,
#             stderr=subprocess.PIPE,
#             text=True)
#         stdout, stderr = process.communicate(f"{str(data_in)}")
#         if process.returncode != 0:
#             print(f"Out: {stdout}")
#             print(f"Err: {stderr}")
#             raise subprocess.CalledProcessError(
#                 returncode=process.retcode,
#                 cmd=command,
#                 output=stdout,
#                 stderr=stderr)
#
#     def mkdir(self, info_in: typing.Union[rarfile.RarInfo, str], mode_in=511):
#         if self.__mode == "r":
#             raise ValueError(
#                 f"Cannot Write to RarFile opened with mode=\"{self.__mode}\'")
#         if isinstance(info_in, str):
#             archname = info_in
#         else:
#             archname = info_in.filename
#         directory = pathlib.Path(archname)
#         directory.mkdir(parents=True, exist_ok=False, mode=mode_in)
#         self.__execute([
#             self.__COMMAND,
#             self.__OPTIONS["ADD"], self.__OPTIONS["STORE"], self.__OPTIONS["NOPATH"],
#             f"{self.__file}",
#             f"{directory}"])
#         shutil.rmtree(directory)
#
#     def delete(self, file_in: str):
#         try:
#             if file_in is self.namelist():
#                 command = [
#                     self.__COMMAND,
#                     self.__OPTIONS["DELETE"],
#                     self.__OPTIONS["STORE"],
#                     f"{self.__file}",
#                     f'{file_in}']
#                 self.__execute(command)
#         except AttributeError as _:
#             pass
#
#     @staticmethod
#     def __execute(command_in: str | list[str]):
#         command_in, shell = (
#             [command_in], True) if (
#             isinstance(command_in, str)) else (
#             [f"{p}" for p in command_in], False)
#         try:
#             subprocess.run(
#                 command_in,
#                 capture_output=True,
#                 text=True,
#                 shell=shell)
#         except subprocess.CalledProcessError as error:
#             print(error.stdout)
#             print(error.stderr)
#             raise error
#         finally:
#             pass
#
#     def __check_first_write(self):
#         if self.__first_write and self.__mode == "w":
#             self.__file.unlink(missing_ok=True)
#             self.__first_write = False
#
#     def close(self):
#         pass
#
#     def __enter__(self):
#         return self
#
#     def __exit__(self, exc_type, exc_val, exc_tb):
#         self.close()
#
#     def __getitem__(self, index_in: int) -> rarfile.RarInfo:
#         return self.infolist()[index_in]


if __name__ == '__main__':
    file = (pathlib.Path(__file__).parent.parent.parent /
            "test" / "Ay-Papi 1.cbr")
    rar = RarFile(file, mode='r')
    rar.extractall(pathlib.Path(__file__).parent / file.stem)


    rar = RarFile(file, mode="w")
    for file in [f for f in (pathlib.Path.cwd() / "1").iterdir() if f.is_file() and f.suffix in [".jpg", ".png"]]:
        print(f"Adding: {file}")
        rar.write(file)


