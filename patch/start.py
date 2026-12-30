#!/usr/bin/env python3
"""Build the bundled patched llama.cpp once, then launch llama-cli or llama-server."""
import argparse, hashlib, inspect, os, re, shutil, subprocess, sys, tarfile, tempfile, urllib.request
from pathlib import Path

BASE = "3c13a6e30951f860e91391cc898ed1407daa3c73"
TARBALL_SHA256 = "616dc6ae233538176c9d4c04040eaf11eb471a2ab2d1b9679763422527bff5f1"
URL = f"https://codeload.github.com/ggml-org/llama.cpp/tar.gz/{BASE}"
PATCH = "glimmer-mosaic.patch"
MARKER = ".glimmer-build-complete"

def log(message): print(message, file=sys.stderr, flush=True)
def fail(message): raise RuntimeError(message)
def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""): digest.update(chunk)
    return digest.hexdigest()
def jobs_value(text):
    value = int(text) if str(text).strip().lstrip("+-").isdigit() else 0
    if not 1 <= value <= 32: raise argparse.ArgumentTypeError("--jobs must be an integer from 1 to 32")
    return value

def make_parser():
    parser = argparse.ArgumentParser(
        prog="start.py", allow_abbrev=False,
        description="Build the patched llama.cpp once, then launch llama-cli or llama-server.",
        epilog="examples:\n  python start.py --cli -m model.gguf -f prompt.txt -p hello\n"
               "  python start.py --server -m model.gguf --document doc.txt --port 8080\n"
               "  python start.py --build-only --cuda\n\nProgress goes to stderr; models are never downloaded.\n"
               "Launch mode needs an existing model via -m/--model. The first build downloads\n"
               "the official llama.cpp tarball unless --archive supplies a verified local copy.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cuda", action="store_true", help="GGML_CUDA=ON (default: CPU)")
    parser.add_argument("--jobs", type=jobs_value, default=2, help="parallel jobs, 1..32 (default: 2)")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "glimmer-llama", help="cache root")
    parser.add_argument("--archive", type=Path, help="verified local official tar.gz")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--build-only", action="store_true", help="build only; show binary paths")
    modes.add_argument("--cli", action="store_true", help="launch llama-cli")
    modes.add_argument("--server", action="store_true", help="launch llama-server")
    return parser
def has_model(rest):
    return any((a in ("-m", "--model") and i + 1 < len(rest)) or (a.startswith("--model=") and len(a) > 8)
               or (a.startswith("-m") and len(a) > 2 and not a.startswith("--")) for i, a in enumerate(rest))

def read_distribution(here):
    base_path = here / "BASE"
    try: base = base_path.read_text(encoding="utf-8").strip()
    except OSError as exc: fail(f"cannot read {base_path}: {exc}")
    if base != BASE: fail(f"{base_path} must contain {BASE}, found {base!r}")
    sums_path = here / "SHA256SUMS"
    try: lines = sums_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc: fail(f"cannot read {sums_path}: {exc}")
    found = [f[0].lower() for f in (line.strip().split(None, 1) for line in lines)
             if len(f) == 2 and f[1].strip().removeprefix("*").removeprefix("./") == PATCH]
    if len(found) != 1 or not re.fullmatch(r"[0-9a-fA-F]{64}", found[0]):
        fail(f"{sums_path} must contain exactly one valid SHA-256 entry for {PATCH}")
    patch_path = (here / PATCH).resolve(); patch_sha = sha256_file(patch_path)
    if patch_sha != found[0]: fail(f"SHA-256 mismatch for {PATCH}; refusing to build")
    return base, patch_path, patch_sha

def child_env():
    env = os.environ.copy(); env["HF_UI_VERSION"] = "b13731"
    if os.name == "nt":
        kept = []
        for entry in env.get("PATH", "").split(os.pathsep):
            try: os.path.realpath(entry)
            except OSError as exc:
                if getattr(exc, "winerror", None) == 448: continue
                raise
            kept.append(entry)
        env["PATH"] = os.pathsep.join([sys.base_prefix, *kept])
    return env
def run(command, env, **kwargs):
    kwargs.setdefault("stdout", sys.stderr); kwargs.setdefault("stderr", sys.stderr)
    subprocess.run([str(part) for part in command], check=True, env=env, **kwargs)
def download(url, destination):
    request = urllib.request.Request(url, headers={"User-Agent": "glimmer-llama-start/1"})
    with urllib.request.urlopen(request, timeout=120) as response, open(destination, "wb") as output:
        shutil.copyfileobj(response, output, 1 << 20)

