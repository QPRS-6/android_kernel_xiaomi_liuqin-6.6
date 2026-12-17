#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare a fixed RAM-only first/second-stage module handoff, never a flash.

Keep the original generic init, policy, stock vendor loader and audited source
request list. Explicit stage selections do not remove any retained payload.
The helper's compiled-in manifest checks every copied file. A separate opt-in
matching module invokes it last in first-stage; Android's standard init_rc
override imports ALL normal boot-script directories in their normal order and
requests read-only memory mounts before the original early-init loader action.
The vendor overlay has only two read-only lower layers, no upper/work directory.
An explicit fs safety gate precedes every installed mount_all until normal
Enforcing and namespace evidence verifies the protected fstab view.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import stat
import struct

from add_debug_ramdisk import Archive, Header, Record, decode_ramdisk, encode_ramdisk, read_newc
from restore_vendor_ramdisk import disable_format_flags
from usb_console_cmdline import config_values
from init_rc_contract import tokenize as tokenize_init_rc


PREFIX = "liuqin_module_handoff"
MODULE = "liuqin_module_handoff.ko"
KERNEL_MODULE = "liuqin_ramdisk_preserve.ko"
TARGET = "/vendor_dlkm/lib/modules"
LOADER_SHA256 = "389d551584b569fab32321bbb6156ed000c1bab3c94b02f57bc23233039532b8"
# Mainline msm.ko is a different display driver that fights the vendor
# msm_drm.ko; pstore_blk/zone would write the dtbo_b block device; the reflash
# touch variant is not shipped. Vendor display (msm_drm.ko), KGSL (msm_kgsl.ko)
# and MMRM (msm-mmrm.ko) are now ABI-verified and are included in the handoff.
EXCLUDED = {"msm.ko", "pstore_blk.ko", "pstore_zone.ko", "synaptics_tcm_reflash.ko"}
ROOT_LABEL = "u:object_r:rootfs:s0"
VENDOR_LABEL = "u:object_r:vendor_file:s0"
CONFIG_LABEL = "u:object_r:vendor_configs_file:s0"
INIT_RC = b"""# TEMPORARY liuqin RAM-only module handoff; original init/services retained.
# Imports reproduce the normal LoadBootScripts order, including all directories.
import /system/etc/init/hw/init.rc
import /system/etc/init
import /system_ext/etc/init
import /vendor/etc/init
import /odm/etc/init
import /product/etc/init

# This action is registered before imported actions, not an override service.
on early-init
    write /proc/sys/vm/watermark_scale_factor 100
    setprop ro.lmk.delay_monitors_until_boot true
    mount none /vendor /dev/liuqin-module-handoff/vendor-original bind
    mount overlay overlay /vendor ro lowerdir=/dev/liuqin-module-handoff/vendor-lower:/dev/liuqin-module-handoff/vendor-original
    mount none /dev/liuqin-module-handoff/modules /vendor_dlkm/lib/modules bind
    write /dev/kmsg "liuqin-module-handoff: requested read-only vendor overlay/module binds; inspect actual mount results"

# Observe the real stock producer; never set or synthesize this property.
on property:vendor.all.modules.ready=1
    write /dev/kmsg "liuqin-module-handoff: observed stock module-attempt completion; unsupported modules remain"

on early-fs
    write /dev/kmsg "liuqin-module-handoff: genuine early-fs action reached"

# OrangeFox/TWRP creates an empty root-owned locksettings.db when it mounts
# /data.  system_server (uid 1000) then cannot open it and crash-loops at
# TrustManagerService.  Change the owner only; never delete a valid database.
on post-fs-data
    chown system system /data/system/locksettings.db

# First boot under the 6.6 kernel can spend longer than the framework's
# default watchdog window in ART's first-boot dexopt.  Do not reduce dexopt
# concurrency here: the stock value finishes sooner, and pack-liuqin.sh scales
# ro.hw_timeout_multiplier so system_server is not killed while it waits.

# Keep the diagnostic safety gate closed unless this build explicitly requests
# release. New builds do not inherit a previous trial's fs authorization.
on fs
    write /dev/kmsg "liuqin-module-handoff: INTENTIONAL fs safety stop before installed mount_all; no userdata mount"
    wait_for_prop sys.liuqin.fs_guard_release 1
    write /dev/kmsg "liuqin-module-handoff: fs gate passed; installed mount_all allowed"
"""
KERNEL_INIT_RC = INIT_RC.replace(
    b"on early-init\n",
    b"on early-init\n"
    b"    mount none /dev/liuqin-module-handoff /dev/liuqin-module-handoff bind\n"
    b"    mount none none /dev/liuqin-module-handoff remount bind ro nosuid nodev noexec\n",
    1,
)


