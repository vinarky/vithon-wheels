import os
import subprocess
import sys
import zipfile

HOME = os.environ["HOME"]
NDK_DIR = os.environ["NDK_DIR"]
API = os.environ.get("ANDROID_API", "24")
TOOLCHAIN = f"{NDK_DIR}/toolchains/llvm/prebuilt/linux-x86_64"
PY_PREFIX = f"{HOME}/py-android/prefix"
ANDROID_PREFIX = f"{HOME}/android-prefix"
FC = os.environ["FC"]
GF_LIB = os.environ["GFORTRAN_LIBDIR"]
OUT_DIR = os.path.abspath("wheels_out")
os.makedirs(OUT_DIR, exist_ok=True)


def write_cross_file():
    path = "/tmp/meson-android-arm64.ini"
    with open(path, "w") as f:
        f.write(
            f"""[binaries]
c = '{TOOLCHAIN}/bin/aarch64-linux-android{API}-clang'
cpp = '{TOOLCHAIN}/bin/aarch64-linux-android{API}-clang++'
ar = '{TOOLCHAIN}/bin/llvm-ar'
strip = '{TOOLCHAIN}/bin/llvm-strip'
fortran = '{FC}'
pkg-config = 'pkg-config'

[built-in options]
c_args = ['-I{PY_PREFIX}/include/python3.15', '-I{ANDROID_PREFIX}/include']
cpp_args = ['-I{PY_PREFIX}/include/python3.15', '-I{ANDROID_PREFIX}/include']
fortran_args = ['-fPIC']
c_link_args = ['-L{PY_PREFIX}/lib', '-lpython3.15', '-L{ANDROID_PREFIX}/lib', '-L{GF_LIB}']
cpp_link_args = ['-L{PY_PREFIX}/lib', '-lpython3.15', '-L{ANDROID_PREFIX}/lib', '-L{GF_LIB}']
fortran_link_args = ['-L{GF_LIB}']

[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'aarch64'
endian = 'little'

[properties]
longdouble_format = 'IEEE_QUAD_LE'
"""
        )
    return path


def retag_wheel(whl_path):
    base = os.path.basename(whl_path)
    new_base = base.replace("linux_x86_64", "android_24_arm64_v8a")
    out_path = os.path.join(OUT_DIR, new_base)
    with zipfile.ZipFile(whl_path, "r") as zin, zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            name = item.filename
            if name.endswith(".cpython-315-x86_64-linux-gnu.so"):
                name = name.replace(".cpython-315-x86_64-linux-gnu.so", ".cpython-315-aarch64-linux-android.so")
            if name.endswith("/WHEEL"):
                data = data.replace(b"linux_x86_64", b"android_24_arm64_v8a")
            if name.endswith("/RECORD"):
                data = b""
            zout.writestr(name, data)
    if os.path.abspath(whl_path) != os.path.abspath(out_path):
        os.remove(whl_path)
    print("Built Android wheel:", out_path)


def main():
    pkgs = [p.strip() for p in sys.argv[1].split(",") if p.strip()]
    cross = write_cross_file()
    env = os.environ.copy()
    env["PKG_CONFIG_PATH"] = f"{ANDROID_PREFIX}/lib/pkgconfig:{PY_PREFIX}/lib/pkgconfig"

    tmp_out = "/tmp/wheels_raw"
    os.makedirs(tmp_out, exist_ok=True)
    for pkg in pkgs:
        print(f"=== Building {pkg} ===")
        cmd = [
            sys.executable, "-m", "pip", "wheel",
            "--no-deps", "--no-build-isolation",
            f"-Csetup-args=--cross-file={cross}",
            "-w", tmp_out,
            pkg,
        ]
        subprocess.run(cmd, env=env, check=True)

    for fn in os.listdir(tmp_out):
        if fn.endswith(".whl"):
            retag_wheel(os.path.join(tmp_out, fn))


if __name__ == "__main__":
    main()
