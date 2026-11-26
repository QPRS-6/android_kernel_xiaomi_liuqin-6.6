# Temporary liuqin module handoff

The original generic `/init` loads matching vendor-ramdisk modules before
SwitchRoot, then frees the ramdisk. The installed normal vendor loader later
uses `/vendor_dlkm/lib/modules` (also reached through `/vendor/lib/modules`),
which contains incompatible 5.10 files. Rejecting those files is correct;
changing kernel ABI checks or setting a fake readiness property is not a fix.

## Runtime correction and current route (#165)

### Current packing safeguards (2026-11-20 #169 host candidate)

The notes below retain historical #165/UMH behavior. The current packing tool
uses a reduced second-stage `modules.load` to avoid reissuing the full stock
request list; the original list stays in the verified vendor-source directory
for audit. The stock loader remains the only readiness producer. Its zero exit
does not establish that every hardware module probed successfully.

Filesystem release is no longer implicit in a generated wrapper. The default
plan stops at `sys.liuqin.fs_guard_release`; only the explicit
`--release-fs-guard` option emits that setprop. New diagnostic plans must not
inherit an earlier trial's permission to access userdata. The current #169
candidate does **not** use the release option and has not been flashed.

Additional/replacement module records must be regular files owned by UID0 with
one link, and their packed bytes must match the compiled preservation manifest.
This prevents a host-owned CPIO repack from defeating the real first-stage
source guard. ABI/CRC/vermagic and unrelated original records are not relaxed.

See `dist/bringup-normal-encrypted-adapt-20261120/README.md` for the new
storage-encryption candidate, actual host test/build results and remaining
runtime limitations.

The earlier UMH diagnostic did **not** execute on normal #164. Its configuration
sets `CONFIG_STATIC_USERMODEHELPER=y` and `CONFIG_STATIC_USERMODEHELPER_PATH=""`:
`call_usermodehelper()` returns zero for a deliberate no-op. Module return zero
was incorrectly interpreted as actual helper execution. The 311 KB normal
console proves second-stage and Enforcing, not preservation. The old module now
explicitly refuses that configuration; do not package its earlier binary again.

Additionally, #164 has `CONFIG_TMPFS_XATTR=n`. REC post-policy labeling tests did
not establish pre-policy persistence. A separately built #165 enables **only**
TMPFS_XATTR, retaining disabled static UMH and every other existing config.

The current `kernel/liuqin_ramdisk_preserve.c` performs ordinary fixed VFS copy
synchronously in the genuine first-stage PID1, before policy load. It validates
PID1/UID0/kernel/build and `/init` exe inode, requires RAM sources and a tmpfs
destination, no symlinks, fixed sizes/SHA256, and actual copied-file/readback/
backing-label readback success. No UMH, shell, arbitrary function calls,
credential override, LSM bypass, partition access or readiness publication.

Its manifest excludes the preserve module itself (avoiding recursive build
identity) and copies all original modules plus eight metadata/rc/fstab records.
After actual preservation, original init reads a wrapper whose early-init action
self-binds the dedicated subtree and remounts it read-only/nosuid/nodev/noexec.
The original vendor loader and unchanged full request list then use the 6.6 view.
The explicit fs safety stop remains mandatory; no userdata mount is attempted.

Normal #165 subsequently **did** record actual 378-file copy/readback, policy
load and Enforcing, but no usable script/console handoff. `fs_use_trans tmpfs`
does not read pre-policy backing xattrs for its first effective SID assignment.
That is the next bounded hypothesis, not yet a measured effective-label result.

The new candidate retains only its own RAM path references, registers an
ordinary one-shot initial `LSM_POLICY_CHANGE` observer, reports before/after
effective labels, and uses **ordinary VFS setxattr checks** in genuine PID1 to
restore existing vendor file/config types. It never rejects policy notification,
alters policy/enforcement/credentials, uses noperm/SID injection, or publishes
readiness. A failed label restore remains explicit and stops without a success
claim. The fs safety gate and full original request list remain unchanged.

The historical UMH workflow below describes the **withdrawn** route and its REC
tests only, not current normal evidence. Keep those artifacts for audit.