def selected_init_rc(kernel_copy=False, release_fs_guard=False):
    rc = KERNEL_INIT_RC if kernel_copy else INIT_RC
    if release_fs_guard:
        marker = (b'    write /dev/kmsg "liuqin-module-handoff: requested read-only '
                  b'vendor overlay/module binds; inspect actual mount results"\n')
        release = (b'    write /dev/kmsg "liuqin-module-handoff: fs release explicitly requested"\n'
                   b'    setprop sys.liuqin.fs_guard_release 1\n')
        rc = rc.replace(marker, marker + release, 1)
    return rc


@dataclass(frozen=True)
class File:
    source: str
    destination: str
    data: bytes
    label: str

    def entry(self):
        return {"source": self.source, "destination": self.destination,
                "bytes": len(self.data), "sha256": hashlib.sha256(self.data).hexdigest(),
                "label": self.label}


def ordinary_bytes(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"expected an ordinary non-symlink source: {path}")
    return path.read_bytes()


def module_basename(name):
    if not isinstance(name, str) or re.fullmatch(r"[A-Za-z0-9_-]+\.ko", name) is None:
        raise ValueError(f"unsafe/unfamiliar module basename: {name!r}")
    return name


def normalized_module_token(name):
    """Accept only a literal module name, never an alias pattern or path."""
    if not isinstance(name, str) or re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*(?:\.ko)?", name) is None:
        raise ValueError(f"unsafe/unfamiliar module token: {name!r}")
    return name.removesuffix(".ko").replace("-", "_")


def module_request_list(requests, available, description="module request list"):
    """Validate an explicit ordered list of exact, physically supplied filenames."""
    if not isinstance(requests, (list, tuple)) or not requests:
        raise ValueError(f"{description} must be a nonempty ordered list")
    names = tuple(module_basename(name) for name in requests)
    normalized = [normalized_module_token(name) for name in names]
    if len(normalized) != len(set(normalized)):
        raise ValueError(f"duplicate normalized {description}")
    if any(name not in available for name in names):
        raise ValueError(f"{description} has an absent genuine module provider")
    return names


def blocklisted_module_names(data):
    """Parse literal stock blocklist names; repeated stock entries are harmless."""
    result = set()
    for line in data.decode("ascii").splitlines():
        fields = line.split("#", 1)[0].split()
        if not fields:
            continue
        if len(fields) != 2 or fields[0] != "blocklist":
            raise ValueError("invalid literal modules.blocklist record")
        result.add(normalized_module_token(fields[1]))
    return result


def soft_dependency_rows(data):
    """Parse available *and unavailable* literal pre/post declarations, not aliases.

    The returned mapping is keyed by normalized owner name. Provider tokens stay
    literal so a caller can distinguish an absent name from a supplied .ko file.
    Duplicate normalized owners/providers or ambiguous marker order fail closed.
    """
    if data and not data.endswith(b"\n"):
        raise ValueError("unterminated modules.softdep")
    rows = {}
    for number, line in enumerate(data.decode("ascii").splitlines(), 1):
        fields = line.split("#", 1)[0].split()
        if not fields:
            continue
        if len(fields) < 4 or fields[0] != "softdep":
            raise ValueError("invalid literal modules.softdep record")
        owner = normalized_module_token(fields[1])
        if owner in rows:
            raise ValueError("duplicate normalized softdep owner")
        row = {"owner": fields[1], "pre": [], "post": [], "line": number}
        relation, markers, providers = None, set(), set()
        for token in fields[2:]:
            if token in ("pre:", "post:"):
                next_relation = token[:-1]
                if next_relation in markers or (next_relation == "pre" and "post" in markers):
                    raise ValueError("duplicate/out-of-order softdep marker")
                markers.add(next_relation)
                relation = next_relation
                continue
            if relation is None:
                raise ValueError("softdep provider precedes pre/post marker")
            provider = normalized_module_token(token)
            if provider in providers or provider == owner:
                raise ValueError("duplicate normalized/self softdep provider")
            providers.add(provider)
            row[relation].append(token)
        if not providers:
            raise ValueError("empty softdep declaration")
        rows[owner] = row
    return rows


def dependency_closure(graph, roots):
    """Reachability through supplied hard/available-soft providers, rejecting cycles."""
    visited, visiting = set(), set()

    def visit(name):
        if name not in graph:
            raise ValueError("module dependency provider absent: " + name)
        if name in visiting:
            raise ValueError("module dependency cycle: " + name)
        if name in visited:
            return
        visiting.add(name)
        for dependency in graph[name]:
            visit(dependency)
        visiting.remove(name)
        visited.add(name)

    for root in roots:
        visit(root)
    return visited


