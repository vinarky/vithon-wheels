import base64
import csv
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import zipfile

HOME = os.environ["HOME"]
NDK_DIR = os.environ["NDK_DIR"]
API = os.environ.get("ANDROID_API", "24")
PY_MM = os.environ.get("PY_MM", f"{sys.version_info.major}.{sys.version_info.minor}")
PY_NODOT = PY_MM.replace(".", "")
TOOLCHAIN = f"{NDK_DIR}/toolchains/llvm/prebuilt/linux-x86_64"
PY_PREFIX = f"{HOME}/py-android/prefix"
ANDROID_PREFIX = f"{HOME}/android-prefix"
FC = os.environ["FC"]
GF_LIB = os.environ["GFORTRAN_LIBDIR"]
OUT_DIR = os.path.abspath("wheels_out")
os.makedirs(OUT_DIR, exist_ok=True)

CMAKE_PKGS = {"xgboost", "lightgbm", "osqp"}
SETUPTOOLS_PKGS = {"lxml", "numexpr", "bottleneck", "gmpy2", "fastparquet", "pillow", "cffi", "psutil", "argon2-cffi-bindings", "markupsafe", "regex", "msgpack", "zstandard", "msgspec", "ujson"}
MATURIN_PKGS = {"orjson", "cramjam", "pydantic-core", "safetensors", "tokenizers", "tiktoken", "polars", "polars-runtime-32", "cryptography", "clarabel", "rustworkx", "rpds-py", "bcrypt", "symbolica"}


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
    if a.startswith("-I") and (a.endswith("/include/python{PY_MM}") or "/usr/include/python" in a):
        continue
    if a == "-lrt" or a.startswith("-L/opt/hostedtoolcache") or a.startswith("-march=x86") or a.startswith("-mtune="):
        continue
    args.append(a)
cmd = [compiler, *args]
if mode == "fc":
    sysroot = "{TOOLCHAIN}/sysroot"
    syslib = f"{{sysroot}}/usr/lib/aarch64-linux-android/{API}"
    cmd.extend(["-B/tmp/lld_bin", f"--sysroot={{sysroot}}", f"-B{{syslib}}", f"-L{{syslib}}"])
else:
    cmd.append("-mno-outline-atomics")
    cmd.append("-I{PY_PREFIX}/include/python{PY_MM}")
    cmd.append("-I{ANDROID_PREFIX}/include")
    if any("threading.cc" in a for a in args):
        cmd.extend(["-include", "/tmp/android_compat.h"])
if not is_compile and not is_probe:
    if mode == "cxx":
        cmd.append("-static-libstdc++")
    if mode in ("cc", "cxx") and "-fopenmp" in args:
        cmd.append("-static-openmp")
    if mode != "fc" or "-shared" in args:
        cmd.extend(["-L{PY_PREFIX}/lib", "-lpython{PY_MM}", "-L{ANDROID_PREFIX}/lib", "-lopenblas"])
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


def write_cmake_toolchain():
    path = "/tmp/android-cmake-toolchain.cmake"
    with open(path, "w") as f:
        f.write(
            f"""set(ANDROID_ABI "arm64-v8a" CACHE STRING "")
set(ANDROID_PLATFORM "android-{API}" CACHE STRING "")
set(ANDROID_STL "c++_static" CACHE STRING "")
include("{NDK_DIR}/build/cmake/android.toolchain.cmake")
string(APPEND CMAKE_C_FLAGS_INIT " -mno-outline-atomics")
string(APPEND CMAKE_CXX_FLAGS_INIT " -mno-outline-atomics")
string(APPEND CMAKE_SHARED_LINKER_FLAGS_INIT " -static-libstdc++ -static-openmp")
string(APPEND CMAKE_MODULE_LINKER_FLAGS_INIT " -static-libstdc++ -static-openmp")
"""
        )
    return path


