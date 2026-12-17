import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from prepare_module_handoff import (
    CONFIG_LABEL, KERNEL_MODULE, PREFIX, TARGET, VENDOR_LABEL, File,
    manifest_header, raw_record, read_vendor_newc, rewrite_dep,
    validate_kernel_copy_config,
)

work = Path(__file__).resolve().parent
kernel = work.parent
root = kernel.parent
inputs = Path(os.environ.get("LIUQIN_RELEASE_INPUTS", work / "inputs"))
dist = Path(os.environ.get("LIUQIN_IMAGE_DIST", work / "out"))
external = Path(os.environ.get("LIUQIN_EXTERNAL_MODULES",
                              root / "android_kernel_xiaomi_liuqin-modules"))
out = Path(os.environ.get("OUT_DIR", kernel / "out"))
toolchain = Path(os.environ.get("LIUQIN_TOOLCHAIN",
                                root / "toolchains" / "clang-r510928" / "bin"))
reference_cpio = Path(os.environ.get("LIUQIN_REFERENCE_CPIO",
                                     inputs / "reference-vendor.cpio"))
source = reference_cpio.read_bytes()
archive = read_vendor_newc(source)
records = {record.path: record for record in archive.members}
reference_cache = Path(os.environ.get("LIUQIN_REFERENCE_MODULES",
                                      dist / "reference-modules"))
smcinvoke = os.environ.get("LIUQIN_ENABLE_SMCINVOKE") == "1"
first_stage_extra = ("smcinvoke_dlkm.ko",) if smcinvoke else ()
first_stage_extra += tuple(name for name in
                           os.environ.get("LIUQIN_FIRST_STAGE_EXTRA", "").split(":") if name)
launch_boost = os.environ.get("LIUQIN_ENABLE_LAUNCH_BOOST") == "1"
extra_modules = first_stage_extra + (("lb.ko",) if launch_boost else ())
extra_modules += tuple(name for name in os.environ.get("LIUQIN_EXTRA_MODULES", "").split(":") if name)
extra_modules = tuple(name for name in extra_modules
                      if f"lib/modules/{name}" not in records)
dist.mkdir(parents=True, exist_ok=True)
stage_root = Path(os.environ.get("LIUQIN_MODULE_STAGE", dist / "stage"))
release = (out / "include/config/kernel.release").read_text().strip()
validate_kernel_copy_config((out / ".config").read_text())


def handoff_script_paths():
    raw = os.environ.get("LIUQIN_HANDOFF_SCRIPTS") or os.environ.get("LIUQIN_HANDOFF_SCRIPT") or ""
    return [Path(item) for item in raw.split(":") if item]


def run(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs)


def symbol_versions(mode, module):
    result = subprocess.run(["modprobe", mode, module], text=True, capture_output=True,
                            env={**os.environ, "LC_ALL": "C"})
    if mode == "--show-exports" and result.returncode and result.stderr.endswith("No data available\n"):
        return {}
    if result.returncode:
        raise ValueError(result.stderr)
    return {name: int(crc, 16) for crc, name in
            (line.split() for line in result.stdout.splitlines())}


def reference_module(name, data):
    """Return a file with the base record's module for vermagic comparison.

    A prepared inputs/reference-tree is used when present; otherwise the record
    is materialised under the build directory so a fresh clone does not need a
    100+ MiB unpacked tree next to the sources.
    """
    cached = reference_cache / name
    if not cached.is_file():
        reference_cache.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(data)
    return cached


def make_payloads():
    candidates = {}
    for tree in (out, external):
        for path in sorted(tree.rglob("*.ko")):
            if path.name in candidates:
                raise ValueError(f"duplicate candidate {path} and {candidates[path.name]}")
            candidates[path.name] = path

    inventory = {}
    reused = []
    stage = stage_root / "lib/modules" / release
    stage.mkdir(parents=True, exist_ok=True)
    for path in records:
        if not path.startswith("lib/modules/") or not path.endswith(".ko"):
            continue
        name = Path(path).name
        if name == KERNEL_MODULE:
            continue
        staged = stage / name
        if name in candidates:
            subprocess.run([toolchain / "llvm-strip", "--strip-debug",
                            "-o", staged, candidates[name]], check=True)
        else:
            staged.write_bytes(records[path].data)
            reused.append(name)
        actual = run("modinfo", "-F", "vermagic", str(staged))
        expected = run("modinfo", "-F", "vermagic",
                       str(reference_module(name, records[path].data)))
        if actual != expected or actual.split()[0] != release:
            raise ValueError(f"vermagic mismatch {name}: {actual!r} != {expected!r}")
        inventory[name] = staged

    for name in extra_modules:
        staged = stage / name
        subprocess.run([toolchain / "llvm-strip", "--strip-debug",
                        "-o", staged, candidates[name]], check=True)
        if run("modinfo", "-F", "vermagic", staged).split()[0] != release:
            raise ValueError(f"vermagic mismatch: {name}")
        inventory[name] = staged

    print(f"{len(inventory) - len(reused)} rebuilt, {len(reused)} reused: {', '.join(reused)}",
          flush=True)
    return inventory, stage


