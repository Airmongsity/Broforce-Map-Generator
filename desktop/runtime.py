"""Build the Windows x64 offline runtime from the pinned, installed wheels.

Run with CPython 3.13.0 -I -B -S -X utf8 desktop/runtime.py.
No pip, network access, user site or registry discovery. Rebuild in a fresh
stage/runtime if the selection changes. Unexpected files are never deleted.
"""
import base64
from hashlib import sha256
from importlib.metadata import distributions
from io import BytesIO
from pathlib import Path
import sys
import zipfile


HERE = Path(__file__).resolve().parent
OUT = HERE / "stage" / "runtime"
PRODUCT = HERE.parent
HOME = Path(sys.base_prefix).resolve()
LIB = HOME / "Lib"
# -S on Python 3.13 leaves sys.prefix pointing at the base installation.
VENV = Path(sys.executable).resolve().parent.parent
SITE = (VENV / "Lib" if (VENV / "pyvenv.cfg").is_file() else LIB) / "site-packages"
CORE = "python.exe python3.dll python313.dll vcruntime140.dll vcruntime140_1.dll LICENSE.txt"
EXTENSIONS = """
_asyncio _bz2 _ctypes _decimal _elementtree _hashlib _lzma _multiprocessing
_overlapped _queue _socket _ssl _uuid _wmi _zoneinfo pyexpat select unicodedata
"""
SHARED = "libcrypto-3.dll libffi-8.dll libssl-3.dll zlib1.dll"
STDLIB_PACKAGES = """
_pyrepl asyncio collections concurrent ctypes email encodings html http importlib
json logging multiprocessing pathlib pydoc_data re sysconfig tomllib unittest
urllib wsgiref xml xmlrpc zipfile zoneinfo
""".split()
# Include transitive dependencies of ndimage, spatial and optimize. Pillow
# needs the PNG pipeline, ImageDraw, and resampling for gallery thumbnails.
PACKAGES = {
    "numpy": ("numpy", set("""
        _core _typing _utils char core ctypeslib f2py fft lib linalg ma matrixlib
        polynomial random rec strings testing typing
    """.split())),
    "scipy": ("scipy", set("""
        _external _lib constants fft linalg ndimage optimize sparse spatial special
    """.split())),
    "pillow": ("PIL", set()),
    "onnxruntime": ("onnxruntime", set()),
}

ORT_NOTICES = {"LICENSE", "Privacy.md", "ThirdPartyNotices.txt"}
ORT_FILES = {"__init__.py"} | {"capi/" + x for x in (
    "__init__.py", "_ld_preload.py", "_pybind_state.py", "build_and_package_info.py",
    "onnxruntime_validation.py", "onnxruntime_inference_collection.py", "version_info.py",
    "onnxruntime.dll", "onnxruntime_providers_shared.dll", "onnxruntime_pybind11_state.pyd",
)}

def stdlib():
    paths = [LIB / (name + ".py") for name in sys.stdlib_module_names]
    for name in STDLIB_PACKAGES:
        paths.extend((LIB / name).rglob("*.py"))
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for path in sorted(paths):
            if not path.is_file():
                continue  # builtins, extension modules, Unix-only libraries
            relative = path.relative_to(LIB)
            if not path.resolve().is_relative_to(LIB) or path.is_symlink():
                raise ValueError(relative)
            info = zipfile.ZipInfo(relative.as_posix())
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, path.read_bytes(), compresslevel=7)
    return stream.getvalue()


def select(file, package, parts):
    root, *tail = file.parts
    if not tail or ".." in file.parts or file.is_absolute():
        return None
    if root.endswith(".dist-info"):
        if tail[0] == "licenses" or tail == ["LICENSE.txt"]:
            return Path("licenses", root.removesuffix(".dist-info"), *tail)
    if root == package + ".libs" and file.suffix == ".dll":
        return Path("packages", file)
    if root != package or (len(tail) > 1 and tail[0] not in parts):
        return None
    if file.name.startswith(("LICENSE", "COPYING")):
        return Path("licenses", file)
    if file.suffix not in {".py", ".pyd"} or set(tail) & {"tests", "test", "benchmarks"}:
        return None
    name = file.name.split(".")[0]
    # scipy._lib imports _testutils during ordinary runtime initialization.
    if name.startswith(("_test_", "test_")) or name.endswith("_tests") or name == "conftest":
        return None
    if package == "PIL" and file.suffix == ".pyd" and name not in {
        "_imaging", "_imagingft", "_imagingmath"
    }:
        return None
    return Path("packages", file)