This opt-in diagnostic handoff preserves genuine 6.6 files in RAM:

1. Build this standalone module against the **exact** isolated kernel output
   with `make -j16`. It is not wired into default Kconfig/Makefiles and refuses
   to run unless `enabled=1` is explicitly supplied.
2. `prepare_module_handoff.py` retains the stock vendor loader's original
   request list and blocklist, including unsupported requests and duplicates.
   Dependency/alias metadata comes from the matching 6.6 modules, not 5.10.
   The generated helper manifest fixes every input path, size, digest and
   existing SELinux type; it is not runtime configuration.
3. Build `prepare.c` statically with the kernel's nolibc and matching AArch64
   UAPI headers. The last first-stage module synchronously invokes only this
   fixed executable, without a shell. It requires the expected kernel/build,
   UID0, `/proc/1/exe -> /init`, and an existing `/dev` tmpfs.
4. Verify every input before creating a **new** `/dev/liuqin-module-handoff`
   tmpfs. Copy and independently hash readback, label files with genuine
   `rootfs`, `vendor_file` and `vendor_configs_file` contexts, and remount the
   dedicated tmpfs `ro,nosuid,nodev,noexec`. Existing paths are never reused.
   Failure unmounts only that invocation's private staging mount, without
   recursive deletion, lazy detach or partition access.
5. The standard `androidboot.init_rc` override selects a small wrapper on
   that preserved tmpfs. It imports the unchanged normal primary rc and **all
   six default script locations in order**, requests a memory-only module bind
   and a read-only two-lower vendor overlay before imported early-init actions, and leaves the
   original vendor service/script as the actual readiness producer.

Directly bind-mounting a file onto the installed vendor fstab is **not** allowed
by the genuine normal policy. Instead, save the original vendor directory in
an empty `rootfs`-labeled placeholder, then mount a standard read-only overlay
on the allowed `vendor_file` directory. Its first lower layer contains only
`etc/fstab.qcom`; the second is the original EROFS vendor. There is no upperdir,
workdir, copy-up or writable overlay. All other files, services, labels and
canonical `/vendor` paths come from the unchanged original lower layer.

The initial diagnostic wrapper explicitly stops `on fs` before **any** installed
`mount_all`, by waiting on `sys.liuqin.fs_guard_release`. It never sets that
property. Normal early-fs may start vold, but this is intentionally **not** a
full /data/APEX/framework boot. Only after normal Enforcing and PID1/default
namespace evidence confirms the protected fstab view may a separate validated
package remove that diagnostic stop; never blindly release it from a shell.

The wrapper does not replace services, trigger later stages manually, alter
policy, load 5.10 files, publish readiness, delete keys or mount userdata. The
fstab copy removes **only** the three automatic-format flags, preserving
encryption, AVB and mount settings; normal init remains responsible for mounts.
Every other original ramdisk record stays byte-for-byte unchanged; only the
first-stage module list/dependency map/options gain the opt-in helper, plus new helper files.
The generic boot ramdisk is not changed at all.

The stock script considers a successful first module followed by completion of
background attempts sufficient to publish readiness. It does not check every
background result. Its genuine property therefore proves handoff completion,
**not** complete QSEE/GPU/audio/Wi-Fi support or normal Android usability.
Missing original requests must remain explicit in the comparison/runtime logs.

`--verify-source` performs fixed read-only digest checks on the expected kernel;
`--hash-stdin` only hashes stdin for independent SHA-256 tests. A separately
compiled `HANDOFF_RECOVERY_TEST` executable exercises the identical copying,
labeling and read-only-remount logic on the approved REC root, using a distinct
`/dev/liuqin-module-handoff-test` mount. That test executable is **never flashed**;
production still requires first-stage `/init`. REC testing is not proof of
normal Enforcing-policy access, init import ordering or actual vendor readiness.

Host tests and package verification cannot replace a guarded normal device boot.
Only serial `2e5e4cfd`, product `liuqin`, slot a and the authorized `boot_a` /
`vendor_boot_a` pair may be flashed. No vendor/vendor_dlkm/vbmeta/DTBO writes.