# Prebuilt modules cached in the reference ramdisk whose source tree is not
# part of this checkout would be listed here and validated only against
# themselves. All modules shipped now have in-tree or external sources.
PREBUILT_MODULES = set()


def validate_symbols(inventory):
    exports = {}
    for row in (out / "Module.symvers").read_text().splitlines():
        crc, name, provider, *_ = row.split("\t")
        if provider == "vmlinux":
            exports[name] = (int(crc, 16), provider)
    problems = []
    for module in inventory.values():
        for name, crc in symbol_versions("--show-exports", module).items():
            if name in exports:
                problems.append(f"duplicate export {name}: {exports[name][1]}, {module.name}")
            exports[name] = (crc, module.name)
    for module in inventory.values():
        if module.name in PREBUILT_MODULES:
            continue
        for name, crc in symbol_versions("--show-modversions", module).items():
            actual, provider = exports.get(name, (None, "missing"))
            if crc != actual:
                problems.append(f"{module.name}: {name} expects {crc:08x}, got {actual} ({provider})")
    if problems:
        for problem in problems:
            print(problem)
        raise ValueError(f"{len(problems)} symbol compatibility problems")
    print(f"Verified imported symbol CRCs across {len(inventory)} modules", flush=True)


def build_preserve(payloads):
    files = [File("/" + path, "modules/" + Path(path).name, data, VENDOR_LABEL)
             for path, data in sorted(payloads.items())
             if path.endswith(".ko") and Path(path).name != KERNEL_MODULE]
    for resource in ("modules.load", "modules.blocklist", "modules.dep", "modules.alias",
                     "modules.softdep", "modules.options", "init.rc", "fstab.qcom"):
        path = f"{PREFIX}/{resource}"
        dest, label = {
            "init.rc": ("init.rc", CONFIG_LABEL),
            "fstab.qcom": ("vendor-lower/etc/fstab.qcom", CONFIG_LABEL),
        }.get(resource, ("modules/" + resource, VENDOR_LABEL))
        files.append(File("/" + path, dest,
                          payloads[path] if path in payloads else records[path].data, label))
    if f"{PREFIX}/adb_keys" not in records:
        raise ValueError(
            f"missing {PREFIX}/adb_keys in {reference_cpio}; run "
            "release/prepare-base.py against the built vendor ramdisk first")
    files.append(File("/" + PREFIX + "/adb_keys", "adb_keys",
                      records[f"{PREFIX}/adb_keys"].data, VENDOR_LABEL))
    for src in handoff_script_paths():
        dest, label = {
            "WCNSS_qcom_cfg.ini": ("vendor-lower/etc/wifi/WCNSS_qcom_cfg.ini", VENDOR_LABEL),
            "audio_policy_configuration.xml": (
                "vendor-lower/etc/audio/sku_cape_qssi/audio_policy_configuration.xml",
                CONFIG_LABEL,
            ),
            "sla.ko": ("vendor-lower/lib/modules/sla.ko", VENDOR_LABEL),
        }.get(src.name, (src.name, VENDOR_LABEL))
        files.append(File("/" + PREFIX + "/" + src.name, dest,
                          src.read_bytes(), label))
    preserve = Path(os.environ.get("LIUQIN_PRESERVE_DIR", dist / "preserve"))
    preserve_src = kernel / "tools/liuqin/module_handoff/kernel"
    if preserve.resolve() != preserve_src.resolve():
        preserve.mkdir(parents=True, exist_ok=True)
        for name in ("liuqin_ramdisk_preserve.c", "Makefile"):
            shutil.copy2(preserve_src / name, preserve / name)
    (preserve / "manifest.h").write_bytes(manifest_header(files, release=release, build=176))
    subprocess.run(
        ["make", "-C", kernel, f"O={out}", f"M={preserve}", "ARCH=arm64", "LLVM=1",
         "KBUILD_BUILD_VERSION=176", "LOCALVERSION=", "modules"],
        env={**os.environ, "PATH": str(toolchain) + ":" + os.environ["PATH"]}, check=True,
    )
    module = preserve / KERNEL_MODULE
    subprocess.run([toolchain / "llvm-strip", "--strip-debug", module], check=True)
    payloads["lib/modules/" + KERNEL_MODULE] = module.read_bytes()
    return files