def retag_wheel(whl_path):
    base = os.path.basename(whl_path)
    tag = f"android_{API}_arm64_v8a"
    new_base = re.sub(r"(?:manylinux[^-]*_x86_64|linux_x86_64|linux_aarch64|android_\d+_arm64_v8a)", tag, base)
    out_path = os.path.join(OUT_DIR, new_base)
    record_path = None
    files = []
    with zipfile.ZipFile(whl_path, "r") as zin:
        for item in zin.infolist():
            data = zin.read(item.filename)
            name = item.filename
            if name.endswith(f".cpython-{PY_NODOT}-x86_64-linux-gnu.so"):
                name = name.replace(f".cpython-{PY_NODOT}-x86_64-linux-gnu.so", f".cpython-{PY_NODOT}-aarch64-linux-android.so")
            if name.endswith("/WHEEL"):
                text = data.decode("utf-8", errors="replace")
                text = re.sub(r"(?:manylinux[^\s]*x86_64|linux_x86_64|linux_aarch64|android_\d+_arm64_v8a)", tag, text)
                data = text.encode("utf-8")
            if name.endswith("/RECORD"):
                record_path = name
                continue
            files.append((name, data))
    if record_path is None:
        raise ValueError(f"Wheel is missing its RECORD file: {whl_path}")

    record = io.StringIO(newline="")
    writer = csv.writer(record, lineterminator="\n")
    for name, data in files:
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        writer.writerow((name, f"sha256={digest}", len(data)))
    writer.writerow((record_path, "", ""))

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in files:
            zout.writestr(name, data)
        zout.writestr(record_path, record.getvalue().encode("utf-8"))
    if os.path.abspath(whl_path) != os.path.abspath(out_path):
        os.remove(whl_path)
    print("Built Android wheel:", out_path)