def rewrite_dep(data, modules, extra_module=MODULE):
    """Rewrite only flat, known 6.6 dependency filenames to the bind target."""
    result, seen = [], set()
    for line in data.decode("ascii").splitlines():
        fields = line.split()
        if not fields or not fields[0].endswith(":"):
            raise ValueError("invalid modules.dep record")
        name = module_basename(fields[0][:-1])
        deps = [module_basename(dep) for dep in fields[1:]]
        if name in seen or name not in modules or any(dep not in modules for dep in deps):
            raise ValueError(f"unknown/duplicate/unavailable dependency: {name}")
        seen.add(name)
        result.append(f"{TARGET}/{name}:" + "".join(f" {TARGET}/{dep}" for dep in deps) + "\n")
    expected = modules - {extra_module} if extra_module else modules
    if seen != expected:
        raise ValueError("6.6 dependency metadata does not cover exactly the original module set")
    if extra_module:
        result.append(f"{TARGET}/{extra_module}:\n")
    return "".join(result).encode("ascii")


def dep_data_with_extras(module_dir, extra_names):
    data = ordinary_bytes(module_dir / "modules.dep")
    present = {line.split(":", 1)[0] for line in data.decode("ascii").splitlines() if line.strip()}
    return data + b"".join(f"{name}:\n".encode("ascii")
                           for name in sorted(extra_names - present))


def dependency_rows(data):
    """Parse only safe flat dependency rows; no inferred/installed ABI graph."""
    rows = {}
    for line in data.decode("ascii").splitlines():
        fields = line.split()
        if not fields or not fields[0].endswith(":"):
            raise ValueError("invalid modules.dep record")
        name = module_basename(fields[0][:-1])
        deps = tuple(module_basename(dep) for dep in fields[1:])
        if name in rows or len(deps) != len(set(deps)) or name in deps:
            raise ValueError("duplicate/self module dependency")
        rows[name] = deps
    return rows


def make_plan(module_dir, vendor_source, handoff_module=None, kernel_copy=False,
              extra_modules=(), release_fs_guard=False, second_stage_requests=None,
              no_format=False):
    """Hash/copy the entire genuine inventory, independently of loader requests.

    None keeps the previous single-request compatibility behavior. An explicit
    second_stage_requests list contains exact available ordinary .ko filenames,
    with normalized uniqueness and the unchanged stock blocklist enforced.
    """
    module_dir, vendor_source = Path(module_dir), Path(vendor_source)
    loader = ordinary_bytes(vendor_source / "vendor_modprobe.sh")
    if hashlib.sha256(loader).hexdigest() != LOADER_SHA256:
        raise ValueError("not the verified installed normal vendor module loader")
    extras = [Path(path) for path in extra_modules]
    extra_names = set()
    for path in extras:
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"extra module must be an ordinary file: {path}")
        name = module_basename(path.name)
        if name in extra_names:
            raise ValueError(f"duplicate extra module: {name}")
        if name in EXCLUDED or name in (MODULE, KERNEL_MODULE):
            raise ValueError(f"reserved extra module name: {name}")
        extra_names.add(name)
    # An explicit extra module replaces a same-named file from module_dir; the
    # baseline archive keeps the old payload until the override is applied.
    paths = sorted(path for path in module_dir.glob("*.ko") if path.name not in extra_names)
    names = {module_basename(path.name) for path in paths}
    names |= extra_names
    if not names or names & (EXCLUDED | {MODULE, KERNEL_MODULE}):
        raise ValueError("empty, excluded, or already-handoff module set")
    normalized = {name[:-3].replace("-", "_") for name in names}
    if len(normalized) != len(names):
        raise ValueError("duplicate normalized kernel module names")
    load = ordinary_bytes(vendor_source / "vendor.modules.load")
    if not load.endswith(b"\n") or not load.splitlines() or load.splitlines()[0] != b"msm_sysstats.ko":
        raise ValueError("unexpected original vendor load list/order")
    for line in load.decode("ascii").splitlines():
        module_basename(line)
    installed_fstab = ordinary_bytes(vendor_source / "fstab.qcom")
    stripped_fstab, changes = disable_format_flags(installed_fstab)
    if changes != 3:
        raise ValueError("unexpected installed fstab format flags; investigate before packing")
    if no_format:
        protected = stripped_fstab
    else:
        # Keep the stock 5.10 formattable flags.  fs_mgr only formats a
        # partition when it has no usable filesystem; dropping the flags
        # prevents a first boot after /metadata or /data was erased.
        protected = installed_fstab
    # Only matching 6.6 files are provided; there is no fallback to hidden 5.10
    # files. The original stock request list remains in vendor_source for audit.
    files = [File(f"/lib/modules/{path.name}", f"modules/{path.name}",
                  ordinary_bytes(path), VENDOR_LABEL) for path in paths]
    for path in extras:
        files.append(File(f"/lib/modules/{path.name}", f"modules/{path.name}",
                          ordinary_bytes(path), VENDOR_LABEL))
    if not kernel_copy:
        if handoff_module is None:
            raise ValueError("usermode-helper plan requires the matching extra module")
        files.append(File(f"/lib/modules/{MODULE}", f"modules/{MODULE}",
                          ordinary_bytes(handoff_module), VENDOR_LABEL))
    # The old default avoids the 317-request background storm when everything is
    # already first-stage. Opt-in stage policy can instead supply real deferred
    # roots. The unchanged loader checks only its synchronous first request; its
    # ready property does not establish successful background loads or probes.
    blocklist = ordinary_bytes(vendor_source / "vendor.modules.blocklist")
    requests = b"msm_sysstats.ko\n"
    if second_stage_requests is not None:
        selected = module_request_list(second_stage_requests, names, "second-stage request list")
        blocked = blocklisted_module_names(blocklist)
        if any(normalized_module_token(name) in blocked for name in selected):
            raise ValueError("blocklisted second-stage root")
        requests = ("\n".join(selected) + "\n").encode("ascii")
    resources = {
        "modules.load": requests,
        "modules.blocklist": blocklist,
        "modules.dep": rewrite_dep(
            dep_data_with_extras(module_dir, extra_names),
            names if kernel_copy else names | {MODULE},
            None if kernel_copy else MODULE),
        "modules.alias": ordinary_bytes(module_dir / "modules.alias"),
        "modules.softdep": ordinary_bytes(module_dir / "modules.softdep"),
    }
    options = ordinary_bytes(module_dir / "modules.options") if (module_dir / "modules.options").exists() else b""
    if b"liuqin_module_handoff" in options or b"liuqin_ramdisk_preserve" in options:
        raise ValueError("existing handoff module options")
    if options and not options.endswith(b"\n"):
        raise ValueError("unterminated module options")
    module_name = KERNEL_MODULE if kernel_copy else MODULE
    resources["modules.options"] = options + f"options {module_name[:-3]} enabled=1\n".encode("ascii")
    for name, data in resources.items():
        files.append(File(f"/{PREFIX}/{name}", f"modules/{name}", data, VENDOR_LABEL))
    files.extend((File(f"/{PREFIX}/init.rc", "init.rc", selected_init_rc(kernel_copy, release_fs_guard),
                       CONFIG_LABEL if kernel_copy else ROOT_LABEL),
                  File(f"/{PREFIX}/fstab.qcom", "vendor-lower/etc/fstab.qcom", protected, CONFIG_LABEL)))
    return files


