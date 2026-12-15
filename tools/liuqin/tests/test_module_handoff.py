#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""RAM-only handoff: guarded defaults, explicit stages and exact retained payloads."""
import hashlib
import json
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import prepare_module_handoff as handoff
from add_debug_ramdisk import read_newc
from test_debug_ramdisk import entry, newc


def static_elf():
    data = bytearray(120)
    data[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<HH", data, 16, 2, 183)
    struct.pack_into("<Q", data, 32, 64)
    struct.pack_into("<HH", data, 54, 56, 1)
    struct.pack_into("<I", data, 64, 1)
    return bytes(data)


class ModuleHandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="liuqin-module-handoff-test-", dir="/tmp/opencode")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.modules = self.root / "modules"
        self.vendor = self.root / "vendor"
        self.modules.mkdir()
        self.vendor.mkdir()
        (self.modules / "msm_sysstats.ko").write_bytes(b"matching-sysstats")
        (self.modules / "qcom_dma_heaps.ko").write_bytes(b"matching-heaps")
        (self.modules / "modules.dep").write_bytes(b"msm_sysstats.ko: qcom_dma_heaps.ko\nqcom_dma_heaps.ko:\n")
        (self.modules / "modules.alias").write_bytes(b"# genuine aliases retained\n")
        (self.modules / "modules.softdep").write_bytes(b"")
        self.extra = self.root / "liuqin_module_handoff.ko"
        self.extra.write_bytes(b"extra matching module")
        self.loader = b"fixture loader, not executed\n"
        (self.vendor / "vendor_modprobe.sh").write_bytes(self.loader)
        (self.vendor / "vendor.modules.load").write_bytes(b"msm_sysstats.ko\nqseecom-mod.ko\nmsm_drm.ko\nmsm_drm.ko\n")
        (self.vendor / "vendor.modules.blocklist").write_bytes(b"blocklist llcc_perfmon\n")
        self.fstab = (b"# retained comment\n"
                      b"metadata /metadata ext4 noatime wait,check,formattable,first_stage_mount\n"
                      b"userdata /data f2fs inlinecrypt latemount,wait,formattable,fileencryption=wrappedkey_v0\n"
                      b"qmcs /mnt/vendor/qmcs vfat noatime wait,check,formattable\n")
        (self.vendor / "fstab.qcom").write_bytes(self.fstab)
        self.loader_guard = patch.object(handoff, "LOADER_SHA256", hashlib.sha256(self.loader).hexdigest())
        self.loader_guard.start()
        self.addCleanup(self.loader_guard.stop)

    def plan(self):
        return handoff.make_plan(self.modules, self.vendor, self.extra)

    def vendor_archive(self, options=False, softdep=False):
        entries = [entry("lib", stat.S_IFDIR | 0o755), entry("lib/modules", stat.S_IFDIR | 0o755)]
        for path in sorted(self.modules.glob("*.ko")):
            entries.append(entry("lib/modules/" + path.name, data=path.read_bytes()))
        entries.extend((entry("lib/modules/modules.load", data=b"msm_sysstats.ko\nqcom_dma_heaps.ko\n"),
                        entry("lib/modules/modules.dep", data=(self.modules / "modules.dep").read_bytes()),
                        entry("fstab.qcom", data=b"original protected fstab retained verbatim\n"),
                        entry("avb", stat.S_IFDIR | 0o755), entry("avb/key", data=b"genuine key bytes")))
        if options:
            entries.append(entry("lib/modules/modules.options", data=b"options original retained=1\n"))
        if softdep:
            entries.append(entry("lib/modules/modules.softdep", data=(self.modules / "modules.softdep").read_bytes()))
        return newc(entries, magic=b"070702")

    def test_original_vendor_requests_duplicates_and_blocklist_are_unchanged(self):
        files = {file.destination: file for file in self.plan()}
        self.assertEqual(files["modules/modules.load"].data, b"msm_sysstats.ko\n")
        self.assertEqual(files["modules/modules.blocklist"].data, (self.vendor / "vendor.modules.blocklist").read_bytes())
        self.assertFalse(any(file.source.startswith("/vendor/") for file in files.values()))

    def test_formattable_flags_kept_by_default_and_only_removed_on_request(self):
        protected = next(file.data for file in self.plan() if file.destination == "vendor-lower/etc/fstab.qcom")
        self.assertEqual(protected, self.fstab)
        stopped = next(file.data for file in handoff.make_plan(
            self.modules, self.vendor, self.extra, no_format=True)
            if file.destination == "vendor-lower/etc/fstab.qcom")
        self.assertEqual(stopped, self.fstab.replace(b",formattable", b""))
        self.assertIn(b"fileencryption=wrappedkey_v0", stopped)
        self.assertIn(b"inlinecrypt", stopped)
        self.assertIn(b"latemount", stopped)

    def test_actual_6_6_dependencies_not_the_installed_kgsl_chain(self):
        dep = next(file.data for file in self.plan() if file.destination == "modules/modules.dep")
        self.assertEqual(dep, b"/vendor_dlkm/lib/modules/msm_sysstats.ko: /vendor_dlkm/lib/modules/qcom_dma_heaps.ko\n"
                         b"/vendor_dlkm/lib/modules/qcom_dma_heaps.ko:\n"
                         b"/vendor_dlkm/lib/modules/liuqin_module_handoff.ko:\n")
        self.assertNotIn(b"msm_kgsl", dep)

    def test_incomplete_duplicate_unknown_absolute_or_traversing_dependencies_refused(self):
        for data in (b"msm_sysstats.ko:\n", b"msm_sysstats.ko: missing.ko\nqcom_dma_heaps.ko:\n",
                     b"msm_sysstats.ko:\nmsm_sysstats.ko:\nqcom_dma_heaps.ko:\n",
                     b"/vendor/lib/modules/msm_sysstats.ko:\n", b"../msm_sysstats.ko:\n", b"bad syntax\n"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                handoff.rewrite_dep(data, {"msm_sysstats.ko", "qcom_dma_heaps.ko", handoff.MODULE})

    def test_different_loader_order_or_format_flags_refused(self):
        for name, data in (("vendor_modprobe.sh", b"different installed loader"),
                           ("vendor.modules.load", b"mdt_loader.ko\nmsm_sysstats.ko\n"),
                           ("fstab.qcom", b"userdata /data f2fs rw wait,formattable\n")):
            path = self.vendor / name
            original = path.read_bytes()
            path.write_bytes(data)
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.plan()
            path.write_bytes(original)

    def test_unvalidated_graphics_and_block_backed_logging_refused(self):
        for name in ("msm.ko", "pstore_blk.ko", "pstore_zone.ko", "synaptics_tcm_reflash.ko"):
            path = self.modules / name
            path.write_bytes(b"must not ship")
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.plan()
            path.unlink()

    def test_abi_verified_display_kgsl_mmrm_are_now_acceptance_checked_not_excluded(self):
        # The vendor display/KGSL/MMRM modules are ABI-verified; removing them
        # from EXCLUDED means a stray same-named file is now subject to normal
        # dependency/ABI validation rather than the excluded-name rejection.
        self.assertNotIn("msm_drm.ko", handoff.EXCLUDED)
        self.assertNotIn("msm_kgsl.ko", handoff.EXCLUDED)
        self.assertNotIn("msm-mmrm.ko", handoff.EXCLUDED)
        self.assertIn("msm.ko", handoff.EXCLUDED)
        # A same-named module without a matching dependency row must now fail
        # on the dependency graph, not on the excluded-name guard.
        path = self.modules / "msm_drm.ko"
        path.write_bytes(b"matching display")
        with self.assertRaises(ValueError):
            self.plan()
        path.unlink()

    def test_symlink_file_source_and_normalized_name_collision_refused(self):
        path = self.modules / "msm_sysstats.ko"
        data = path.read_bytes()
        path.unlink()
        path.symlink_to(self.extra)
        with self.assertRaises(ValueError):
            self.plan()
        path.unlink()
        path.write_bytes(data)
        (self.modules / "qcom-dma-heaps.ko").write_bytes(b"collision")
        with self.assertRaises(ValueError):
            self.plan()

    def test_fixed_manifest_hashes_paths_labels_and_identity(self):
        files = self.plan()
        header = handoff.manifest_header(files).decode()
        self.assertIn('#define HANDOFF_KERNEL_RELEASE "6.6.144-android15-QPRS-4k"', header)
        self.assertIn('#define HANDOFF_KERNEL_BUILD "#164"', header)
        self.assertIn("u:object_r:vendor_configs_file:s0", header)
        for file in files:
            self.assertIn(hashlib.sha256(file.data).hexdigest(), header)
        for file in (handoff.File("/lib/modules/../init", "init.rc", b"", handoff.ROOT_LABEL),
                     handoff.File("/lib/modules/test.ko", "../escape", b"", handoff.VENDOR_LABEL),
                     handoff.File("/lib/modules/test.ko", "modules/test.ko", b"", "invented_label")):
            with self.subTest(file=file), self.assertRaises(ValueError):
                handoff.manifest_header([file])
        with self.assertRaises(ValueError):
            handoff.manifest_header([files[0], files[0]])

    def test_all_default_init_directories_and_action_order_retained_no_fake_ready(self):
        rc = handoff.INIT_RC.decode()
        imports = [line for line in rc.splitlines() if line.startswith("import ")]
        self.assertEqual(imports, ["import " + path for path in ("/system/etc/init/hw/init.rc", "/system/etc/init",
                         "/system_ext/etc/init", "/vendor/etc/init", "/odm/etc/init", "/product/etc/init")])
        self.assertIn("on early-init", rc)
        # New diagnostic builds must not inherit a previous trial's fs release.
        self.assertNotIn("setprop sys.liuqin.fs_guard_release 1", rc)
        self.assertNotIn("pm.dexopt.first-boot.concurrency", rc)
        self.assertNotIn("modules.ready", rc.replace("on property:vendor.all.modules.ready=1", ""))
        self.assertNotIn("service ", rc)
        self.assertNotIn("override", rc.replace("not an override service", ""))
        self.assertNotIn("trigger late-init", rc)
        self.assertIn("on property:vendor.all.modules.ready=1", rc)
        self.assertIn("unsupported modules remain", rc)
        self.assertIn("mount overlay overlay /vendor ro lowerdir=", rc)
        self.assertNotIn("upperdir=", rc)
        self.assertNotIn("workdir=", rc)
        self.assertNotIn("/vendor/etc/fstab.qcom bind", rc)
        self.assertIn("on fs\n", rc)
        self.assertIn("wait_for_prop sys.liuqin.fs_guard_release 1", rc)
        self.assertIn("INTENTIONAL fs safety stop", rc)

    def test_archive_only_changes_module_load_options_and_additions(self):
        raw = self.vendor_archive()
        result = handoff.add_handoff_archive(raw, self.extra.read_bytes(), static_elf(), self.plan())
        before, after = read_newc(raw), read_newc(result)
        old = {record.path: record for record in before.members}
        edited = {record.path: record for record in after.members}
        for path, record in old.items():
            if path not in ("lib/modules/modules.load", "lib/modules/modules.dep"):
                self.assertEqual(record.raw, edited[path].raw, path)
        self.assertEqual(edited["lib/modules/modules.load"].data,
                         old["lib/modules/modules.load"].data + b"liuqin_module_handoff.ko\n")
        self.assertEqual(edited["lib/modules/modules.dep"].data,
                         old["lib/modules/modules.dep"].data + b"liuqin_module_handoff.ko:\n")
        self.assertEqual(before.trailer.raw, after.trailer.raw)
        self.assertEqual(before.padding, after.padding)
        self.assertEqual(edited["liuqin_module_handoff/prepare"].header.mode, stat.S_IFREG | 0o755)
        self.assertEqual(edited["liuqin_module_handoff/fstab.qcom"].data, self.fstab)
        self.assertEqual(edited["liuqin_module_handoff/modules.load"].data, b"msm_sysstats.ko\n")
        self.assertIn(b"enabled=1", edited["lib/modules/modules.options"].data)

    def test_existing_options_preserved_and_inconsistent_manifest_refused(self):
        (self.modules / "modules.options").write_bytes(b"options original retained=1\n")
        raw = self.vendor_archive(options=True)
        result = handoff.add_handoff_archive(raw, self.extra.read_bytes(), static_elf(), self.plan())
        entries = {record.path: record for record in read_newc(result).members}
        self.assertEqual(entries["lib/modules/modules.options"].data,
                         b"options original retained=1\noptions liuqin_module_handoff enabled=1\n")
        with self.assertRaises(ValueError):
            handoff.add_handoff_archive(raw, b"different extra module", static_elf(), self.plan())

    def test_archive_mismatch_existing_handoff_or_symlink_parent_refused(self):
        raw = self.vendor_archive()
        edited = handoff.add_handoff_archive(raw, self.extra.read_bytes(), static_elf(), self.plan())
        with self.assertRaises(ValueError):
            handoff.add_handoff_archive(edited, self.extra.read_bytes(), static_elf(), self.plan())
        with self.assertRaises(ValueError):
            handoff.add_handoff_archive(raw.replace(b"matching-heaps", b"different-data"), self.extra.read_bytes(), static_elf(), self.plan())
        for parent in ("lib", "lib/modules"):
            members = []
            for record in read_newc(raw).members:
                members.append(entry(record.path, stat.S_IFLNK | 0o777, b"/escape") if record.path == parent
                               else entry(record.path, record.header.mode, record.data))
            with self.subTest(parent=parent), self.assertRaises(ValueError):
                handoff.add_handoff_archive(newc(members), self.extra.read_bytes(), static_elf(), self.plan())

    def test_cpio_initial_root_directory_preserved_without_relaxing_generic_parser(self):
        raw = self.vendor_archive()
        root = handoff.raw_record(".", b"", 10000, stat.S_IFDIR | 0o755, b"070702")
        combined = root + raw
        with self.assertRaises(ValueError):
            read_newc(combined)
        parsed = handoff.read_vendor_newc(combined)
        self.assertEqual(parsed.members[0].raw, root)
        self.assertEqual(parsed.members[1].offset, len(root))
        result = handoff.add_handoff_archive(combined, self.extra.read_bytes(), static_elf(), self.plan())
        self.assertTrue(result.startswith(root))
        self.assertEqual(handoff.read_vendor_newc(result).trailer.raw, parsed.trailer.raw)
        for invalid in (handoff.raw_record(".", b"bad", 10000, stat.S_IFDIR | 0o755),
                        handoff.raw_record(".", b"", 10000, stat.S_IFREG | 0o644)):
            with self.subTest(root=invalid), self.assertRaises(ValueError):
                handoff.read_vendor_newc(invalid + raw)

    def test_script_host_elf_dynamic_or_damaged_helper_refused(self):
        valid = static_elf()
        handoff.check_static_aarch64(valid)
        bad = []
        for offset, fmt, value in ((18, "<H", 62), (16, "<H", 3), (64, "<I", 3), (64, "<I", 2), (32, "<Q", 4096)):
            data = bytearray(valid)
            struct.pack_into(fmt, data, offset, value)
            bad.append(bytes(data))
        for data in (*bad, b"#!/vendor/bin/sh\n", valid[:60]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                handoff.check_static_aarch64(data)

    def test_plan_publishes_only_new_directory_and_nonmodule_resources(self):
        dest = self.root / "plan"
        files = self.plan()
        handoff.write_plan(files, dest)
        self.assertEqual((dest / "manifest.h").read_bytes(), handoff.manifest_header(files))
        self.assertEqual(json.loads((dest / "manifest.json").read_text()), [file.entry() for file in files])
        self.assertFalse(list(dest.glob("*.ko")))
        with self.assertRaises(FileExistsError):
            handoff.write_plan(files, dest)

    def test_malformed_init_quote_rejected_before_plan_output_is_created(self):
        files = self.plan()
        changed = [handoff.File(file.source, file.destination,
                   b'on boot\n    exec -- /vendor/bin/sh -c "unclosed\n'
                   if file.destination == "init.rc" else file.data, file.label)
                   for file in files]
        output = self.root / "malformed-init-plan"
        with self.assertRaisesRegex(ValueError, "unterminated quoted"):
            handoff.write_plan(changed, output)
        self.assertFalse(output.exists())

    def test_helper_has_first_stage_tmpfs_hash_readback_and_readonly_guards(self):
        text = (KERNEL / "tools/liuqin/module_handoff/prepare.c").read_text()
        self.assertIn('#define HANDOFF_INIT_EXE "/init"', text)
        self.assertIn("strcmp(exe, HANDOFF_INIT_EXE)", text)
        self.assertIn("fs.f_type != TMPFS_MAGIC", text)
        self.assertIn("O_EXCL | O_NOFOLLOW", text)
        self.assertIn("MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC", text)
        self.assertIn("hash_fd(output, -1", text)
        self.assertIn("umount2(HANDOFF_ROOT, 0)", text)
        self.assertNotIn("MNT_DETACH", text)
        for command in ("system(", "execv(", "finit_module(", "init_module(", "setprop(", "setenforce("):
            self.assertNotIn(command, text)
        module = (KERNEL / "tools/liuqin/module_handoff/liuqin_module_handoff.c").read_text()
        self.assertIn("if (!enabled)", module)
        self.assertIn("UMH_WAIT_PROC", module)
        self.assertIn("CONFIG_STATIC_USERMODEHELPER_PATH[0]", module)
        self.assertIn("-EOPNOTSUPP", module)
        self.assertNotIn("vendor.all.modules.ready", module)

    def test_kernel_copy_keeps_static_umh_disabled_and_requires_backing_xattrs(self):
        config = "\n".join(name + "=y" for name in ("CONFIG_ARM64", "CONFIG_TMPFS", "CONFIG_TMPFS_XATTR", "CONFIG_OVERLAY_FS",
                              "CONFIG_MODULES", "CONFIG_MODVERSIONS", "CONFIG_SECURITY_SELINUX", "CONFIG_STATIC_USERMODEHELPER"))
        config += '\nCONFIG_STATIC_USERMODEHELPER_PATH=""\n'
        handoff.validate_kernel_copy_config(config)
        for changed in (config.replace("CONFIG_TMPFS_XATTR=y", "# CONFIG_TMPFS_XATTR is not set"),
                        config.replace('CONFIG_STATIC_USERMODEHELPER_PATH=""', 'CONFIG_STATIC_USERMODEHELPER_PATH="/helper"'),
                        config.replace("CONFIG_STATIC_USERMODEHELPER=y", "# CONFIG_STATIC_USERMODEHELPER is not set")):
            with self.subTest(config=changed), self.assertRaises(ValueError):
                handoff.validate_kernel_copy_config(changed)

    def test_kernel_copy_manifest_is_noncircular_and_preserves_fs_stop(self):
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True)
        self.assertEqual(len(files), 10)
        self.assertEqual({file.source for file in files if file.source.startswith("/lib/modules/")},
                         {"/lib/modules/msm_sysstats.ko", "/lib/modules/qcom_dma_heaps.ko"})
        self.assertFalse(any(handoff.KERNEL_MODULE in file.source or handoff.MODULE in file.source for file in files))
        rc = next(file.data for file in files if file.destination == "init.rc")
        self.assertEqual(next(file.label for file in files if file.destination == "init.rc"), handoff.CONFIG_LABEL)
        self.assertEqual(rc, handoff.KERNEL_INIT_RC)
        self.assertIn(b"remount bind ro nosuid nodev noexec", rc)
        self.assertIn(b"wait_for_prop sys.liuqin.fs_guard_release 1", rc)
        setprops = [line.strip() for line in rc.splitlines() if line.strip().startswith(b"setprop")]
        self.assertNotIn(b"setprop sys.liuqin.fs_guard_release 1", setprops)
        self.assertNotIn(b"setprop pm.dexopt.first-boot.concurrency 1", setprops)
        self.assertNotIn(b"modules.ready", rc.replace(b"on property:vendor.all.modules.ready=1", b""))
        header = handoff.manifest_header(files, build=165)
        self.assertIn(b'#define HANDOFF_KERNEL_BUILD "#165"', header)
        self.assertNotIn(handoff.KERNEL_MODULE.encode(), header)

    def test_kernel_copy_archive_contains_no_helper_and_retains_original_records(self):
        raw = self.vendor_archive()
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True)
        result = handoff.add_handoff_archive(raw, b"matching kernel-copy module", None, files, kernel_copy=True)
        old = {record.path: record for record in read_newc(raw).members}
        edited = {record.path: record for record in read_newc(result).members}
        self.assertIn("lib/modules/liuqin_ramdisk_preserve.ko", edited)
        self.assertNotIn("lib/modules/liuqin_module_handoff.ko", edited)
        self.assertNotIn("liuqin_module_handoff/prepare", edited)
        for path, record in old.items():
            if path not in ("lib/modules/modules.load", "lib/modules/modules.dep"):
                self.assertEqual(record.raw, edited[path].raw, path)
        self.assertEqual(edited["lib/modules/modules.load"].data,
                         old["lib/modules/modules.load"].data + b"liuqin_ramdisk_preserve.ko\n")
        self.assertEqual(edited["lib/modules/modules.dep"].data,
                         old["lib/modules/modules.dep"].data + b"liuqin_ramdisk_preserve.ko:\n")
        with self.assertRaises(ValueError):
            handoff.add_handoff_archive(raw, b"extra", static_elf(), files, kernel_copy=True)

    def test_fs_release_requires_explicit_plan_option_and_never_sets_module_ready(self):
        for kernel_copy in (False, True):
            with self.subTest(kernel_copy=kernel_copy):
                stopped = handoff.make_plan(self.modules, self.vendor, self.extra, kernel_copy)
                released = handoff.make_plan(self.modules, self.vendor, self.extra, kernel_copy,
                                             release_fs_guard=True)
                original_rc = next(file.data for file in stopped if file.destination == "init.rc")
                released_rc = next(file.data for file in released if file.destination == "init.rc")
                self.assertNotIn(b"setprop sys.liuqin.fs_guard_release 1", original_rc)
                properties = [line.strip() for line in released_rc.splitlines()
                              if line.strip().startswith(b"setprop")]
                self.assertEqual(properties.count(b"setprop sys.liuqin.fs_guard_release 1"), 1)
                self.assertNotIn(b"setprop pm.dexopt.first-boot.concurrency 1", properties)
                self.assertNotIn(b"setprop vendor.all.modules.ready", released_rc)
                self.assertNotIn(b"persist.sys.usb.config", released_rc)
                self.assertLess(released_rc.index(b"setprop sys.liuqin.fs_guard_release 1"),
                                released_rc.index(b"on fs\n"))
                changed = [before.destination for before, after in zip(stopped, released)
                           if before != after]
                self.assertEqual(changed, ["init.rc"])
                self.assertNotEqual(handoff.manifest_header(stopped), handoff.manifest_header(released))

    def test_extra_module_is_in_archive_load_list_and_hash_manifest(self):
        extra = self.root / "new_driver.ko"
        extra.write_bytes(b"matching extra 6.6 driver")
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=[extra])
        raw = self.vendor_archive()
        result = handoff.add_handoff_archive(raw, b"preserve", None, files, kernel_copy=True,
                                             extra_names={extra.name})
        old = {r.path: r for r in read_newc(raw).members}
        after = {r.path: r for r in read_newc(result).members}
        record = after["lib/modules/new_driver.ko"]
        self.assertEqual(record.data, extra.read_bytes())
        self.assertEqual((record.header.uid, record.header.nlink), (0, 1))
        self.assertTrue(stat.S_ISREG(record.header.mode))
        self.assertEqual(after["lib/modules/modules.load"].data,
                         old["lib/modules/modules.load"].data +
                         b"new_driver.ko\nliuqin_ramdisk_preserve.ko\n")
        self.assertIn(b"new_driver.ko:\n", after["lib/modules/modules.dep"].data)
        self.assertIn(hashlib.sha256(extra.read_bytes()).hexdigest().encode(),
                      handoff.manifest_header(files))
        for path, record in old.items():
            if path not in ("lib/modules/modules.load", "lib/modules/modules.dep"):
                self.assertEqual(record.raw, after[path].raw, path)

    def test_module_override_retains_dependency_graph_and_original_record_metadata(self):
        replacement = self.root / "qcom_dma_heaps.ko"
        replacement.write_bytes(b"new matching heap driver, different length")
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  extra_modules=[replacement])
        raw = self.vendor_archive()
        result = handoff.add_handoff_archive(raw, b"preserve", None, files, kernel_copy=True,
                                             extra_names={replacement.name})
        old = {r.path: r for r in read_newc(raw).members}
        after = {r.path: r for r in read_newc(result).members}
        before = old["lib/modules/qcom_dma_heaps.ko"]
        edited = after[before.path]
        self.assertEqual(edited.data, replacement.read_bytes())
        self.assertEqual(edited.header._replace(filesize=before.header.filesize,
                                                check=before.header.check), before.header)
        self.assertEqual(after["lib/modules/modules.load"].data,
                         old["lib/modules/modules.load"].data + b"liuqin_ramdisk_preserve.ko\n")
        dep = next(f.data for f in files if f.destination == "modules/modules.dep")
        self.assertEqual(dep, b"/vendor_dlkm/lib/modules/msm_sysstats.ko: "
                          b"/vendor_dlkm/lib/modules/qcom_dma_heaps.ko\n"
                          b"/vendor_dlkm/lib/modules/qcom_dma_heaps.ko:\n")

    def test_new_driver_keeps_actual_dependencies_in_both_stages(self):
        extra = self.root / "qseecom-mod.ko"
        extra.write_bytes(b"matching synthetic driver")
        raw = self.vendor_archive()
        (self.modules / "modules.dep").write_bytes(
            (self.modules / "modules.dep").read_bytes() +
            b"qseecom-mod.ko: qcom_dma_heaps.ko msm_sysstats.ko\n")
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=[extra])
        packed = handoff.add_handoff_archive(raw, b"preserve", None, files, kernel_copy=True,
                                            extra_names={extra.name})
        entries = {rec.path: rec for rec in read_newc(packed).members}
        self.assertIn(b"qseecom-mod.ko: qcom_dma_heaps.ko msm_sysstats.ko\n",
                      entries["lib/modules/modules.dep"].data)
        self.assertIn(b"/vendor_dlkm/lib/modules/qseecom-mod.ko: "
                      b"/vendor_dlkm/lib/modules/qcom_dma_heaps.ko "
                      b"/vendor_dlkm/lib/modules/msm_sysstats.ko\n",
                      entries[handoff.PREFIX + "/modules.dep"].data)

    def test_existing_dependency_graph_cannot_change_for_new_driver(self):
        extra = self.root / "qseecom-mod.ko"
        extra.write_bytes(b"matching synthetic driver")
        raw = self.vendor_archive()
        (self.modules / "modules.dep").write_bytes(
            b"msm_sysstats.ko:\nqcom_dma_heaps.ko:\nqseecom-mod.ko: qcom_dma_heaps.ko\n")
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=[extra])
        with self.assertRaisesRegex(ValueError, "dependency graph changed"):
            handoff.add_handoff_archive(raw, b"preserve", None, files, kernel_copy=True,
                                        extra_names={extra.name})

    def test_extra_dependency_cannot_point_outside_fixed_ram_target(self):
        extra = self.root / "qseecom-mod.ko"
        extra.write_bytes(b"matching synthetic driver")
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=[extra])
        malicious = []
        for file in files:
            if file.destination == "modules/modules.dep":
                file = handoff.File(file.source, file.destination,
                                    file.data.replace(b"/vendor_dlkm/lib/modules/qseecom-mod.ko:",
                                                      b"/vendor/lib/modules/qseecom-mod.ko:"), file.label)
            malicious.append(file)
        with self.assertRaisesRegex(ValueError, "outside fixed RAM bind target"):
            handoff.add_handoff_archive(self.vendor_archive(), b"preserve", None, malicious,
                                        kernel_copy=True, extra_names={extra.name})

    def test_host_owned_or_hardlinked_module_records_fail_before_packing(self):
        raw = self.vendor_archive()
        for metadata in ({"uid": 1000}, {"nlink": 2}, {"mode": stat.S_IFLNK | 0o777}):
            members = []
            for record in read_newc(raw).members:
                attributes = {"mode": record.header.mode, "data": record.data}
                if record.path == "lib/modules/qcom_dma_heaps.ko":
                    attributes.update(metadata)
                members.append(entry(record.path, **attributes))
            with self.subTest(metadata=metadata), self.assertRaisesRegex(ValueError, "source guards"):
                handoff.add_handoff_archive(newc(members), b"preserve", None,
                                             handoff.make_plan(self.modules, self.vendor, kernel_copy=True),
                                             kernel_copy=True)

    def test_extra_module_paths_and_manifest_members_are_validated(self):
        extra = self.root / "new_driver.ko"
        extra.write_bytes(b"matching")
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True)
        for name in ("../escape.ko", handoff.KERNEL_MODULE, "absent.ko"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                handoff.add_handoff_archive(self.vendor_archive(), b"preserve", None, files,
                                             kernel_copy=True, extra_names={name})
        for paths in ([extra, extra], [self.root / "missing.ko"]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=paths)
        alias = self.root / "new-driver.ko"
        alias.write_bytes(b"normalized collision")
        with self.assertRaises(ValueError):
            handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=[extra, alias])
        link = self.root / "symlink.ko"
        link.symlink_to(extra)
        with self.assertRaises(ValueError):
            handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=[link])

    def test_missing_archive_dependency_file_is_refused_as_validation_error(self):
        raw = self.vendor_archive()
        members = [entry(r.path, r.header.mode, r.data) for r in read_newc(raw).members
                   if r.path != "lib/modules/modules.dep"]
        with self.assertRaisesRegex(ValueError, "first-stage dependencies"):
            handoff.add_handoff_archive(newc(members), b"preserve", None,
                                         handoff.make_plan(self.modules, self.vendor, kernel_copy=True),
                                         kernel_copy=True)

    def test_kernel_copy_restricted_vfs_no_umh_no_partition_or_policy_bypass(self):
        text = (KERNEL / "tools/liuqin/module_handoff/kernel/liuqin_ramdisk_preserve.c").read_text()
        self.assertIn("task_pid_nr(current) != 1", text)
        self.assertIn("file_inode(exe) != d_inode(init.dentry)", text)
        self.assertIn("CONFIG_TMPFS_XATTR", text)
        self.assertIn("LOOKUP_NO_SYMLINKS", text)
        self.assertIn("O_CREAT | O_EXCL", text)
        self.assertIn("hash_file(output, NULL", text)
        self.assertIn("vfs_setxattr", text)
        self.assertIn("vfs_getxattr", text)
        self.assertIn("no readiness publication", text)
        self.assertNotIn("call_usermodehelper(", text)
        self.assertNotIn("/dev/block/", text)
        self.assertNotIn("vfs_setxattr_noperm", text)
        self.assertNotIn("override_creds", text)
        self.assertNotIn("set_fs(", text)
        self.assertNotIn("kallsyms_lookup_name", text)

    def test_policy_bootstrap_uses_only_normal_vfs_and_effective_label_readback(self):
        text = (KERNEL / "tools/liuqin/module_handoff/kernel/liuqin_ramdisk_preserve.c").read_text()
        self.assertIn("register_blocking_lsm_notifier(&policy_notifier)", text)
        self.assertIn("event != LSM_POLICY_CHANGE || policy_notification_seen", text)
        self.assertIn('report_effective_label("wrapper-before"', text)
        self.assertIn('report_effective_label("wrapper-after"', text)
        self.assertIn("release_saved_paths();", text)
        self.assertIn("return NOTIFY_DONE;", text)
        for bypass in ("NOTIFY_STOP", "selinux_state.", "setenforce(", "security_inode_setsecctx(",
                       "override_creds(", "avc_has_perm_noaudit(", "vfs_setxattr_noperm("):
            self.assertNotIn(bypass, text)
        self.assertIn("count == strlen(label) + 1", text)


    def test_explicit_second_stage_changes_only_requests_and_keeps_stock_inputs(self):
        before = self.plan()
        loader = (self.vendor / "vendor_modprobe.sh").read_bytes()
        stock_load = (self.vendor / "vendor.modules.load").read_bytes()
        selected = handoff.make_plan(self.modules, self.vendor, self.extra,
                                     second_stage_requests=["qcom_dma_heaps.ko", "msm_sysstats.ko"])
        self.assertEqual([file.destination for file, other in zip(before, selected) if file != other],
                         ["modules/modules.load"])
        self.assertEqual(next(file.data for file in selected if file.destination == "modules/modules.load"),
                         b"qcom_dma_heaps.ko\nmsm_sysstats.ko\n")
        self.assertEqual((self.vendor / "vendor_modprobe.sh").read_bytes(), loader)
        self.assertEqual((self.vendor / "vendor.modules.load").read_bytes(), stock_load)
        self.assertEqual(next(file.data for file in selected if file.destination == "modules/modules.blocklist"),
                         (self.vendor / "vendor.modules.blocklist").read_bytes())

    def test_explicit_second_stage_rejects_aliases_absent_reserved_or_duplicate_roots(self):
        invalid = ([], "msm_sysstats.ko", ["../msm_sysstats.ko"], ["msm_sysstats"],
                   ["-r.ko"], ["--all.ko"], ["absent.ko"], ["qseecom-mod.ko"],
                   [handoff.MODULE], [handoff.KERNEL_MODULE],
                   ["msm_sysstats.ko", "msm_sysstats.ko"],
                   ["qcom_dma_heaps.ko", "qcom-dma-heaps.ko"])
        for requests in invalid:
            with self.subTest(requests=requests), self.assertRaises(ValueError):
                handoff.make_plan(self.modules, self.vendor, self.extra, second_stage_requests=requests)
        (self.vendor / "vendor.modules.blocklist").write_bytes(b"blocklist msm-sysstats\n")
        with self.assertRaisesRegex(ValueError, "blocklisted second-stage root"):
            handoff.make_plan(self.modules, self.vendor, self.extra,
                              second_stage_requests=["msm_sysstats.ko"])

    def test_deferred_existing_module_is_present_hashed_copied_but_not_first_requested(self):
        raw = self.vendor_archive()
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  second_stage_requests=["msm_sysstats.ko"])
        result = handoff.add_handoff_archive(raw, b"preserve", None, files, kernel_copy=True,
                                             first_stage_modules=["qcom_dma_heaps.ko", handoff.KERNEL_MODULE])
        old = {record.path: record for record in read_newc(raw).members}
        after = {record.path: record for record in read_newc(result).members}
        self.assertEqual(after["lib/modules/modules.load"].data,
                         b"qcom_dma_heaps.ko\nliuqin_ramdisk_preserve.ko\n")
        self.assertEqual(after[handoff.PREFIX + "/modules.load"].data, b"msm_sysstats.ko\n")
        self.assertEqual(after["lib/modules/msm_sysstats.ko"].raw, old["lib/modules/msm_sysstats.ko"].raw)
        preserved = next(file for file in files if file.destination == "modules/msm_sysstats.ko")
        self.assertEqual(preserved.data, after["lib/modules/msm_sysstats.ko"].data)
        self.assertIn(hashlib.sha256(preserved.data).hexdigest().encode(), handoff.manifest_header(files))
        self.assertEqual(after["lib/modules/modules.dep"].data,
                         old["lib/modules/modules.dep"].data + b"liuqin_ramdisk_preserve.ko:\n")
        self.assertNotIn(b"setprop vendor.all.modules.ready", after[handoff.PREFIX + "/init.rc"].data)

    def test_new_extra_can_be_deferred_without_automatic_first_stage_addition(self):
        extra = self.root / "new_driver.ko"
        extra.write_bytes(b"genuine new deferred module")
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  extra_modules=[extra], second_stage_requests=[extra.name])
        raw = self.vendor_archive()
        result = handoff.add_handoff_archive(raw, b"preserve", None, files, kernel_copy=True,
                                             extra_names={extra.name},
                                             first_stage_modules=["msm_sysstats.ko", "qcom_dma_heaps.ko",
                                                                  handoff.KERNEL_MODULE])
        after = {record.path: record for record in read_newc(result).members}
        self.assertEqual(after["lib/modules/new_driver.ko"].data, extra.read_bytes())
        self.assertNotIn(b"new_driver.ko", after["lib/modules/modules.load"].data)
        self.assertEqual(after[handoff.PREFIX + "/modules.load"].data, b"new_driver.ko\n")
        self.assertIn(b"new_driver.ko:\n", after["lib/modules/modules.dep"].data)
        self.assertIn(hashlib.sha256(extra.read_bytes()).hexdigest().encode(), handoff.manifest_header(files))

    def test_explicit_first_stage_requires_preserve_last_uniqueness_and_provider_presence(self):
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  second_stage_requests=["msm_sysstats.ko"])
        invalid = ([], "qcom_dma_heaps.ko", ["qcom_dma_heaps.ko"],
                   [handoff.KERNEL_MODULE, "qcom_dma_heaps.ko"],
                   ["qcom_dma_heaps.ko", "qcom_dma_heaps.ko", handoff.KERNEL_MODULE],
                   ["qcom_dma_heaps.ko", "qcom-dma-heaps.ko", handoff.KERNEL_MODULE],
                   ["absent.ko", handoff.KERNEL_MODULE], ["../escape.ko", handoff.KERNEL_MODULE])
        for requests in invalid:
            with self.subTest(requests=requests), self.assertRaises(ValueError):
                handoff.add_handoff_archive(self.vendor_archive(), b"preserve", None, files,
                                             kernel_copy=True, first_stage_modules=requests)

    def test_explicit_subset_dependency_and_complete_inventory_coverage_are_required(self):
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  second_stage_requests=["qcom_dma_heaps.ko"])
        with self.assertRaisesRegex(ValueError, "not dependency closed"):
            handoff.add_handoff_archive(self.vendor_archive(), b"preserve", None, files,
                                         kernel_copy=True,
                                         first_stage_modules=["msm_sysstats.ko", handoff.KERNEL_MODULE])
        with self.assertRaisesRegex(ValueError, "incomplete first/second-stage module coverage"):
            handoff.add_handoff_archive(self.vendor_archive(), b"preserve", None, files,
                                         kernel_copy=True,
                                         first_stage_modules=["qcom_dma_heaps.ko", handoff.KERNEL_MODULE])

    def test_explicit_stage_does_not_relax_original_full_manifest_inventory_guard(self):
        raw = self.vendor_archive()
        members = [entry(record.path, record.header.mode,
                         b"qcom_dma_heaps.ko\n" if record.path == "lib/modules/modules.load" else record.data)
                   for record in read_newc(raw).members]
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  second_stage_requests=["msm_sysstats.ko"])
        for selected in (None, ["qcom_dma_heaps.ko", handoff.KERNEL_MODULE]):
            with self.subTest(selected=selected), self.assertRaisesRegex(ValueError, "list differs from manifest"):
                handoff.add_handoff_archive(newc(members), b"preserve", None, files,
                                             kernel_copy=True, first_stage_modules=selected)

    def test_deferring_a_payload_never_bypasses_archive_or_manifest_tamper_checks(self):
        raw = self.vendor_archive()
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  second_stage_requests=["msm_sysstats.ko"])
        malicious = [handoff.File(file.source, file.destination, b"tampered deferred driver", file.label)
                     if file.source == "/lib/modules/msm_sysstats.ko" else file for file in files]
        members = [entry(record.path, record.header.mode,
                         b"tampered deferred driver" if record.path == "lib/modules/msm_sysstats.ko" else record.data)
                   for record in read_newc(raw).members]
        for archive, manifest in ((raw, malicious), (newc(members), files)):
            with self.subTest(archive_tampered=archive != raw), self.assertRaisesRegex(ValueError, "differs from manifest"):
                handoff.add_handoff_archive(archive, b"preserve", None, manifest,
                                             kernel_copy=True,
                                             first_stage_modules=["qcom_dma_heaps.ko", handoff.KERNEL_MODULE])

    def test_explicit_stage_rejects_unmanifested_retained_archive_module(self):
        raw = self.vendor_archive()
        members = [entry(record.path, record.header.mode, record.data) for record in read_newc(raw).members]
        members.append(entry("lib/modules/hidden.ko", data=b"not in compiled RAM-copy manifest"))
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  second_stage_requests=["msm_sysstats.ko"])
        with self.assertRaisesRegex(ValueError, "archive module inventory differs"):
            handoff.add_handoff_archive(newc(members), b"preserve", None, files, kernel_copy=True,
                                         first_stage_modules=["qcom_dma_heaps.ko", handoff.KERNEL_MODULE])

    def test_available_soft_pre_and_post_dependencies_cannot_escape_first_stage_subset(self):
        extra = self.root / "new_driver.ko"
        extra.write_bytes(b"deferred driver")
        for relation in ("pre", "post"):
            (self.modules / "modules.softdep").write_bytes(
                f"softdep qcom_dma_heaps {relation}: new_driver\n".encode())
            raw = self.vendor_archive(softdep=True)
            files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                      extra_modules=[extra], second_stage_requests=[extra.name])
            with self.subTest(relation=relation), self.assertRaisesRegex(ValueError, "not dependency closed"):
                handoff.add_handoff_archive(raw, b"preserve", None, files, kernel_copy=True,
                                             extra_names={extra.name},
                                             first_stage_modules=["msm_sysstats.ko", "qcom_dma_heaps.ko",
                                                                  handoff.KERNEL_MODULE])

    def test_actual_softdep_bytes_must_match_in_both_stages(self):
        (self.modules / "modules.softdep").write_bytes(b"softdep msm_sysstats pre: qcom_dma_heaps\n")
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  second_stage_requests=["msm_sysstats.ko"])
        with self.assertRaisesRegex(ValueError, "softdependencies differ"):
            handoff.add_handoff_archive(self.vendor_archive(), b"preserve", None, files, kernel_copy=True,
                                         first_stage_modules=["qcom_dma_heaps.ko", handoff.KERNEL_MODULE])
        handoff.add_handoff_archive(self.vendor_archive(softdep=True), b"preserve", None, files, kernel_copy=True,
                                    first_stage_modules=["qcom_dma_heaps.ko", handoff.KERNEL_MODULE])

    def test_adding_bt_fm_slim_available_softdep_cannot_pull_deferred_bt_power_first(self):
        slim, power = self.root / "bt_fm_slim.ko", self.root / "btpower.ko"
        slim.write_bytes(b"fixture newly supplied slim")
        power.write_bytes(b"fixture deferred power")
        (self.modules / "modules.dep").write_bytes((self.modules / "modules.dep").read_bytes() +
                                                    b"bt_fm_slim.ko: btpower.ko\nbtpower.ko:\n")
        (self.modules / "modules.softdep").write_bytes(b"softdep msm_sysstats pre: bt_fm_slim\n")
        # Baseline has only the original two modules; extras retain their genuine
        # rows in the manifest, and the softdep is present in both metadata copies.
        planned_dep = (self.modules / "modules.dep").read_bytes()
        (self.modules / "modules.dep").write_bytes(planned_dep.split(b"bt_fm_slim.ko:", 1)[0])
        raw = self.vendor_archive(softdep=True)
        (self.modules / "modules.dep").write_bytes(planned_dep)
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True,
                                  extra_modules=[slim, power], second_stage_requests=[power.name, slim.name])
        with self.assertRaisesRegex(ValueError, "not dependency closed"):
            handoff.add_handoff_archive(raw, b"preserve", None, files, kernel_copy=True,
                                         extra_names={slim.name, power.name},
                                         first_stage_modules=["msm_sysstats.ko", "qcom_dma_heaps.ko",
                                                              handoff.KERNEL_MODULE])

    def test_background_request_order_cannot_lie_about_serial_dependency_loading(self):
        extras = []
        for name in ("pci_transport.ko", "uci.ko", "wlan.ko"):
            path = self.root / name
            path.write_bytes(b"genuine fixture " + name.encode())
            extras.append(path)
        raw = self.vendor_archive()
        (self.modules / "modules.dep").write_bytes((self.modules / "modules.dep").read_bytes() +
            b"pci_transport.ko:\nuci.ko: pci_transport.ko\nwlan.ko: pci_transport.ko\n")
        first = ["msm_sysstats.ko", "qcom_dma_heaps.ko", handoff.KERNEL_MODULE]
        bad = handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=extras,
                                second_stage_requests=["msm_sysstats.ko", "pci_transport.ko", "uci.ko", "wlan.ko"])
        with self.assertRaisesRegex(ValueError, "nonserial background module provider overlap"):
            handoff.add_handoff_archive(raw, b"preserve", None, bad, kernel_copy=True,
                                         extra_names={path.name for path in extras}, first_stage_modules=first)
        good = handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=extras,
                                 second_stage_requests=["pci_transport.ko", "uci.ko", "wlan.ko"])
        handoff.add_handoff_archive(raw, b"preserve", None, good, kernel_copy=True,
                                    extra_names={path.name for path in extras}, first_stage_modules=first)

    def test_new_blocklisted_dependency_is_rejected_even_for_an_unblocked_root(self):
        extras = []
        for name in ("llcc_perfmon.ko", "new_driver.ko"):
            path = self.root / name
            path.write_bytes(b"fixture " + name.encode())
            extras.append(path)
        raw = self.vendor_archive()
        (self.modules / "modules.dep").write_bytes((self.modules / "modules.dep").read_bytes() +
                                                   b"llcc_perfmon.ko:\nnew_driver.ko: llcc_perfmon.ko\n")
        files = handoff.make_plan(self.modules, self.vendor, kernel_copy=True, extra_modules=extras,
                                  second_stage_requests=["new_driver.ko"])
        with self.assertRaisesRegex(ValueError, "new blocklisted second-stage dependency"):
            handoff.add_handoff_archive(raw, b"preserve", None, files, kernel_copy=True,
                                         extra_names={path.name for path in extras},
                                         first_stage_modules=["msm_sysstats.ko", "qcom_dma_heaps.ko",
                                                              handoff.KERNEL_MODULE])


class NativeHelperHashTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("gcc"):
            raise unittest.SkipTest("native gcc not installed")
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-handoff-hash-test-", dir="/tmp/opencode")
        cls.root = Path(cls.tmp.name)
        (cls.root / "manifest.h").write_bytes(handoff.manifest_header([
            handoff.File("/lib/modules/test.ko", "modules/test.ko", b"fixture", handoff.VENDOR_LABEL)]))
        cls.helper = cls.root / "prepare-native"
        command = ["gcc", "-Os", "-nostdlib", "-static", "-fno-stack-protector", "-fno-asynchronous-unwind-tables",
                   "-fno-builtin", "-I" + str(KERNEL / "tools/include/nolibc"), "-I" + str(cls.root),
                   str(KERNEL / "tools/liuqin/module_handoff/prepare.c"), "-o", str(cls.helper)]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            cls.tmp.cleanup()
            raise AssertionError("native helper failed to compile:\n" + result.stdout + result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_hash_known_vectors_block_boundaries_binary_and_large_streams(self):
        vectors = [b"", b"abc", b"a" * 1000000, bytes(range(256)) * 4096]
        vectors.extend(bytes(range(n)) for n in (1, 55, 56, 63, 64, 65, 119, 120, 127, 128))
        for data in vectors:
            with self.subTest(bytes=len(data)):
                result = subprocess.run([str(self.helper), "--hash-stdin"], input=data, capture_output=True, check=True)
                self.assertEqual(result.stdout.strip().decode(), hashlib.sha256(data).hexdigest())

    def test_host_cannot_prepare_or_verify_wrong_kernel_or_accept_arbitrary_arguments(self):
        for args in (["--prepare"], ["--verify-source"], [], ["--prepare", "/data"], ["--anything"]):
            with self.subTest(args=args):
                result = subprocess.run([str(self.helper), *args], capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"FAIL", result.stderr)


if __name__ == "__main__":
    unittest.main()
