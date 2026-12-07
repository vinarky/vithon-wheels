import os
import shutil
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


def write_cc_wrappers():
    lld_dir = "/tmp/lld_bin"
    os.makedirs(lld_dir, exist_ok=True)
    lld_wrap = os.path.join(lld_dir, "ld")
    with open(lld_wrap, "w") as f:
        f.write(
            f"#!{sys.executable}\n"
            f"import os, sys\n"
            f"args = [a for a in sys.argv[1:] if a != '--fix-cortex-a53-835769']\n"
            f"os.execv('{TOOLCHAIN}/bin/ld.lld', ['ld.lld', *args])\n"
        )
    os.chmod(lld_wrap, 0o755)
    compat_h = "/tmp/android_compat.h"
    with open(compat_h, "w") as f:
        f.write(
            "#pragma once\n"
            "#include <sched.h>\n"
            "#include <pthread.h>\n"
            "static inline int pthread_getaffinity_np(pthread_t t, size_t sz, cpu_set_t* cs) {\n"
            "    (void)t; return sched_getaffinity(0, sz, cs);\n"
            "}\n"
            "static inline int pthread_setaffinity_np(pthread_t t, size_t sz, const cpu_set_t* cs) {\n"
            "    (void)t; return sched_setaffinity(0, sz, cs);\n"
            "}\n"
        )
    shim = "/tmp/android_cc.py"
    with open(shim, "w") as f:
        f.write(
            f"""import os, subprocess, sys
mode = sys.argv[1]
compiler = {{
    "cc": "{TOOLCHAIN}/bin/aarch64-linux-android{API}-clang",
    "cxx": "{TOOLCHAIN}/bin/aarch64-linux-android{API}-clang++",
    "fc": "{FC}",
}}[mode]
args = []
is_compile = "-c" in sys.argv[2:]
is_probe = any(a in ("--version", "-v", "-V", "-print-search-dirs") for a in sys.argv[2:])
for a in sys.argv[2:]:
    if a.startswith("-I") and (a.endswith("/include/python3.15") or "/usr/include/python" in a):
        continue
    args.append(a)
cmd = [compiler, *args]
if mode == "fc":
    sysroot = "{TOOLCHAIN}/sysroot"
    syslib = f"{{sysroot}}/usr/lib/aarch64-linux-android/{API}"
    cmd.extend(["-B/tmp/lld_bin", f"--sysroot={{sysroot}}", f"-B{{syslib}}", f"-L{{syslib}}"])
else:
    cmd.append("-mno-outline-atomics")
    cmd.append("-I{PY_PREFIX}/include/python3.15")
    cmd.append("-I{ANDROID_PREFIX}/include")
    if any("threading.cc" in a for a in args):
        cmd.extend(["-include", "/tmp/android_compat.h"])
if not is_compile and not is_probe:
    if mode == "cxx":
        cmd.append("-static-libstdc++")
    if mode in ("cc", "cxx") and "-fopenmp" in args:
        cmd.append("-static-openmp")
    if mode != "fc" or "-shared" in args:
        cmd.extend(["-L{PY_PREFIX}/lib", "-lpython3.15", "-L{ANDROID_PREFIX}/lib", "-lopenblas"])
    cmd.extend(["-L{GF_LIB}", "-lgfortran", "-lm"])
sys.exit(subprocess.call(cmd))
"""
        )
    wrappers = {}
    for m in ("cc", "cxx", "fc"):
        p = f"/tmp/android-{m}.sh"
        with open(p, "w") as f:
            f.write(f"#!/usr/bin/env bash\nexec {sys.executable} {shim} {m} \"$@\"\n")
        os.chmod(p, 0o755)
        wrappers[m] = p
    return wrappers


def write_cross_file(wrappers):
    path = "/tmp/meson-android-arm64.ini"
    numpy_cfg = shutil.which("numpy-config") or "numpy-config"
    with open(path, "w") as f:
        f.write(
            f"""[binaries]
c = '{wrappers["cc"]}'
cpp = '{wrappers["cxx"]}'
fortran = '{wrappers["fc"]}'
ar = '{TOOLCHAIN}/bin/llvm-ar'
strip = '{TOOLCHAIN}/bin/llvm-strip'
pkg-config = 'pkg-config'
numpy-config = '{numpy_cfg}'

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
    tag = f"android_{API}_arm64_v8a"
    new_base = base.replace("linux_x86_64", tag)
    out_path = os.path.join(OUT_DIR, new_base)
    with zipfile.ZipFile(whl_path, "r") as zin, zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            name = item.filename
            if name.endswith(".cpython-315-x86_64-linux-gnu.so"):
                name = name.replace(".cpython-315-x86_64-linux-gnu.so", ".cpython-315-aarch64-linux-android.so")
            if name.endswith("/WHEEL"):
                data = data.replace(b"linux_x86_64", tag.encode("ascii"))
            if name.endswith("/RECORD"):
                data = b""
            zout.writestr(name, data)
    if os.path.abspath(whl_path) != os.path.abspath(out_path):
        os.remove(whl_path)
    print("Built Android wheel:", out_path)


def main():
    pkgs = [p.strip() for p in sys.argv[1].split(",") if p.strip()]
    wrappers = write_cc_wrappers()
    cross = write_cross_file(wrappers)
    env = os.environ.copy()
    env["PKG_CONFIG_PATH"] = f"{ANDROID_PREFIX}/lib/pkgconfig:{PY_PREFIX}/lib/pkgconfig"

    tmp_out = "/tmp/wheels_raw"
    os.makedirs(tmp_out, exist_ok=True)
    for pkg in pkgs:
        print(f"=== Building {pkg} from source ===")
        cmd = [
            sys.executable, "-m", "pip", "wheel",
            "--no-deps", "--no-build-isolation", "--no-binary", ":all:",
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