def wheel_files():
    versions = dict(line.lower().split("==") for line in
                    (PRODUCT / "requirements.txt").read_text("utf8").splitlines() if line.strip())
    if versions.keys() != PACKAGES.keys():
        raise ValueError("Review the changed runtime dependencies")
    for name, (package, parts) in PACKAGES.items():
        dist, = distributions(name=name, path=[str(SITE)])
        if dist.version != versions[name]:
            raise ValueError(f"Expected {name} {versions[name]}, found {dist.version}")
        licensed = False
        remaining = ORT_FILES | ORT_NOTICES if name == "onnxruntime" else set()
        for file in dist.files:
            if name == "onnxruntime":
                relative = file.as_posix().removeprefix("onnxruntime/")
                if file.parts[0] != package or relative not in remaining:
                    continue
                remaining.remove(relative)
                if relative in ORT_NOTICES:
                    dst = Path("licenses", "onnxruntime-" + dist.version, relative)
                    licensed |= relative == "LICENSE"
                else:
                    dst = Path("packages", file)
            else:
                dst = select(file, package, parts)
            if dst is None:
                continue
            src = file.locate().resolve()
            if src != SITE / file or not src.is_relative_to(SITE):
                raise ValueError(file)
            data = src.read_bytes()
            digest = base64.urlsafe_b64encode(sha256(data).digest()).rstrip(b"=").decode()
            if not file.hash or file.hash.mode != "sha256" or file.hash.value != digest:
                raise ValueError(f"Installed file differs from wheel RECORD: {file}")
            licensed |= file.parts[0].endswith(".dist-info")
            yield dst, data
        if remaining:
            raise ValueError(f"Missing ONNX Runtime files: {sorted(remaining)}")
        if not licensed:
            raise ValueError(f"Missing wheel license for {name}")


def build():
    if sys.version_info[:3] != (3, 13, 0) or sys.platform != "win32" or sys.maxsize < 2**32:
        raise SystemExit("Use the pinned Windows x64 CPython 3.13.0")
    if not sys.flags.isolated or not sys.flags.no_site:
        raise SystemExit("Run the builder with -I -B -S -X utf8")
    sources = [Path(name) for name in CORE.split()]
    sources += [Path("DLLs", name + ".pyd") for name in EXTENSIONS.split()]
    sources += [Path("DLLs", name) for name in SHARED.split()]
    files = {p: (HOME / p).read_bytes() for p in sources}
    files[Path("python313.zip")] = stdlib()
    # _pth disables site initialization and implicit script, registry and
    # PYTHONPATH lookups. The desktop entry point inserts its own app root.
    files[Path("python313._pth")] = b"python313.zip\nDLLs\npackages\n.\n"
    files.update(wheel_files())
    if OUT.resolve() != OUT or any(p.is_symlink() or p.is_junction() for p in OUT.rglob("*")):
        raise ValueError("Unexpected link in stage/runtime")
    stale = {p.relative_to(OUT) for p in OUT.rglob("*") if p.is_file()} - files.keys()
    if stale:
        raise ValueError(f"Use a clean runtime stage, unlisted files: {stale}")
    inventory = sha256()
    for relative, data in sorted(files.items()):
        path = OUT / relative
        path.parent.mkdir(exist_ok=True, parents=True)
        if not path.is_file() or path.read_bytes() != data:
            path.write_bytes(data)
        inventory.update(f"{sha256(data).hexdigest()}  {relative.as_posix()}\n".encode())
    print(f"runtime: {len(files)} files, {sum(map(len, files.values()))} bytes, "
          f"manifest SHA-256 {inventory.hexdigest()}")


if __name__ == "__main__":
    build()