def manifest_header(files, release="6.6.144-android15-QPRS-4k", build=164):
    if re.fullmatch(r"[A-Za-z0-9_.+-]+", release) is None or type(build) is not int or build < 1:
        raise ValueError("invalid fixed helper kernel identity")
    size = sum(len(file.data) for file in files) + 8 * 1024 * 1024
    header = ("/* Generated fixed manifest; do not edit or read runtime input. */\n"
              f"#define HANDOFF_KERNEL_RELEASE {json.dumps(release)}\n"
              f"#define HANDOFF_KERNEL_BUILD \"#{build}\"\n"
              f"#define HANDOFF_TMPFS_OPTIONS \"mode=0755,uid=0,gid=0,size={size}\"\n"
              "static const struct handoff_file handoff_files[] = {\n")
    seen = set()
    for file in files:
        entry = file.entry()
        if (re.fullmatch(r"/lib/modules/[A-Za-z0-9_-]+\.ko|/" + PREFIX + r"/[A-Za-z0-9_.-]+", file.source) is None or
                file.destination in seen or re.fullmatch(r"(?:modules/)?[A-Za-z0-9_.-]+|vendor-lower/etc/(?:fstab\.qcom|wifi/WCNSS_qcom_cfg\.ini|audio/sku_cape_qssi/audio_policy_configuration\.xml)|vendor-lower/lib/modules/sla\.ko", file.destination) is None):
            raise ValueError("unsafe/duplicate fixed helper manifest path")
        expected_labels = ((ROOT_LABEL, CONFIG_LABEL) if file.destination == "init.rc" else
                           (CONFIG_LABEL,) if file.destination in ("fstab.qcom", "vendor-lower/etc/fstab.qcom",
                                                    "vendor-lower/etc/audio/sku_cape_qssi/audio_policy_configuration.xml") else
                           (VENDOR_LABEL,))
        if file.label not in expected_labels or len(file.data) > 32 * 1024 * 1024:
            raise ValueError("incorrect label or oversized helper manifest file")
        seen.add(file.destination)
        strings = ", ".join(json.dumps(entry[key]) for key in ("source", "destination", "sha256"))
        header += f"\t{{ {strings}, {entry['bytes']}UL, {json.dumps(file.label)} }},\n"
    return (header + "};\n").encode("ascii")