def source_problems(root):
    problems = [rel for rel in ("tools/glimmer/attach.cmake", "tools/glimmer/entry.py")
                if not (root / rel).is_file()]
    try: cmake = (root / "CMakeLists.txt").read_text(encoding="utf-8")
    except OSError: problems.append("CMakeLists.txt")
    else:
        if "LLAMA_GLIMMER" not in cmake: problems.append("LLAMA_GLIMMER in CMakeLists.txt")
    return problems

def require_source(root, what):
    problems = source_problems(root)
    if problems:
        fail(f"{what} is incomplete (missing {', '.join(problems)}); choose a new --cache directory")

def git_env(root, env):
    git_env = env.copy()
    git_env["GIT_CEILING_DIRECTORIES"] = str(root.parent.resolve())
    for key in ("GIT_WORK_TREE", "GIT_DIR", "GIT_INDEX_FILE"): git_env.pop(key, None)
    return git_env

def ensure_source(work, archive, patch_path, env):
    source = work / "source"
    if source.is_dir():
        require_source(source, f"existing source {source}")
        return source
    if "filter" not in inspect.signature(tarfile.TarFile.extractall).parameters:
        fail("this Python lacks tarfile.extractall(filter=...); use Python 3.10.12+, 3.11.4+, or 3.12+")
    with tempfile.TemporaryDirectory(prefix=".extract-", dir=work) as temporary:
        temp = Path(temporary)
        if archive is None:
            tar_path = temp / "llama.cpp.tar.gz"; log(f"downloading {URL}"); download(URL, tar_path)
        else:
            tar_path = archive
            if not tar_path.is_file(): fail(f"archive not found: {tar_path}")
        log("verifying tarball SHA-256"); actual = sha256_file(tar_path)
        if actual != TARBALL_SHA256: fail(f"tarball SHA-256 mismatch: expected {TARBALL_SHA256}, got {actual}")
        log("extracting tarball"); extracted = temp / "extracted"; extracted.mkdir()
        with tarfile.open(tar_path, "r:gz") as tar: tar.extractall(extracted, filter="data")
        expected = f"llama.cpp-{BASE}"; root = extracted / expected
        if sorted(x.name for x in extracted.iterdir()) != [expected] or not root.is_dir():
            fail(f"unexpected tarball root in {extracted}: expected only {expected}/")
        apply_env = git_env(root, env)
        log("checking bundled patch"); run(["git", "apply", "--no-index", "--check", str(patch_path)], env=apply_env, cwd=root)
        log("applying bundled patch"); run(["git", "apply", "--no-index", str(patch_path)], env=apply_env, cwd=root)
        require_source(root, "patched source")
        if source.exists(): fail(f"refusing to replace existing source directory: {source}")
        os.replace(root, source); log(f"source ready: {source}")
    return source