def build_package(pkg, wrappers, cross, cmake_tc, base_env, tmp_out):
    pkg_key = pkg.split("==")[0].split(">=")[0].strip().lower().replace("_", "-")
    env = base_env.copy()
    cmd = [
        sys.executable, "-m", "pip", "wheel",
        "--no-deps", "--no-build-isolation", "--no-binary", ":all:",
        "-w", tmp_out,
    ]
    if pkg_key == "symbolica":
        cmd.append("-v")
    if pkg_key in MATURIN_PKGS:
        cc_bin = f"{TOOLCHAIN}/bin/aarch64-linux-android{API}-clang"
        cxx_bin = f"{TOOLCHAIN}/bin/aarch64-linux-android{API}-clang++"
        rust_ld = "/tmp/aarch64-linux-android-clang"
        with open(rust_ld, "w") as f:
            f.write(
                f"#!{sys.executable}\n"
                f"import os, sys\n"
                f"args = [a for a in sys.argv[1:] if a not in ('-lgcc', '-lpython3')]\n"
                f"os.execv('{cc_bin}', ['{cc_bin}', *args])\n"
            )
        os.chmod(rust_ld, 0o755)
        env["CARGO_BUILD_TARGET"] = "aarch64-linux-android"
        env["CARGO_TARGET_DIR"] = f"{HOME}/cargo-target"
        env["CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER"] = rust_ld
        env["CC_aarch64_linux_android"] = cc_bin
        env["CXX_aarch64_linux_android"] = cxx_bin
        env["AR_aarch64_linux_android"] = f"{TOOLCHAIN}/bin/llvm-ar"
        env["ANDROID_API_LEVEL"] = str(API)
        env["PYO3_CROSS_PYTHON_VERSION"] = PY_MM
        env["PYO3_CROSS_LIB_DIR"] = f"{PY_PREFIX}/lib"
        env["PYO3_CROSS_INCLUDE_DIR"] = f"{PY_PREFIX}/include/python{PY_MM}"
        env["CFLAGS_aarch64_linux_android"] = (
            f"-I{PY_PREFIX}/include/python{PY_MM} -I{ANDROID_PREFIX}/include -mno-outline-atomics"
        )
        env["CXXFLAGS_aarch64_linux_android"] = env["CFLAGS_aarch64_linux_android"]
        env["RUSTFLAGS"] = (
            f"-L native={ANDROID_PREFIX}/lib "
            f"-C link-arg=-L{PY_PREFIX}/lib -C link-arg=-lpython{PY_MM}"
        )
        env["MATURIN_PEP517_ARGS"] = "--target aarch64-linux-android"
        if pkg_key == "symbolica":
            env["CARGO_BUILD_JOBS"] = "2"
            env["CARGO_PROFILE_RELEASE_DEBUG"] = "0"
            env["CARGO_PROFILE_RELEASE_LTO"] = "off"
            env["CARGO_PROFILE_RELEASE_CODEGEN_UNITS"] = "16"
            env["CC"] = "/usr/bin/gcc"
            env["CXX"] = "/usr/bin/g++"
            env["AR"] = "/usr/bin/ar"
            env["RANLIB"] = "/usr/bin/ranlib"
            env["HOST_CC"] = "/usr/bin/gcc"
            env["HOST_CFLAGS"] = ""
            gmp_cache = os.path.join(ANDROID_PREFIX, "gmp-mpfr-sys-cache")
            gmp_cc = f"aarch64-linux-android{API}-clang"
            env["PATH"] = f"{TOOLCHAIN}/bin:{env.get('PATH', '')}"
            env.pop("CFLAGS", None)
            gmp_target_cache = os.path.join(
                gmp_cache,
                "1.7",
                "aarch64-linux-android",
                f"CC-{gmp_cc}",
                "1.7.1",
            )
            os.makedirs(gmp_target_cache, exist_ok=True)
            for name in (
                "libgmp.a",
                "gmp.h",
                "libmpfr.a",
                "mpfr.h",
                "libmpc.a",
                "mpc.h",
            ):
                source_dir = "lib" if name.endswith(".a") else "include"
                source = os.path.join(ANDROID_PREFIX, source_dir, name)
                if not os.path.isfile(source):
                    raise FileNotFoundError(
                        f"Required Android GMP cache input not found: {source}"
                    )
                shutil.copy2(source, os.path.join(gmp_target_cache, name))
            env["GMP_MPFR_SYS_CACHE"] = gmp_cache
            src_dir = "/tmp/symbolica_src"
            shutil.rmtree(src_dir, ignore_errors=True)
            os.makedirs(src_dir, exist_ok=True)
            subprocess.run(
                [sys.executable, "-m", "pip", "download", "--no-deps", "--no-build-isolation", "--no-binary", ":all:", "-d", src_dir, pkg],
                env=env,
                check=True,
            )
            archive = [os.path.join(src_dir, f) for f in os.listdir(src_dir) if f.endswith(".tar.gz") or f.endswith(".zip")][0]
            shutil.unpack_archive(archive, src_dir)
            extracted = [
                os.path.join(src_dir, d)
                for d in os.listdir(src_dir)
                if os.path.isdir(os.path.join(src_dir, d))
            ][0]
            patched_symbolica_manifest = False
            for root, _, files in os.walk(extracted):
                if "Cargo.toml" in files:
                    ct = os.path.join(root, "Cargo.toml")
                    txt = open(ct, "r", encoding="utf-8").read()
                    if "symbolica/native_code_generation" in txt or "oneloop" in txt:
                        txt = re.sub(r'"symbolica/native_code_generation"\s*,?\s*', '', txt)
                        txt += '\n\n[dependencies.gmp-mpfr-sys]\nversion = "1.7"\nfeatures = ["force-cross"]\n'
                        open(ct, "w", encoding="utf-8").write(txt)
                        print("Patched Cargo.toml in symbolica to use the Android GMP cache and force cross-compilation in", ct)
                        patched_symbolica_manifest = True
            if not patched_symbolica_manifest:
                raise RuntimeError("Symbolica Cargo.toml layout changed; Android feature patch was not applied")
            pyproject = os.path.join(extracted, "pyproject.toml")
            with open(pyproject, "r", encoding="utf-8") as f:
                pyproject_txt = f.read()
            maturin_features = 'features = ["pyo3/extension-module"]'
            if maturin_features not in pyproject_txt:
                raise RuntimeError("Symbolica maturin features changed; Android community feature patch was not applied")
            pyproject_txt = pyproject_txt.replace(
                maturin_features,
                'features = ["pyo3/extension-module", "community"]',
                1,
            )
            with open(pyproject, "w", encoding="utf-8") as f:
                f.write(pyproject_txt)
            # symjit (JIT backend pulled in by community crates) only implements
            # PtrLen::with_size for linux/macos/windows, not target_os = "android".
            import urllib.request
            lock_txt = open(os.path.join(extracted, "Cargo.lock"), "r", encoding="utf-8").read()
            sj = re.search(r'name = "symjit"\s*\nversion = "([^"]+)"', lock_txt)
            if sj:
                sj_ver = sj.group(1)
                sj_dir = "/tmp/symjit_patched"
                shutil.rmtree(sj_dir, ignore_errors=True)
                os.makedirs(sj_dir, exist_ok=True)
                crate_path = os.path.join(sj_dir, "symjit.crate")
                urllib.request.urlretrieve(f"https://static.crates.io/crates/symjit/symjit-{sj_ver}.crate", crate_path)
                shutil.unpack_archive(crate_path, sj_dir, format="gztar")
                sj_src = os.path.join(sj_dir, f"symjit-{sj_ver}")
                mem_rs = os.path.join(sj_src, "rust", "memory.rs")
                mem = open(mem_rs, "r", encoding="utf-8").read()
                anchor = '    #[cfg(all(target_os = "macos"))]\n    fn with_size'
                android_fn = (
                    '    #[cfg(target_os = "android")]\n'
                    '    fn with_size(size: usize, _huge: bool) -> io::Result<Self> {\n'
                    '        assert_ne!(size, 0);\n'
                    '        let page_size = region::page::size();\n'
                    '        let alloc_size = region::page::ceil(size as *const ()) as usize;\n'
                    '        let layout = alloc::Layout::from_size_align(alloc_size, page_size).unwrap();\n'
                    '        let ptr = unsafe { alloc::alloc(layout) };\n'
                    '        if !ptr.is_null() {\n'
                    '            Ok(Self { ptr, len: alloc_size })\n'
                    '        } else {\n'
                    '            Err(io::Error::from(io::ErrorKind::OutOfMemory))\n'
                    '        }\n'
                    '    }\n\n'
                )
                if anchor not in mem:
                    raise RuntimeError("symjit memory.rs anchor not found; update Android patch for symjit " + sj_ver)
                open(mem_rs, "w", encoding="utf-8").write(mem.replace(anchor, android_fn + anchor, 1))
                top_ct = os.path.join(extracted, "Cargo.toml")
                top = open(top_ct, "r", encoding="utf-8").read()
                patch_line = f'symjit = {{ path = "{sj_src}" }}\n'
                if "[patch.crates-io]" in top:
                    top = top.replace("[patch.crates-io]\n", "[patch.crates-io]\n" + patch_line, 1)
                else:
                    top += "\n[patch.crates-io]\n" + patch_line
                open(top_ct, "w", encoding="utf-8").write(top)
                print("Patched symjit", sj_ver, "for target_os = android")
            subprocess.run(["rustup", "target", "add", "aarch64-linux-android"], cwd=extracted, env=env, check=True)
            pkg = extracted
        if pkg_key == "cryptography":
            env["OPENSSL_DIR"] = f"{HOME}/android-openssl"
            env["OPENSSL_STATIC"] = "1"
        if pkg_key == "rustworkx":
            import json
            import urllib.request
            src_dir = "/tmp/rustworkx_src"
            shutil.rmtree(src_dir, ignore_errors=True)
            os.makedirs(src_dir, exist_ok=True)
            meta = json.loads(urllib.request.urlopen(f"https://pypi.org/pypi/{pkg_key}/json").read())
            sdist_url = [u["url"] for u in meta["urls"] if u["packagetype"] == "sdist"][0]
            archive = os.path.join(src_dir, os.path.basename(sdist_url))
            urllib.request.urlretrieve(sdist_url, archive)
            shutil.unpack_archive(archive, src_dir)
            extracted = [
                os.path.join(src_dir, d)
                for d in os.listdir(src_dir)
                if os.path.isdir(os.path.join(src_dir, d))
            ][0]
            pp = os.path.join(extracted, "pyproject.toml")
            if os.path.exists(pp):
                txt = open(pp, "r", encoding="utf-8").read()
                open(pp, "w", encoding="utf-8").write(txt.replace("locked = true", "locked = false"))
            pkg = extracted
        if pkg_key.startswith("polars"):
            env["CARGO_BUILD_JOBS"] = "3"
            env["CARGO_PROFILE_RELEASE_DEBUG"] = "0"
            src_dir = "/tmp/polars_src"
            shutil.rmtree(src_dir, ignore_errors=True)
            os.makedirs(src_dir, exist_ok=True)
            subprocess.run(
                [sys.executable, "-m", "pip", "download", "--no-deps", "--no-build-isolation", "--no-binary", ":all:", "-d", src_dir, pkg],
                env=base_env,
                check=True,
            )
            archive = [os.path.join(src_dir, f) for f in os.listdir(src_dir)][0]
            shutil.unpack_archive(archive, src_dir)
            extracted = [
                os.path.join(src_dir, d)
                for d in os.listdir(src_dir)
                if os.path.isdir(os.path.join(src_dir, d))
            ][0]
            for root, _, files in os.walk(extracted):
                if "Cargo.toml" in files:
                    ct = os.path.join(root, "Cargo.toml")
                    txt = open(ct, "r", encoding="utf-8").read()
                    if '"clipboard"' in txt:
                        new_txt = txt.replace('"clipboard",', "").replace(', "clipboard"', "").replace('"clipboard"', "")
                        open(ct, "w", encoding="utf-8").write(new_txt)
                        print("Disabled clipboard feature in", ct)
            subprocess.run(["rustup", "target", "add", "aarch64-linux-android"], cwd=extracted, env=env, check=True)
            pkg = extracted
    elif pkg_key in CMAKE_PKGS:
        env["CMAKE_TOOLCHAIN_FILE"] = cmake_tc
        env["CMAKE_ARGS"] = (
            f"-DCMAKE_TOOLCHAIN_FILE={cmake_tc} "
            f"-DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-{API} "
            f"-DPython_EXECUTABLE={sys.executable} "
            f"-DPython_INCLUDE_DIR={PY_PREFIX}/include/python{PY_MM} "
            f"-DPython_LIBRARY={PY_PREFIX}/lib/libpython{PY_MM}.so"
        )
        if pkg_key == "xgboost":
            env["USE_OPENMP"] = "1"
        if pkg_key == "osqp":
            env["CMAKE_ARGS"] += " -DOSQP_ENABLE_INTERRUPT=OFF"
    elif pkg_key in SETUPTOOLS_PKGS:
        env["CC"] = wrappers["cc"]
        env["CXX"] = wrappers["cxx"]
        env["LDSHARED"] = f"{wrappers['cc']} -shared"
        env["AR"] = f"{TOOLCHAIN}/bin/llvm-ar"
        env["PATH"] = f"{ANDROID_PREFIX}/bin:{env.get('PATH', '')}"
        cflags = f"-I{ANDROID_PREFIX}/include -I{ANDROID_PREFIX}/include/libxml2 -I{PY_PREFIX}/include/python{PY_MM} -mno-outline-atomics"
        if pkg_key in ("numexpr", "bottleneck", "fastparquet", "scs", "shapely"):
            import numpy as np
            cflags += f" -I{np.get_include()}"
        env["CFLAGS"] = cflags
        env["CXXFLAGS"] = cflags
        env["LDFLAGS"] = f"-L{ANDROID_PREFIX}/lib -L{PY_PREFIX}/lib -lpython{PY_MM}"
        if pkg_key == "shapely":
            env["GEOS_INCLUDE_PATH"] = f"{ANDROID_PREFIX}/include"
            env["GEOS_LIBRARY_PATH"] = f"{ANDROID_PREFIX}/lib"
            env["LDFLAGS"] += " -lgeos_c -lgeos -static-libstdc++"
        if pkg_key == "lxml":
            env["WITH_XML2_CONFIG"] = f"{ANDROID_PREFIX}/bin/xml2-config"
            env["WITH_XSLT_CONFIG"] = f"{ANDROID_PREFIX}/bin/xslt-config"
    else:
        cmd.append(f"-Csetup-args=--cross-file={cross}")

    if pkg_key == "symbolica":
        wheels_before = {
            name: os.stat(os.path.join(tmp_out, name)).st_mtime_ns
            for name in os.listdir(tmp_out)
            if name.endswith(".whl")
        }
    cmd.append(pkg)
    subprocess.run(cmd, env=env, check=True)
    if pkg_key == "symbolica":
        android_tag = f"android_{API}_arm64_v8a"
        symbolica_wheels = [
            name
            for name in os.listdir(tmp_out)
            if name.startswith("symbolica-")
            and name.endswith(".whl")
            and os.stat(os.path.join(tmp_out, name)).st_mtime_ns != wheels_before.get(name)
        ]
        if not symbolica_wheels or any(android_tag not in name for name in symbolica_wheels):
            raise RuntimeError(
                "Symbolica must produce an Android ARM64 wheel before retagging; "
                f"found {symbolica_wheels or 'no new wheel'}"
            )


def main():
    pkgs = [p.strip() for p in sys.argv[1].split(",") if p.strip()]
    wrappers = write_cc_wrappers()
    cross = write_cross_file(wrappers)
    cmake_tc = write_cmake_toolchain()
    env = os.environ.copy()
    env["PKG_CONFIG_PATH"] = f"{ANDROID_PREFIX}/lib/pkgconfig:{PY_PREFIX}/lib/pkgconfig"

    tmp_out = "/tmp/wheels_raw"
    os.makedirs(tmp_out, exist_ok=True)
    for pkg in pkgs:
        print(f"=== Building {pkg} from source ===")
        build_package(pkg, wrappers, cross, cmake_tc, env, tmp_out)

    for fn in os.listdir(tmp_out):
        if fn.endswith(".whl"):
            retag_wheel(os.path.join(tmp_out, fn))


if __name__ == "__main__":
    main()