def validate_kernel_copy_config(config):
    values = config_values(config)
    for name in ("CONFIG_ARM64", "CONFIG_TMPFS", "CONFIG_TMPFS_XATTR", "CONFIG_OVERLAY_FS",
                 "CONFIG_MODULES", "CONFIG_MODVERSIONS", "CONFIG_SECURITY_SELINUX", "CONFIG_STATIC_USERMODEHELPER"):
        if values.get(name) != "y":
            raise ValueError(f"RAM-copy handoff requires {name}=y")
    if values.get("CONFIG_STATIC_USERMODEHELPER_PATH") != '\"\"':
        raise ValueError("keep all static usermode helpers disabled; RAM copy must not bypass that setting")
    return values


def write_plan(files, output, release="6.6.144-android15-QPRS-4k", build=164):
    # Reject malformed fixed helpers before creating a partial output plan.
    header = manifest_header(files, release, build)
    for file in files:
        if file.destination == "init.rc":
            tokenize_init_rc(file.data.decode("utf-8"))
    output = Path(output)
    output.mkdir(exist_ok=False)
    for file in files:
        if file.source.startswith(f"/{PREFIX}/"):
            (output / Path(file.source).name).write_bytes(file.data)
    (output / "manifest.h").write_bytes(header)
    (output / "manifest.json").write_text(json.dumps([file.entry() for file in files], indent=2) + "\n")


def raw_record(name, data, ino, mode, magic=b"070701", original=None):
    filename = name.encode("ascii") + b"\0"
    checksum = sum(data) & 0xffffffff if magic == b"070702" else 0
    header = (original._replace(filesize=len(data), namesize=len(filename), check=checksum)
              if original else Header(ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(filename), checksum))
    result = magic + "".join(f"{value:08x}" for value in header).encode("ascii") + filename
    result += b"\0" * (-len(result) % 4)
    result += data
    return result + b"\0" * (-len(result) % 4)


def read_vendor_newc(data):
    """Accept cpio's one initial '.' directory without relaxing generic edits."""
    if len(data) < 112 or data[110:112] != b".\0":
        return read_newc(data)
    magic, digits = data[:6], data[6:110]
    if magic not in (b"070701", b"070702") or re.fullmatch(rb"[0-9a-fA-F]{104}", digits) is None:
        raise ValueError("invalid vendor root newc record")
    header = Header(*(int(digits[i:i + 8], 16) for i in range(0, 104, 8)))
    if (header.namesize != 2 or header.filesize or header.check or
            not stat.S_ISDIR(header.mode) or not header.nlink):
        raise ValueError("vendor '.' root must be an empty directory record")
    root = Record(".", ".", magic, header, b"", data[:112], 0, 112, 112)
    tail = read_newc(data[112:])

    def shifted(record):
        return record._replace(offset=record.offset + 112, data_offset=record.data_offset + 112,
                               end=record.end + 112)

    return Archive((root, *(shifted(record) for record in tail.members)), shifted(tail.trailer), tail.padding)


def check_static_aarch64(helper):
    if (len(helper) < 64 or helper[:6] != b"\x7fELF\x02\x01" or
            struct.unpack_from("<HH", helper, 16) != (2, 183)):
        raise ValueError("helper must be a static AArch64 ELF, not a host/script substitute")
    phoff = struct.unpack_from("<Q", helper, 32)[0]
    entsize, count = struct.unpack_from("<HH", helper, 54)
    if entsize < 56 or not count or phoff + entsize * count > len(helper):
        raise ValueError("invalid helper program headers")
    if any(struct.unpack_from("<I", helper, phoff + i * entsize)[0] in (2, 3) for i in range(count)):
        raise ValueError("helper has an interpreter/dynamic segment; first-stage cannot use it")