def numpy_ok(python, env):
    result = subprocess.run([str(python), "-c", "import numpy; print(numpy.__version__)"],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    match = re.match(r"(\d+)\.(\d+)", result.stdout.strip()) if result.returncode == 0 else None
    return bool(match) and (int(match[1]), int(match[2])) >= (1, 26) and int(match[1]) < 3

def ensure_venv(work, env):
    venv_dir = work / "venv"
    python = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        log(f"creating virtualenv: {venv_dir}"); run([sys.executable, "-m", "venv", str(venv_dir)], env=env)
        if not python.is_file(): fail(f"virtualenv Python was not created: {python}")
    if not numpy_ok(python, env):
        pip = subprocess.run([str(python), "-m", "pip", "--version"], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if pip.returncode != 0:
            log("pip is missing or broken; bootstrapping it in the virtualenv")
            run([python, "-m", "ensurepip", "--upgrade", "--default-pip"], env=env)
        log("installing numpy>=1.26,<3")
        run([python, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "numpy>=1.26,<3"], env=env)
        if not numpy_ok(python, env): fail("numpy>=1.26,<3 is not available in the virtualenv")
    return python
def find_binaries(build_dir):
    suffix = ".exe" if os.name == "nt" else ""
    directories = [build_dir / "bin", build_dir / "bin" / "Release"]
    found = [next((d / f"{name}{suffix}" for d in directories if (d / f"{name}{suffix}").is_file()), None)
             for name in ("llama-cli", "llama-server")]
    return (found[0], found[1]) if all(found) else None
def has_glimmer(build_dir):
    directories = [build_dir / "glimmer" / "bin", build_dir / "glimmer" / "bin" / "Release"]
    return any((d / f"gmreader{ext}").is_file()
               for d in directories for ext in (".so", ".dll", ".dylib"))
def ui_ok(build_dir):
    try:
        lines = (build_dir / "ui" / "apps" / "chat" / "ui.h").read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    return "#define LLAMA_UI_HAS_ASSETS 1" in lines

def require_ui(build_dir):
    if not ui_ok(build_dir):
        fail(f"UI assets were not fetched ({build_dir / 'ui' / 'apps' / 'chat' / 'ui.h'} is missing or lacks '#define LLAMA_UI_HAS_ASSETS 1'); check network and Hugging Face connectivity, then retry")

def is_complete(build_dir):
    work = build_dir.parent
    python = work / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    source = work / "source"
    return ((build_dir / MARKER).is_file() and find_binaries(build_dir) is not None
            and has_glimmer(build_dir) and source.is_dir() and not source_problems(source)
            and python.is_file() and ui_ok(build_dir))

def build(work, env, args, patch_path, archive):
    build_dir = work / "build"
    if is_complete(build_dir):
        log("existing build is complete; skipping build"); return build_dir
    marker = build_dir / MARKER
    if marker.exists(): marker.unlink()
    work.mkdir(parents=True, exist_ok=True)
    source = ensure_source(work, archive, patch_path, env); python = ensure_venv(work, env)
    flags = ["-DLLAMA_GLIMMER=ON", "-DCMAKE_POSITION_INDEPENDENT_CODE=ON", "-DBUILD_SHARED_LIBS=OFF",
             "-DLLAMA_BUILD_TOOLS=ON", "-DLLAMA_BUILD_SERVER=ON", "-DLLAMA_BUILD_COMMON=ON",
             "-DLLAMA_BUILD_TESTS=OFF", "-DLLAMA_BUILD_EXAMPLES=OFF", "-DLLAMA_BUILD_APP=OFF",
             "-DCMAKE_BUILD_TYPE=Release", "-DLLAMA_BUILD_NUMBER=13731", "-DLLAMA_USE_PREBUILT_UI=ON",
             f"-DGGML_CUDA={'ON' if args.cuda else 'OFF'}", f"-DPython3_EXECUTABLE={python}"]
    log("configuring CMake"); run(["cmake", "-S", source, "-B", build_dir, *flags], env=env)
    log(f"building llama-cli and llama-server with {args.jobs} job(s)")
    run(["cmake", "--build", build_dir, "--target", "llama-cli", "llama-server",
         "--config", "Release", "--parallel", str(args.jobs)], env=env)
    if find_binaries(build_dir) is None or not has_glimmer(build_dir):
        fail("build finished but llama-cli, llama-server, or build/glimmer/bin/gmreader.* is missing")
    require_ui(build_dir)
    marker.write_text("ok\n", encoding="utf-8")
    return build_dir

def main(argv=None):
    if sys.version_info < (3, 10): fail(f"Python 3.10 or newer is required (found {sys.version.split()[0]})")
    if sys.maxsize < 2**32: fail("a 64-bit Python is required")
    args, remaining = make_parser().parse_known_args(argv)
    if not (args.cli or args.server or args.build_only):
        fail("choose one mode: --cli, --server, or --build-only")
    if (args.cli or args.server) and not has_model(remaining):
        fail("launch mode requires an existing model: pass -m PATH or --model PATH")
    here = Path(__file__).resolve().parent
    base, patch_path, patch_sha = read_distribution(here)
    os.environ["HF_UI_VERSION"] = "b13731"; env = child_env()
    version = ".".join(str(part) for part in sys.version_info[:3])
    cache_root = args.cache.expanduser().resolve()
    work = cache_root / f"{base[:7]}-{patch_sha[:16]}-{'cuda' if args.cuda else 'cpu'}-py{version}"
    archive = args.archive.expanduser().resolve() if args.archive is not None else None
    build_dir = build(work, env, args, patch_path, archive)
    binaries = find_binaries(build_dir)
    if binaries is None: fail(f"built binaries not found under {build_dir}")
    cli, server = binaries; log(f"llama-cli: {cli}"); log(f"llama-server: {server}")
    if args.build_only: return 0
    executable = cli if args.cli else server; launch_args = ["--glimmer", *remaining]
    if os.name == "nt": return subprocess.run([str(executable), *launch_args], env=env).returncode
    log(f"launching {executable}")
    os.execv(str(executable), [str(executable), *launch_args])
    return 0

if __name__ == "__main__":
    try: sys.exit(main())
    except subprocess.CalledProcessError as exc:
        log(f"error: command failed with exit code {exc.returncode}: {' '.join(map(str, exc.cmd))}")
        sys.exit(exc.returncode if exc.returncode > 0 else 1)
    except KeyboardInterrupt:
        log("error: interrupted"); sys.exit(130)
    except Exception as exc:
        log(f"error: {exc or exc.__class__.__name__}"); sys.exit(1)
