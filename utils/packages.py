import importlib, sys, subprocess, typing


class PackageManager:
    def __init__(self):
        self.__install_build_tools()

    def verify_package(self, imp_in: str, pkg_in: str) -> bool:
        """Internal helper to verify/install packages."""
        # Check top-level package or explicit sub-module path
        try:
            importlib.import_module(imp_in)
            return True
        except (ImportError, ModuleNotFoundError, OSError) as _:
            print(f"📦 [packages] {imp_in} missing. Installing: {pkg_in}...")
            try:
                self.update_pip()
                self.install_package(pkg_in)
                return True
            except subprocess.CalledProcessError as error:
                print(f"❌ [packages] Failed to install {pkg_in}.")
                raise error
                return False

    def install_package(self, package_in):
        print(f"Installing: {package_in}...")
        try:
            subprocess.run(
                [f'{sys.executable}', '-m', 'pip', 'install',
                 '--no-build-isolation', '--no-cache-dir', package_in,
                 '--break-system-packages'],
                stderr=subprocess.STDOUT,
                check=True,
                text=True)
        except subprocess.CalledProcessError as error:
            self.__retry_binary(package_in)

    @staticmethod
    def uninstall_package(package_in) -> bool:
        print(f"Uninstalling: {package_in}...")
        try:
            subprocess.run(
                [f'{sys.executable}', '-m', 'pip', 'uninstall',
                 package_in, '--break-system-packages'],
                stderr=subprocess.STDOUT,
                check=True,
                text=True)
            return True
        except subprocess.CalledProcessError as error:
            print(error)
            return False

    def __install_build_tools(self) -> bool:
        tools = ['wheel', 'setuptools', 'cffi']
        for tool in tools:
            if not self.verify_package(tool, tool):
                return False
        return True

    @staticmethod
    def __retry_binary(package_in):
        print(f"Retrying: {package_in} as binary...")
        subprocess.run(
            [f'{sys.executable}', '-m', 'pip', 'install',
             '--only-binary=:all:', '--no-cache-dir', package_in,
             '--break-system-packages'],
            stderr=subprocess.STDOUT,
            check=True,
            text=True)

    @staticmethod
    def update_pip() -> bool:
        print(f"Updating pip...")
        try:
            subprocess.run(
                [f'{sys.executable}', '-m', 'pip', 'install',
                 '--upgrade', 'pip', 'setuptools', 'wheel'],
                stderr=subprocess.STDOUT,
                check=True,
                text=True)
            return True
        except subprocess.CalledProcessError as error:
            print(error)
            return False


def require(dependencies_in: typing.Dict[str, typing.Tuple[str, str]],
             module_in: str) -> None:
    """
    Installs and dynamically binds dependencies to a target module's scope.
    Args:
        dependencies: A dict of {"Variable_Name": ("Import_Path", "PyPI_Name")}
        target_module_name: The __name__ of the module calling this function.
    """
    manager = PackageManager()

    # Grab the actual module object of the file calling this function
    module = sys.modules[module_in]

    # Initialize __all__ if the caller doesn't have it defined yet
    if not hasattr(module, "__all__"):
        module.__all__ = []

    for name_in, (imp, pkg) in dependencies_in.items():
        if manager.verify_package(imp, pkg):
            try:
                # Dynamically import the target module or sub-attribute
                package = importlib.import_module(imp)

                # Bind it to the caller's global namespace
                setattr(module, name_in, package)

                # Append to caller's __all__ list
                if name_in not in module.__all__:
                    module.__all__.append(name_in)

            except ImportError as error:
                print(f"⚠️ [packages] Imported but failed to bind {name_in}: {error}")
                setattr(module, name_in, None)
        else:
            setattr(module, name_in, None)