def add_handoff_archive(original, module, helper, files, kernel_copy=False,
                        extra_names=(), first_stage_modules=None):
    """Retain/hash every payload while optionally replacing the exact request list.

    first_stage_modules is the *complete ordered list*, including the final
    preservation/handoff module. It must be dependency closed; both stage lists
    together must cover the retained inventory. New extras are not implicitly
    requested in this opt-in mode. None retains every previous default guard
    and the old append-all-extras behavior.
    """
    extra_names = set(extra_names)
    for name in extra_names:
        module_basename(name)
        if name in EXCLUDED or name in (MODULE, KERNEL_MODULE):
            raise ValueError(f"reserved extra module name: {name}")
    extra_name = KERNEL_MODULE if kernel_copy else MODULE
    if kernel_copy:
        if helper is not None:
            raise ValueError("RAM-copy archive must not contain or execute a usermode helper")
    else:
        check_static_aarch64(helper)
    archive = read_vendor_newc(original)
    entries = {record.path: record for record in archive.members}
    module_files = {Path(file.source).name: file for file in files
                    if file.source.startswith("/lib/modules/")}
    if not extra_names <= module_files.keys():
        raise ValueError("extra module absent from compiled manifest")
    for parent in ("lib", "lib/modules"):
        if parent not in entries or not stat.S_ISDIR(entries[parent].header.mode):
            raise ValueError("missing, symlink or non-directory module insertion parent")
    if (f"lib/modules/{MODULE}" in entries or f"lib/modules/{KERNEL_MODULE}" in entries or
            any(path == PREFIX or path.startswith(PREFIX + "/") for path in entries)):
        raise ValueError("existing/conflicting handoff archive content")
    load_record = entries.get("lib/modules/modules.load")
    if load_record is None or not stat.S_ISREG(load_record.header.mode) or not load_record.data.endswith(b"\n"):
        raise ValueError("missing/unfamiliar first-stage module list")
    archive_ko = {Path(path).name for path in entries
                  if path.startswith("lib/modules/") and path.endswith(".ko")}
    override_names = extra_names & archive_ko
    new_names = extra_names - archive_ko
    originals = {Path(file.source).name for file in files if file.source.startswith("/lib/modules/")} \
        - {MODULE} - new_names
    load_names = load_record.data.decode("ascii").splitlines()
    if len(load_names) != len(set(load_names)) or set(load_names) != originals:
        raise ValueError("first-stage module list differs from manifest")
    for file in files:
        name = Path(file.source).name
        if file.source.startswith("/lib/modules/") and name != MODULE and name not in new_names:
            path = file.source.removeprefix("/")
            record = entries.get(path)
            if (record is None or not stat.S_ISREG(record.header.mode) or
                    record.header.uid != 0 or record.header.nlink != 1):
                raise ValueError(f"module record violates first-stage source guards: {path}")
            if name not in override_names and record.data != file.data:
                raise ValueError(f"archive module differs from manifest: {path}")
    if not kernel_copy:
        extra_module = next(file for file in files if file.source == f"/lib/modules/{MODULE}")
        if module != extra_module.data:
            raise ValueError("handoff module differs from helper manifest")
    dep_record = entries.get("lib/modules/modules.dep")
    if (dep_record is None or not stat.S_ISREG(dep_record.header.mode) or
            not dep_record.data.endswith(b"\n")):
        raise ValueError("missing/unfamiliar first-stage dependencies")
    module_names = {Path(file.source).name for file in files if file.source.startswith("/lib/modules/")}
    second_dep = next(file.data for file in files if file.destination == "modules/modules.dep")
    helper_name = None if kernel_copy else MODULE
    dep_set = module_names - new_names - ({helper_name} if helper_name else set())
    original_rows = dependency_rows(dep_record.data)
    if original_rows.keys() != dep_set:
        raise ValueError("first-stage dependency set differs from manifest")
    planned_rows = {}
    for line in second_dep.decode("ascii").splitlines():
        fields = line.split()
        if not fields or not fields[0].endswith(":"):
            raise ValueError("invalid planned dependency row")
        if any(not field.removesuffix(":").startswith(TARGET + "/") for field in fields):
            raise ValueError("planned dependency is outside fixed RAM bind target")
        name = module_basename(fields[0][len(TARGET) + 1:-1])
        deps = tuple(module_basename(field[len(TARGET) + 1:]) for field in fields[1:])
        if name in planned_rows or len(deps) != len(set(deps)) or name in deps:
            raise ValueError("duplicate/self planned dependency")
        planned_rows[name] = deps
    if planned_rows.keys() != module_names:
        raise ValueError("planned dependency set differs from module manifest")
    if any(planned_rows[name] != deps for name, deps in original_rows.items()):
        raise ValueError("existing genuine 6.6 dependency graph changed")
    if any(dep not in module_names for deps in planned_rows.values() for dep in deps):
        raise ValueError("new dependency provider absent from manifest")
    new_dep_rows = {name: (name + ":" + "".join(" " + dep for dep in planned_rows[name]) + "\n").encode("ascii")
                    for name in new_names}
    expected_dep = rewrite_dep(dep_record.data + b"".join(new_dep_rows[name]
                                                         for name in sorted(new_names)),
                               dep_set | new_names, None)
    if helper_name:
        expected_dep += f"{TARGET}/{helper_name}:\n".encode("ascii")
    if expected_dep != second_dep:
        raise ValueError("first-stage dependencies differ from genuine 6.6 helper manifest")
    options = entries.get("lib/modules/modules.options")
    options_data = next(file.data for file in files if file.destination == "modules/modules.options")
    appended_options = f"options {extra_name[:-3]} enabled=1\n".encode("ascii")
    if options and options_data != options.data + appended_options:
        raise ValueError("unexpected original first-stage options")
    selected_first_stage = None
    if first_stage_modules is not None:
        # Apply selections only AFTER the original full inventory, source bytes,
        # dependency graph and options checks above. Deferred records still pass
        # exactly the same hashing/copy guards as requested first-stage records.
        manifest_header(files)
        if len(module_files) != sum(file.source.startswith("/lib/modules/") for file in files):
            raise ValueError("duplicate module manifest source")
        if archive_ko != originals:
            raise ValueError("original archive module inventory differs from full retained manifest")
        inventory = module_names | {extra_name}
        if len({normalized_module_token(name) for name in inventory}) != len(inventory):
            raise ValueError("duplicate normalized retained module inventory")
        selected_first_stage = module_request_list(first_stage_modules, inventory,
                                                   "first-stage request list")
        if selected_first_stage[-1] != extra_name or extra_name in selected_first_stage[:-1]:
            raise ValueError("preservation/handoff module must be requested exactly once and last")
        graph = {name: set(deps) for name, deps in planned_rows.items()}
        graph.setdefault(extra_name, set())
        softdep = next(file.data for file in files if file.destination == "modules/modules.softdep")
        first_softdep = entries.get("lib/modules/modules.softdep")
        if ((first_softdep is not None and (not stat.S_ISREG(first_softdep.header.mode) or
                                            first_softdep.data != softdep)) or
                (first_softdep is None and softdep)):
            raise ValueError("first-stage softdependencies differ from genuine helper manifest")
        normalized_inventory = {normalized_module_token(name): name for name in inventory}
        for owner, row in soft_dependency_rows(softdep).items():
            if owner not in normalized_inventory:
                raise ValueError("softdep owner absent from retained inventory")
            if normalized_inventory[owner] == extra_name:
                raise ValueError("preservation/handoff module must not declare softdependencies")
            graph[normalized_inventory[owner]].update(
                normalized_inventory[token] for token in
                (normalized_module_token(value) for value in row["pre"] + row["post"])
                if token in normalized_inventory)
        if graph[extra_name] or any(extra_name in deps for name, deps in graph.items() if name != extra_name):
            raise ValueError("preservation/handoff dependency is not an ordinary provider")
        dependency_closure(graph, inventory)
        first_closure = dependency_closure(graph, selected_first_stage)
        if first_closure != set(selected_first_stage):
            raise ValueError("explicit first-stage subset is not dependency closed")
        second_load = next(file.data for file in files if file.destination == "modules/modules.load")
        if not second_load.endswith(b"\n"):
            raise ValueError("unterminated second-stage request list")
        second = module_request_list(second_load.decode("ascii").splitlines(),
                                     module_names - {MODULE, KERNEL_MODULE},
                                     "second-stage request list")
        blocked = blocklisted_module_names(next(file.data for file in files
                                                if file.destination == "modules/modules.blocklist"))
        if any(normalized_module_token(name) in blocked for name in second):
            raise ValueError("blocklisted second-stage root")
        second_closure = dependency_closure(graph, second)
        if any(normalized_module_token(name) in blocked for name in second_closure - first_closure):
            raise ValueError("new blocklisted second-stage dependency provider")
        if first_closure | second_closure != inventory:
            raise ValueError("incomplete first/second-stage module coverage")
        # All suffix jobs start from the SAME completed synchronous prefix. A
        # numerical request order must not masquerade as serial provider loads.
        prefix = first_closure | dependency_closure(graph, second[:1])
        parallel_new = set()
        for root in second[1:]:
            new_modules = dependency_closure(graph, (root,)) - prefix
            if new_modules & parallel_new:
                raise ValueError("nonserial background module provider overlap")
            parallel_new.update(new_modules)
    used = {record.header.ino for record in archive.members + (archive.trailer,)}
    next_ino = 1

    def new(name, data, mode):
        nonlocal next_ino
        while next_ino in used:
            next_ino += 1
        used.add(next_ino)
        result = raw_record(name, data, next_ino, mode, archive.trailer.magic)
        next_ino += 1
        return result

    extra_payload = {Path(file.source).name: file.data for file in files
                     if file.source.startswith("/lib/modules/")
                     and Path(file.source).name in override_names}
    result = bytearray()
    for record in archive.members:
        if record.path == "lib/modules/modules.load":
            data = (("\n".join(selected_first_stage) + "\n").encode("ascii")
                    if selected_first_stage is not None else
                    record.data + b"".join(name.encode("ascii") + b"\n"
                                           for name in sorted(new_names))
                    + extra_name.encode("ascii") + b"\n")
        elif record.path == "lib/modules/modules.dep":
            data = record.data + b"".join(new_dep_rows[name]
                                          for name in sorted(new_names)) \
                + extra_name.encode("ascii") + b":\n"
        elif record.path.startswith("lib/modules/") and \
                Path(record.path).name in extra_payload:
            result.extend(raw_record(record.name, extra_payload[Path(record.path).name],
                                     record.header.ino, record.header.mode,
                                     record.magic, record.header))
            continue
        elif record.path == "lib/modules/modules.options":
            data = options_data
        else:
            result.extend(record.raw)
            continue
        result.extend(raw_record(record.name, data, record.header.ino, record.header.mode,
                                 record.magic, record.header))
    if options is None:
        result.extend(new("lib/modules/modules.options", options_data, stat.S_IFREG | 0o644))
    result.extend(new(f"lib/modules/{extra_name}", module, stat.S_IFREG | 0o644))
    for file in sorted((f for f in files
                        if Path(f.source).name in new_names), key=lambda f: f.source):
        result.extend(new(file.source.removeprefix("/"), file.data, stat.S_IFREG | 0o644))
    result.extend(new(PREFIX, b"", stat.S_IFDIR | 0o755))
    if not kernel_copy:
        result.extend(new(f"{PREFIX}/prepare", helper, stat.S_IFREG | 0o755))
    for file in files:
        if file.source.startswith(f"/{PREFIX}/"):
            result.extend(new(file.source.removeprefix("/"), file.data, stat.S_IFREG | 0o644))
    result.extend(original[archive.trailer.offset:])
    edited = bytes(result)
    check = {record.path: record for record in read_vendor_newc(edited).members}
    for name, file in module_files.items():
        record = check.get(file.source.removeprefix("/"))
        if (record is None or not stat.S_ISREG(record.header.mode) or
                record.header.uid != 0 or record.header.nlink != 1 or record.data != file.data):
            raise ValueError(f"packed module differs from compiled manifest: {name}")
    writable = {"lib/modules/modules.load", "lib/modules/modules.dep",
                "lib/modules/modules.options"}
    writable |= {f"lib/modules/{name}" for name in override_names}
    for path, record in entries.items():
        if path not in writable and check[path].raw != record.raw:
            raise ValueError(f"an unrelated original record changed: {path}")
    return edited


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module_dir", type=Path)
    parser.add_argument("vendor_source", type=Path)
    parser.add_argument("handoff_module", type=Path)
    parser.add_argument("plan_dir", type=Path)
    parser.add_argument("--input-ramdisk", type=Path)
    parser.add_argument("--helper", type=Path)
    parser.add_argument("--output-ramdisk", type=Path)
    parser.add_argument("--kernel-copy", action="store_true", help="fixed first-stage VFS RAM copy; no helper")
    parser.add_argument("--kernel-config", type=Path, help="matching config; required for --kernel-copy")
    parser.add_argument("--release-fs-guard", action="store_true",
                        help="explicitly approved fs trial only; allow installed mount_all (default: stopped)")
    parser.add_argument("--no-format", action="store_true",
                        help="strip fs_mgr formattable flags (bring-up only; breaks first boot on erased metadata/data)")
    parser.add_argument("--extra-module", type=Path, action="append", default=[],
                        help="additional genuine 6.6 module to add to the ramdisk/plan")
    parser.add_argument("--expected-build", type=int, default=164)
    args = parser.parse_args()
    if args.kernel_copy:
        if args.kernel_config is None or args.helper is not None:
            parser.error("--kernel-copy requires --kernel-config and refuses --helper")
        validate_kernel_copy_config(ordinary_bytes(args.kernel_config).decode())
    files = make_plan(args.module_dir, args.vendor_source, args.handoff_module, args.kernel_copy,
                      args.extra_module, args.release_fs_guard, no_format=args.no_format)
    if not any((args.input_ramdisk, args.helper, args.output_ramdisk)):
        write_plan(files, args.plan_dir, build=args.expected_build)
        print(f"Prepared fixed {len(files)}-file helper manifest; no image/flash/device operations")
        return
    if not all((args.input_ramdisk, args.output_ramdisk)) or (not args.kernel_copy and not args.helper):
        parser.error("packing requires --input-ramdisk, --helper and --output-ramdisk together")
    if ordinary_bytes(args.plan_dir / "manifest.h") != manifest_header(files, build=args.expected_build):
        raise ValueError("helper's plan changed since compilation")
    for file in files:
        if file.source.startswith(f"/{PREFIX}/") and ordinary_bytes(args.plan_dir / Path(file.source).name) != file.data:
            raise ValueError("compiled helper resource changed")
    if args.output_ramdisk.exists() or args.output_ramdisk.is_symlink():
        raise ValueError("output must be a new file; no image is overwritten")
    raw, kind = decode_ramdisk(ordinary_bytes(args.input_ramdisk))
    helper = ordinary_bytes(args.helper) if args.helper is not None else None
    edited = add_handoff_archive(raw, ordinary_bytes(args.handoff_module), helper, files,
                                args.kernel_copy,
                                {path.name for path in args.extra_module})
    encoded = encode_ramdisk(edited, kind)
    roundtrip, output_kind = decode_ramdisk(encoded)
    if roundtrip != edited or output_kind != kind:
        raise ValueError("handoff compression roundtrip differs")
    with args.output_ramdisk.open("xb") as fh:
        fh.write(encoded)
    print("Added opt-in last first-stage helper; originals retained except module list/dep/options")
    print("No readiness setting, ABI bypass, policy change, partition access or automatic formatting")


if __name__ == "__main__":
    main()