def main():
    for required in ("lib/modules/modules.load", "lib/modules/modules.dep",
                     "lib/modules/modules.alias", "lib/modules/modules.softdep",
                     "lib/modules/modules.options", "lib/modules/modules.blocklist"):
        if required not in records:
            raise ValueError(f"reference ramdisk missing {required}; "
                             "rerun release/prepare-base.py")
    inventory, stage = make_payloads()
    validate_symbols(inventory)
    for name in ("modules.builtin", "modules.builtin.modinfo", "modules.order"):
        if (out / name).is_file():
            shutil.copyfile(out / name, stage / name)
    payloads = {f"lib/modules/{name}": path.read_bytes() for name, path in inventory.items()}
    # Build the preserve module before depmod so modules.dep covers exactly the
    # module set that ships, including the manifest checker itself.
    files = build_preserve(payloads)
    preserve_dir = Path(os.environ.get("LIUQIN_PRESERVE_DIR", dist / "preserve"))
    shutil.copyfile(preserve_dir / KERNEL_MODULE, stage / KERNEL_MODULE)

    subprocess.run(["depmod", "-b", stage_root, release], check=True)
    generated_dep = (stage / "modules.dep").read_bytes()
    expected_dep = rewrite_dep(generated_dep,
                               set(inventory) | {KERNEL_MODULE}, None)
    generated_rows = {}
    for row in expected_dep.decode("ascii").splitlines():
        name, dependencies = row.split(":")
        generated_rows[Path(name).name] = tuple(Path(dep).name for dep in dependencies.split())
    path = "lib/modules/modules.load"
    first_stage_file = os.environ.get("LIUQIN_FIRST_STAGE_LOAD")
    if first_stage_file:
        source_rows = Path(first_stage_file).read_text().splitlines()
    else:
        source_rows = [row.decode("ascii") for row in records[path].data.splitlines()
                       if row and row != KERNEL_MODULE.encode()]
    original = []
    seen_load = set()
    for row in source_rows:
        row = row.strip()
        if not row or row == KERNEL_MODULE or row in seen_load:
            continue
        seen_load.add(row)
        original.append(row.encode("ascii"))
    # The preserve module must always run last in first stage, after any
    # explicitly requested first-stage helpers.
    for name in first_stage_extra:
        if name not in seen_load:
            original.append(name.encode("ascii"))
            seen_load.add(name)
    original.append(KERNEL_MODULE.encode())
    payloads[path] = b"\n".join(original) + b"\n"
    first_stage_drop = os.environ.get("LIUQIN_FIRST_STAGE_DROP", "")
    if first_stage_drop:
        path = "lib/modules/modules.load"
        rows = payloads.get(path, records[path].data).decode("ascii").splitlines()
        names = {name for name in first_stage_drop.split(":") if name}
        kept = [row for row in rows if Path(row.split()[0]).name not in names]
        payloads[path] = ("\n".join(kept) + "\n").encode()
        print("first-stage modules.load dropped:", sorted(names), flush=True)
    if os.environ.get("LIUQIN_UFS_FIXED_CLOCK") == "1":
        for path in ("lib/modules/modules.options", f"{PREFIX}/modules.options"):
            rows = records[path].data.splitlines()
            for index, row in enumerate(rows):
                if row.split()[:2] == [b"options", b"ufs_qcom"]:
                    rows[index] = row + b" disable_clk_scaling=1"
                    break
            else:
                rows.append(b"options ufs_qcom disable_clk_scaling=1")
            payloads[path] = b"\n".join(rows) + b"\n"
    handoff_extra = {}
    for src in handoff_script_paths():
        path = f"{PREFIX}/{src.name}"
        if path in records:
            payloads[path] = src.read_bytes()
        else:
            handoff_extra[path] = src.read_bytes()
    init_rc = os.environ.get("LIUQIN_HANDOFF_INIT_RC")
    if init_rc:
        payloads[f"{PREFIX}/init.rc"] = Path(init_rc).read_bytes()
    vendor_fstab = os.environ.get("LIUQIN_VENDOR_FSTAB")
    if vendor_fstab:
        fstab = Path(vendor_fstab).read_bytes()
        for path in ("first_stage_ramdisk/fstab.qcom", f"{PREFIX}/fstab.qcom"):
            if path not in records:
                raise ValueError(f"missing fstab in reference ramdisk: {path}")
            payloads[path] = fstab
    for dep_path, prefix in (("lib/modules/modules.dep", ""),
                             (f"{PREFIX}/modules.dep", TARGET + "/")):
        rows = []
        changed = []
        for row in records[dep_path].data.decode("ascii").splitlines():
            module, dependencies = row.split(":")
            module_name = Path(module).name
            old_deps = {Path(dep).name for dep in dependencies.split()}
            new_deps = [dep for dep in generated_rows.get(module_name, ()) if dep not in old_deps]
            if new_deps:
                changed.append(module_name)
            rows.append(row + "".join(" " + prefix + dep for dep in new_deps))
        for name in extra_modules:
            deps = " ".join(prefix + dep for dep in generated_rows[name])
            rows.append(f"{prefix}{name}:" + (f" {deps}" if deps else ""))
        if dep_path == "lib/modules/modules.dep":
            preserve_deps = generated_rows.get(KERNEL_MODULE, ())
            if not any(Path(row.split(":", 1)[0]).name == KERNEL_MODULE for row in rows):
                rows.append(f"{KERNEL_MODULE}:" +
                            (" " + " ".join(preserve_deps) if preserve_deps else ""))
        payloads[dep_path] = ("\n".join(rows) + "\n").encode("ascii")
        print(f"Dependency rows updated in {dep_path}: {', '.join(changed)}")
    added_aliases = set()
    removed_aliases = set()
    for name, module in inventory.items():
        record = records.get(f"lib/modules/{name}")
        old = reference_module(name, record.data) if record is not None else None
        before = set(run("modinfo", "-F", "alias", old).splitlines()) if old and old.is_file() else set()
        after = set(run("modinfo", "-F", "alias", module).splitlines())
        normalized_name = run("modinfo", "-F", "name", module).strip()
        added_aliases.update(f"alias {alias} {normalized_name}" for alias in after - before)
        removed_aliases.update(f"alias {alias} {normalized_name}" for alias in before - after)
    for alias_path in ("lib/modules/modules.alias", f"{PREFIX}/modules.alias"):
        original = records[alias_path].data.decode("ascii").splitlines()
        preserved = [line for line in original if line not in removed_aliases]
        preserved.extend(sorted(added_aliases - set(preserved)))
        payloads[alias_path] = ("\n".join(preserved) + "\n").encode("ascii")
    print(f"Module aliases added: {sorted(added_aliases)}, removed: {sorted(removed_aliases)}")
    files = build_preserve(payloads)
    (stage / KERNEL_MODULE).write_bytes(payloads["lib/modules/" + KERNEL_MODULE])
    subprocess.run(["depmod", "-b", stage_root, release], check=True)
    for record_path in records:
        if record_path.startswith("lib/modules/") and record_path.endswith(".bin"):
            generated = stage / Path(record_path).name
            if generated.is_file():
                payloads[record_path] = generated.read_bytes()

    rebuilt = bytearray()
    for record in archive.members:
        if record.path in payloads:
            rebuilt.extend(raw_record(record.name, payloads[record.path], record.header.ino,
                                      record.header.mode, record.magic, record.header))
        else:
            rebuilt.extend(record.raw)
    next_ino = max(record.header.ino for record in archive.members) + 1
    added = [(f"lib/modules/{name}", payloads[f"lib/modules/{name}"])
             for name in extra_modules]
    preserve_path = f"lib/modules/{KERNEL_MODULE}"
    if preserve_path not in records:
        # A clean base ramdisk built from stock has no preserve module yet;
        # it must still be appended so the handoff manifest is checked in
        # first-stage init.
        added.append((preserve_path, payloads[preserve_path]))
    added.extend(handoff_extra.items())
    for ino, (path, data) in enumerate(added, next_ino):
        rebuilt.extend(raw_record(path, data, ino, 0o100644))
    rebuilt.extend(source[archive.trailer.offset:])
    output = dist / "vendor-rebuilt.cpio"
    output.write_bytes(rebuilt)
    validated = {r.path: r for r in read_vendor_newc(bytes(rebuilt)).members}
    for entry in files:
        record = validated[entry.source[1:]]
        assert hashlib.sha256(record.data).digest() == hashlib.sha256(entry.data).digest()
        assert record.header.uid == 0 and record.header.nlink == 1
    expected_paths = (set(records) | {f"lib/modules/{name}" for name in extra_modules}
                      | set(handoff_extra))
    if preserve_path not in records:
        expected_paths.add(preserve_path)
    assert set(validated) == expected_paths
    assert validated["lib/modules/modules.load"].data.splitlines()[-1] == KERNEL_MODULE.encode()
    subprocess.run(["lz4", "-f", "-l", "-12", "--quiet", output,
                    dist / "vendor_ramdisk.lz4"], check=True)
    print(f"Verified {len(files)} preserve manifest inputs and {len(inventory) + 1} ramdisk modules")


if __name__ == "__main__":
    main()
