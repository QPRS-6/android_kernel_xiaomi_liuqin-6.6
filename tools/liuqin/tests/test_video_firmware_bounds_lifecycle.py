#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fresh HOST-ONLY witnesses for VIDC receive bounds and resource failures.

Changed C function bodies are extracted verbatim, with source line/hash records.
Real queue/resource declarations and iteration macros are extracted as well.
Allocation, provider refs, reset/clock/interconnect/LLCC/MMRM APIs, MMIO and
SCM/MDT calls are explicit checked host boundaries, not hardware observations.
No old test suite, kernel build, device, service or firmware is executed.

Run alone with python3 -B. VIDEO_FIRMWARE_TEST_WORK may select a fresh persistent
work directory; the default is this review's native-pass01. Existing translation
units, executables, logs and negative-control evidence are never overwritten.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import unittest

from qseecom_test_support import KERNEL, production_function


VIDEO = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/video-driver"
VENUS = VIDEO / "driver/vidc/src/venus_hfi.c"
IRIS = VIDEO / "driver/variant/iris2/src/msm_vidc_iris2.c"
INTERNAL = VIDEO / "driver/vidc/inc/msm_vidc_internal.h"
CORE = VIDEO / "driver/vidc/inc/msm_vidc_core.h"
DT = VIDEO / "driver/vidc/inc/msm_vidc_dt.h"
PROPERTY = VIDEO / "driver/vidc/inc/hfi_property.h"
HFI_HEADER = VIDEO / "driver/vidc/inc/venus_hfi.h"
MMRM_HEADER = KERNEL / "include/linux/soc/qcom/msm_mmrm.h"
REVIEW = KERNEL / "dist/host-v65-camera-video-review-20261126-01/video-firmware"
BEFORE = REVIEW / "before"
OLD_VENUS = BEFORE / "driver/vidc/src/venus_hfi.c"
OLD_IRIS = BEFORE / "driver/variant/iris2/src/msm_vidc_iris2.c"
WORK = Path(os.environ.get("VIDEO_FIRMWARE_TEST_WORK", str(REVIEW / "native-pass01")))
SUPPORT = Path(__file__).with_name("qseecom_test_support.py")
PROVENANCE = {}
SNAPSHOTS = {}
WORK_CREATED = False
FLAGS = ("-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Werror",
         "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
         "-fno-omit-frame-pointer", "-fno-pie", "-no-pie")


def snapshot(path):
    if path not in SNAPSHOTS:
        SNAPSHOTS[path] = path.read_bytes()
    return SNAPSHOTS[path].decode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def declaration(text, prefix):
    start = text.index(prefix)
    body = text.index("{", start)
    depth, end = 1, body + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:text.index(";", end) + 1] + "\n"


def macro(text, name):
    lines = text.splitlines(keepends=True)
    pattern = re.compile(r"^#define\s+" + re.escape(name) + r"(?:\(|\s)")
    start = next(i for i, line in enumerate(lines) if pattern.match(line))
    end = start
    while lines[end].rstrip().endswith("\\"):
        end += 1
    return "".join(lines[start:end + 1])


def extract(path, signature, record, kind="function"):
    text = snapshot(path)
    body = (production_function(text, signature) if kind == "function" else
            macro(text, signature) if kind == "macro" else declaration(text, signature))
    line = text[:text.index(body.rstrip("\n"))].count("\n") + 1
    record["source_sha256"][str(path)] = digest(SNAPSHOTS[path])
    record.setdefault("production_" + kind + "_sha256", {})[str(path) + "::" + signature] = digest(body.encode())
    record.setdefault("production_" + kind + "s", []).append({"path": str(path), "signature": signature, "line": line})
    return "\n#line " + str(line) + " " + json.dumps(str(path), ensure_ascii=False) + "\n" + body


def new_record(cases, boundaries):
    path = Path(__file__).resolve()
    return {"source_sha256": {}, "test_file_sha256": digest(path.read_bytes()),
            "support_sha256": digest(SUPPORT.read_bytes()), "declared_cases": list(cases),
            "passed_cases": [], "failed_cases": [], "controls": [],
            "production_function_bodies_rewritten": False, "hardware_executed": False,
            "old_test_suites_replayed": False, "os_boundary_doubles": boundaries,
            "limitations": ["Host provider/refcount/lock/MMIO/SCM boundaries are not kernel or hardware execution",
                            "Deterministic queue publication is not a concurrent producer proof",
                            "No firmware authenticity, HFI completion or decoded/encoded frames are observed"]}


class FirmwareNativeTest(unittest.TestCase):
    @classmethod
    def compile_unit(cls, source, label, *, control=False):
        global WORK_CREATED
        if not WORK_CREATED:
            WORK.mkdir(parents=True, exist_ok=False)
            WORK_CREATED = True
        directory = WORK / label
        directory.mkdir(exist_ok=False)
        path = directory / "production.c"
        path.write_text(source)
        binary = directory / "production"
        compiler = shlex.split(os.environ.get("HOSTCC", str(KERNEL.parent / "toolchains/clang-r510928/bin/clang")))
        # Only the historical control uses a legacy signed-loop compatibility flag.
        flags = [*FLAGS, *(["-Wno-sign-compare"] if control else [])]
        command = [*compiler, *flags, str(path), "-o", str(binary)]
        result = subprocess.run(command, capture_output=True, timeout=90)
        (directory / "compile.stdout").write_bytes(result.stdout)
        (directory / "compile.stderr").write_bytes(result.stderr)
        info = {"path": str(path), "sha256": digest(source.encode()), "command": command,
                "returncode": result.returncode, "control": control,
                "stdout_sha256": digest(result.stdout), "stderr_sha256": digest(result.stderr)}
        cls.record.setdefault("translation_units", []).append(info)
        if result.returncode:
            raise AssertionError("unchanged production bodies failed strict host compilation:\n" + result.stderr.decode())
        return binary

    @classmethod
    def control(cls, binary, case, marker):
        result = subprocess.run([str(binary), case], capture_output=True, timeout=15,
                                env={**os.environ, "ASAN_OPTIONS": "detect_leaks=1:abort_on_error=1"})
        directory = binary.parent
        (directory / (case + ".stdout")).write_bytes(result.stdout)
        (directory / (case + ".stderr")).write_bytes(result.stderr)
        observed = result.returncode != 0 and marker in result.stderr.decode(errors="replace")
        cls.record["controls"].append({"case": case, "expected_failure_observed": observed,
                                      "returncode": result.returncode,
                                      "stdout_path": str(directory / (case + ".stdout")),
                                      "stderr_path": str(directory / (case + ".stderr")),
                                      "stdout_sha256": digest(result.stdout), "stderr_sha256": digest(result.stderr)})
        if not observed:
            raise AssertionError("historical control did not witness its declared defect: " + case)

    def check(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, timeout=15,
                                env={**os.environ, "ASAN_OPTIONS": "detect_leaks=1:abort_on_error=1"})
        directory = self.binary.parent
        (directory / (case + ".stdout")).write_bytes(result.stdout)
        (directory / (case + ".stderr")).write_bytes(result.stderr)
        if result.returncode or result.stdout.strip() != b"ok":
            self.record["failed_cases"].append(case)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        self.assertEqual(result.stdout.strip(), b"ok")
        self.record["passed_cases"].append(case)


PRIMITIVES = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint64_t phys_addr_t;
#define EPROBE_DEFER 517
#define EBADHANDLE 521
#define GFP_KERNEL 0
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(n) (1U << (n))
#define min(a,b) ((a) < (b) ? (a) : (b))
#define IS_ALIGNED(v,a) (((v) & ((a) - 1)) == 0)
#define check_add_overflow(a,b,out) __builtin_add_overflow(a,b,out)
#define READ_ONCE(v) (*(volatile __typeof__(v) *)&(v))
#define WRITE_ONCE(v,n) (*(volatile __typeof__(v) *)&(v) = (n))
static unsigned diagnostics __attribute__((unused)), barriers __attribute__((unused));
static unsigned sleeps __attribute__((unused)), warnings __attribute__((unused));
#define d_vpr_e(...) ((void)diagnostics++)
#define d_vpr_h(...) ((void)0)
#define d_vpr_l(...) ((void)0)
#define mb() ((void)barriers++)
#define rmb() ((void)barriers++)
#define WARN_ON(v) ((v) ? (warnings++, true) : false)
static void __attribute__((unused)) usleep_range(unsigned low, unsigned high)
{ assert(low <= high); sleeps++; }
'''


QUEUE_CARRIERS = r'''
struct msm_vidc_map { unsigned host; };
struct msm_vidc_alloc { unsigned host; };
enum vidc_msg_prio { VIDC_PKT = 4, FW_PRINTK = 16 };
static enum vidc_msg_prio msm_vidc_debug;
static unsigned dumps __attribute__((unused)), allocations __attribute__((unused));
static unsigned debug_messages __attribute__((unused));
static void __attribute__((unused)) __dump_packet(u8 *packet, const char *name, void *queue)
{ assert(packet && name && queue); dumps++; }
static int __attribute__((unused)) msm_vidc_vmem_alloc(unsigned long size, void **pointer, const char *name)
{ assert(size == 12288 && !*pointer && name); *pointer = calloc(1, size); assert(*pointer); allocations++; return 0; }
static void __attribute__((unused)) msm_vidc_vmem_free(void **pointer)
{ assert(pointer && *pointer && allocations == 1); free(*pointer); *pointer = NULL; allocations--; }
static void __attribute__((unused)) host_debug_log(enum vidc_msg_prio level, const char *format, const char *text)
{ (void)level; assert(!strcmp(format, "%s") && text); debug_messages++; }
#define dprintk_firmware(level,format,text) host_debug_log(level,format,(const char *)(text))
'''

QUEUE_CORE = r'''
struct msm_vidc_core {
    enum msm_vidc_core_state state;
    u32 packet_size;
    struct msm_vidc_iface_q_info iface_queues[VIDC_IFACEQ_NUMQ];
};
'''

QUEUE_CASES = r'''
static struct hfi_queue_header header;
static u8 *ring, *expected;
static struct msm_vidc_iface_q_info info;
static void setup(u32 size, u32 read, u32 queued_bytes)
{
    assert(size >= 8 && !(size & 3) && read < size / 4);
    ring = calloc(1, size); expected = calloc(1, queued_bytes ? queued_bytes : 4);
    assert(ring && expected);
    for (u32 i = 0; i < queued_bytes; i++) expected[i] = (u8)(i * 17 + 3);
    if (queued_bytes) memcpy(expected, &queued_bytes, 4);
    header = (struct hfi_queue_header){.qhdr_q_size = size / 4, .qhdr_type = HFI_Q_ID_CTRL_TO_HOST_MSG_Q,
                                     .qhdr_read_idx = read, .qhdr_write_idx = (read + queued_bytes / 4) % (size / 4)};
    for (u32 i = 0; i < queued_bytes; i++) ring[(read * 4 + i) % size] = expected[i];
    info = (struct msm_vidc_iface_q_info){.q_hdr = &header, .q_array = {.align_virtual_addr = ring, .mem_size = size}};
}
static void finish(void) { free(ring); free(expected); ring = expected = NULL; }
static void rejected(u32 size_word, int error)
{
    setup(65536, 9, 64); memcpy(ring + 36, &size_word, 4);
    u8 out[64]; memset(out, 0x5a, sizeof(out)); u32 flag = 77;
    assert(__read_queue(&info, out, sizeof(out), &flag) == error);
    assert(header.qhdr_read_idx == 9 && flag == 0 && header.qhdr_rx_req == 1);
    for (unsigned i = 0; i < sizeof(out); i++) assert(out[i] == 0x5a);
    finish();
}
int main(int argc, char **argv)
{
    assert(argc == 2); const char *t = argv[1]; u32 flag = 0;
    if (!strcmp(t, "packet-4096") || !strcmp(t, "packet-wrap")) {
        u32 read = !strcmp(t, "packet-wrap") ? 16381 : 11;
        setup(65536, read, 4096); u8 *out = malloc(4096); assert(out);
        msm_vidc_debug = VIDC_PKT;
        assert(!__read_queue(&info, out, 4096, &flag));
        assert(!memcmp(out, expected, 4096) && header.qhdr_read_idx == header.qhdr_write_idx && dumps == 1);
        free(out); finish();
    } else if (!strcmp(t, "destination-overflow")) {
        const u32 sizes[] = {4100, 12288};
        for (unsigned j = 0; j < ARRAY_SIZE(sizes); j++) {
            setup(65536, 0, sizes[j]); u8 *out = malloc(4096); assert(out); memset(out, 0x5a, 4096);
            assert(__read_queue(&info, out, 4096, &flag) == -EMSGSIZE && !header.qhdr_read_idx && !flag);
            for (unsigned i = 0; i < 4096; i++) assert(out[i] == 0x5a);
            free(out); finish();
        }
    } else if (!strcmp(t, "debug-actual-capacity")) {
        setup(65536, 16380, 12288); u8 *out = malloc(12288); assert(out);
        struct msm_vidc_core core = {.packet_size = 4096}; core.iface_queues[VIDC_IFACEQ_DBGQ_IDX] = info;
        header.qhdr_type = HFI_Q_ID_CTRL_TO_HOST_DEBUG_Q;
        assert(__iface_dbgq_read(&core, out) == -EMSGSIZE && header.qhdr_read_idx == 16380);
        assert(!__iface_dbgq_read_size(&core, out, 12288) && !memcmp(out, expected, 12288) && !header.qhdr_rx_req);
        free(out); finish();
    } else if (!strcmp(t, "invalid-packet-size")) {
        rejected(0, -ENODATA); rejected(4, -EBADMSG); rejected(9, -EBADMSG);
        rejected(12292, -EMSGSIZE); rejected(65536, -EMSGSIZE); rejected(UINT32_MAX - 3, -EMSGSIZE);
    } else if (!strcmp(t, "invalid-ring-header")) {
        setup(65536, 0, 64); u8 out[64];
        struct msm_vidc_iface_q_info bad = info;
        bad.q_array.mem_size = 0; assert(__read_queue(&bad, out, 64, &flag) == -EINVAL);
        bad.q_array.mem_size = 7; assert(__read_queue(&bad, out, 64, &flag) == -EINVAL);
        bad.q_array.mem_size = 65535; assert(__read_queue(&bad, out, 64, &flag) == -EINVAL);
        bad = info; bad.q_array.align_virtual_addr = ring + 1; assert(__read_queue(&bad, out, 64, &flag) == -EINVAL);
        bad.q_array.align_virtual_addr = (u8 *)(UINTPTR_MAX - 3); bad.q_array.mem_size = 8;
        assert(__read_queue(&bad, out, 64, &flag) == -EINVAL);
        bad = info; bad.q_hdr = NULL; assert(__read_queue(&bad, out, 64, &flag) == -ENOMEM);
        bad.q_hdr = (u8 *)&header + 1; assert(__read_queue(&bad, out, 64, &flag) == -EINVAL);
        header.qhdr_q_size--; assert(__read_queue(&info, out, 64, &flag) == -EINVAL); header.qhdr_q_size++;
        header.qhdr_read_idx = 16384; assert(__read_queue(&info, out, 64, &flag) == -EINVAL);
        header.qhdr_read_idx = 0; header.qhdr_write_idx = UINT32_MAX;
        assert(__read_queue(&info, out, 64, &flag) == -EINVAL && header.qhdr_read_idx == 0);
        finish();
    } else if (!strcmp(t, "incomplete-retry")) {
        setup(65536, 16381, 64); header.qhdr_write_idx = 1; u8 out[64]; memset(out, 0x5a, 64);
        assert(__read_queue(&info, out, 64, &flag) == -ENODATA && header.qhdr_read_idx == 16381 && !flag);
        for (unsigned i = 0; i < 64; i++) assert(out[i] == 0x5a);
        header.qhdr_write_idx = 13; assert(!__read_queue(&info, out, 64, &flag));
        assert(!memcmp(out, expected, 64) && header.qhdr_read_idx == 13); finish();
    } else if (!strcmp(t, "empty-queues")) {
        setup(65536, 0, 0); u8 out[8]; header.qhdr_tx_req = 1;
        assert(__read_queue(&info, out, 8, &flag) == -ENODATA && !flag && header.qhdr_rx_req == 1);
        header.qhdr_type = HFI_Q_ID_CTRL_TO_HOST_DEBUG_Q;
        assert(__read_queue(&info, out, 8, &flag) == -ENODATA && !flag && !header.qhdr_rx_req);
        finish();
    } else if (!strcmp(t, "message-wrapper-errors")) {
        setup(65536, 0, 4100); u8 *out = malloc(4096); assert(out);
        struct msm_vidc_core core = {.state = MSM_VIDC_CORE_INIT_WAIT, .packet_size = 4096};
        core.iface_queues[VIDC_IFACEQ_MSGQ_IDX] = info;
        assert(__iface_msgq_read(&core, out) == -EMSGSIZE && !header.qhdr_read_idx);
        assert(__iface_msgq_read(NULL, out) == -EINVAL);
        core.state = MSM_VIDC_CORE_DEINIT; assert(__iface_msgq_read(&core, out) == -EINVAL);
        core.state = MSM_VIDC_CORE_INIT_WAIT; core.packet_size = 4;
        assert(__iface_msgq_read(&core, out) == -EINVAL); free(out); finish();
        setup(65536, 0, 64); u8 small[64]; core.packet_size = 64; core.iface_queues[VIDC_IFACEQ_MSGQ_IDX] = info;
        header.qhdr_tx_req = 1;
        assert(__iface_msgq_read(&core, small) == -EINVAL && header.qhdr_read_idx == 16);
        finish();
    } else {
        assert(!strcmp(t, "debug-flush-bounds"));
        const u32 sizes[] = {16, 4096, 4100};
        for (unsigned j = 0; j < ARRAY_SIZE(sizes); j++) {
            setup(65536, 0, sizes[j]); struct msm_vidc_core core = {.packet_size = 4096};
            core.iface_queues[VIDC_IFACEQ_DBGQ_IDX] = info; header.qhdr_type = HFI_Q_ID_CTRL_TO_HOST_DEBUG_Q;
            u8 *out = malloc(4096); assert(out); __flush_debug_queue(&core, out, 4096);
            assert(!debug_messages && header.qhdr_read_idx == (sizes[j] <= 4096 ? sizes[j] / 4 : 0));
            free(out); finish();
        }
        setup(65536, 0, 4100); struct msm_vidc_core core = {.packet_size = 4096};
        core.iface_queues[VIDC_IFACEQ_DBGQ_IDX] = info; header.qhdr_type = HFI_Q_ID_CTRL_TO_HOST_DEBUG_Q;
        __flush_debug_queue(&core, NULL, 0); assert(!allocations && debug_messages == 1 && header.qhdr_read_idx == 1025);
        finish();
    }
    puts("ok"); return 0;
}
'''

QUEUE_CONTROL = r'''
int main(int argc, char **argv)
{
    assert(argc == 2 && !strcmp(argv[1], "control-4100-overflow"));
    u8 *ring = calloc(1, 65536), *out = malloc(4096); assert(ring && out);
    *(u32 *)ring = 4100;
    struct hfi_queue_header header = {.qhdr_q_size = 16384, .qhdr_write_idx = 1025};
    struct msm_vidc_iface_q_info info = {.q_hdr = &header, .q_array = {.align_virtual_addr = ring, .mem_size = 65536}};
    u32 flag = 0;
    (void)__read_queue(&info, out, &flag);
    free(out); free(ring); return 0;
}
'''

QUEUE_NAMES = ("packet-4096", "packet-wrap", "destination-overflow", "debug-actual-capacity",
               "invalid-packet-size", "invalid-ring-header", "incomplete-retry", "empty-queues",
               "message-wrapper-errors", "debug-flush-bounds")


class VideoHfiReceiveBoundsTests(FirmwareNativeTest):
    @classmethod
    def setUpClass(cls):
        cls.record = PROVENANCE[cls.__name__] = new_record(QUEUE_NAMES, ["mb/rmb/READ_ONCE/WRITE_ONCE", "debug output", "vmalloc/vfree"])
        pre = PRIMITIVES + QUEUE_CARRIERS
        for name in ("VIDC_IFACEQ_NUMQ", "VIDC_IFACEQ_MSGQ_IDX", "VIDC_IFACEQ_DBGQ_IDX", "VIDC_IFACEQ_MIN_PKT_SIZE",
                     "VIDC_IFACEQ_VAR_HUGE_PKT_SIZE", "HFI_Q_ID_CTRL_TO_HOST_MSG_Q", "HFI_Q_ID_CTRL_TO_HOST_DEBUG_Q"):
            pre += extract(INTERNAL, name, cls.record, "macro")
        pre += extract(INTERNAL, "struct hfi_queue_header {", cls.record, "declaration")
        pre += extract(PROPERTY, "struct hfi_debug_header {", cls.record, "declaration")
        for sig in ("struct msm_vidc_mem_addr {", "struct msm_vidc_iface_q_info {", "enum msm_vidc_core_state {"):
            pre += extract(CORE, sig, cls.record, "declaration")
        pre += QUEUE_CORE + extract(VENUS, "bool __core_in_valid_state(", cls.record)
        source = pre
        for sig in ("static int __read_queue(", "int __iface_msgq_read(", "static int __iface_dbgq_read_size(",
                    "int __iface_dbgq_read(", "static void __flush_debug_queue("):
            source += extract(VENUS, sig, cls.record)
        cls.binary = cls.compile_unit(source + QUEUE_CASES, "receive-current")
        control = cls.compile_unit(pre + extract(OLD_VENUS, "static int __read_queue(", cls.record) + QUEUE_CONTROL,
                                   "receive-original", control=True)
        cls.control(control, "control-4100-overflow", "heap-buffer-overflow")


RESOURCE_CARRIERS = r'''
struct device_node { unsigned refs; };
struct device { struct device_node *of_node; struct device *parent; };
struct platform_device { struct device dev; };
struct regulator { unsigned refs, mode; };
struct clk { unsigned refs; };
struct icc_path { unsigned refs; };
struct llcc_slice_desc { unsigned refs; };
struct reset_control { unsigned gets; };
struct firmware { unsigned host; };
struct resource { u64 start, end; };
#define MEMREMAP_WC 1
#define REGULATOR_MODE_NORMAL 1
#define REGULATOR_MODE_FAST 2
#define CONFIG_MSM_MMRM 1
#define LLCC_VIDSC0 2
#define LLCC_VIDSC1 3
#define LLCC_VIDFW 17
#define MAX_FIRMWARE_NAME_SIZE 128
#define scnprintf snprintf
struct list_head { struct list_head *next, *prev; };
#define list_for_each_entry(p,h,m) for ((p) = (void *)((char *)(h)->next - offsetof(__typeof__(*(p)),m)); \
    &(p)->m != (h); (p) = (void *)((char *)(p)->m.next - offsetof(__typeof__(*(p)),m)))
static void add_tail(struct list_head *entry, struct list_head *head)
{ entry->next = head; entry->prev = head->prev; head->prev->next = entry; head->prev = entry; }
struct context_bank_info { struct list_head list; const char *name; struct {u32 start, size;} addr_range; };
'''

RESOURCE_CORE = r'''
struct msm_vidc_dt {
    struct regulator_set regulator_set; struct clock_set clock_set; struct bus_set bus_set;
    struct reset_set reset_set; struct subcache_set subcache_set; struct list_head context_banks;
    bool sys_cache_present; int fw_cookie; const char *fw_name;
};
struct msm_vidc_core {
    struct msm_vidc_dt *dt; struct platform_device *pdev; struct msm_vidc_core_power power;
    struct msm_vidc_core_capability *capabilities; bool power_enabled, handoff_done, hw_power_control;
    unsigned pm_work;
};
'''

RESOURCE_BOUNDARIES = r'''
enum fail_stage { NONE, REGULATOR, CLOCK, MMRM_STAGE, RESET, BUS, SUBCACHE };
static enum fail_stage fail_stage;
static unsigned fail_index;
static int failure = -EPROBE_DEFER, on_error, mdt_error, auth_error, protect_error, handoff_error, setup_error;
static struct regulator regulators[2]; static struct clk clocks[2]; static struct icc_path buses[3];
static struct llcc_slice_desc subcaches[2]; static struct reset_control resets[2];
static struct mmrm_client clients[2]; static unsigned client_refs[2];
static struct device_node node; static struct firmware firmware; static unsigned fw_refs, remaps, awake;
static unsigned regulator_gets, regulator_puts, clock_gets, clock_puts, mmrm_gets, mmrm_puts;
static unsigned bus_gets, bus_puts, cache_gets, cache_puts, reset_gets, asserts, deasserts;
static unsigned power_ons, power_offs, loads, auths, shutdowns, protects, cancels, traces;
static unsigned char firmware_ram[8192]; static char events[256]; static unsigned event_count;
static bool return_null_reset; static int assert_error, deassert_error;
static void event(char code) { assert(event_count < sizeof(events)); events[event_count++] = code; }
static bool failed(enum fail_stage stage, unsigned index) { return fail_stage == stage && fail_index == index; }
/* Host libc already declares strlcpy; this checked double must not collide. */
#define strlcpy host_fixture_strlcpy
static size_t strlcpy(char *out, const char *in, size_t size)
{ size_t length = strlen(in); assert(size); size_t copied = min(length, size - 1); memcpy(out, in, copied); out[copied] = 0; return length; }
static struct regulator *regulator_get(struct device *dev, const char *name)
{ assert(dev && name); unsigned i = name[1] - '0'; assert(i < 2); regulator_gets++; if (failed(REGULATOR,i)) return ERR_PTR(failure); assert(!regulators[i].refs); regulators[i].refs++; regulators[i].mode = REGULATOR_MODE_NORMAL; event('r'); return &regulators[i]; }
static void regulator_put(struct regulator *reg)
{ assert(reg && !IS_ERR(reg) && reg->refs == 1); reg->refs--; regulator_puts++; event('R'); }
static struct clk *clk_get(struct device *dev, const char *name)
{ assert(dev && name); unsigned i = name[1] - '0'; assert(i < 2); clock_gets++; if (failed(CLOCK,i)) return ERR_PTR(failure); assert(!clocks[i].refs); clocks[i].refs++; event('c'); return &clocks[i]; }
static void clk_put(struct clk *clock)
{ assert(clock && !IS_ERR(clock) && clock->refs == 1); clock->refs--; clock_puts++; event('C'); }
static struct mmrm_client *mmrm_client_register(struct mmrm_client_desc *desc)
{ unsigned i = desc->client_info.desc.client_id; assert(i < 2 && desc->client_info.desc.clk == &clocks[i] && clocks[i].refs == 1); mmrm_gets++; if (failed(MMRM_STAGE,i)) return NULL; assert(!client_refs[i]); client_refs[i]++; event('m'); return &clients[i]; }
static int mmrm_client_deregister(struct mmrm_client *client)
{ unsigned i = client == &clients[0] ? 0 : 1; assert(client == &clients[i] && client_refs[i] == 1); client_refs[i]--; mmrm_puts++; event('M'); return 0; }
static struct reset_control *devm_reset_control_get(struct device *dev, const char *name)
{ assert(dev && name); unsigned i = name[1] - '0'; assert(i < 2); reset_gets++; if (failed(RESET,i)) return ERR_PTR(failure); if (return_null_reset) return NULL; assert(!resets[i].gets); resets[i].gets++; return &resets[i]; }
static int reset_control_assert(struct reset_control *reset)
{ assert(reset && !IS_ERR(reset) && reset->gets == 1); asserts++; return assert_error; }
static int reset_control_deassert(struct reset_control *reset)
{ assert(reset && !IS_ERR(reset) && reset->gets == 1); deasserts++; return deassert_error; }
static struct icc_path *of_icc_get(struct device *dev, const char *name)
{ assert(dev && name); unsigned i = name[1] - '0'; assert(i < 3); bus_gets++; if (failed(BUS,i)) return ERR_PTR(failure); assert(!buses[i].refs); buses[i].refs++; event('b'); return &buses[i]; }
static void icc_put(struct icc_path *path)
{ assert(path && !IS_ERR(path) && path->refs == 1); path->refs--; bus_puts++; event('B'); }
static struct llcc_slice_desc *llcc_slice_getd(u32 id)
{ unsigned i = id == LLCC_VIDSC0 ? 0 : 1; assert(id == LLCC_VIDSC0 || id == LLCC_VIDSC1); cache_gets++; if (failed(SUBCACHE,i)) return ERR_PTR(failure); assert(!subcaches[i].refs); subcaches[i].refs++; event('s'); return &subcaches[i]; }
static void llcc_slice_putd(struct llcc_slice_desc *slice)
{ assert(slice && !IS_ERR(slice) && slice->refs == 1); slice->refs--; cache_puts++; event('S'); }
static bool msm_vidc_syscache_disable;
static unsigned regulator_get_mode(struct regulator *reg) { assert(reg && reg->refs); return reg->mode; }
static int regulator_set_mode(struct regulator *reg, unsigned mode)
{ assert(reg && reg->refs); if (mode == REGULATOR_MODE_FAST && handoff_error) return handoff_error; reg->mode = mode; return 0; }
static int regulator_is_enabled(struct regulator *reg) { assert(reg && reg->refs); return 1; }
static u64 resource_size(struct resource *resource) { return resource->end - resource->start + 1; }
static int of_property_read_u32(struct device_node *np, const char *name, int *out)
{ assert(np == &node && !strcmp(name, "pas-id")); *out = 9; return 0; }
static struct device_node *of_parse_phandle(struct device_node *np, const char *name, unsigned index)
{ assert(np == &node && !strcmp(name,"memory-region") && !index); node.refs++; return &node; }
static int of_address_to_resource(struct device_node *np, unsigned index, struct resource *out)
{ assert(np == &node && node.refs == 1 && !index); *out = (struct resource){0x85700000,0x85701fff}; return 0; }
static void of_node_put(struct device_node *np) { assert(np == &node && node.refs == 1); node.refs--; }
static int request_firmware(const struct firmware **out, const char *name, struct device *dev)
{ assert(dev && !strcmp(name,"vpu20_4v.mbn") && !fw_refs); fw_refs++; *out = &firmware; return 0; }
static ssize_t qcom_mdt_get_size(const struct firmware *fw) { assert(fw == &firmware && fw_refs); return 4096; }
static void *memremap(phys_addr_t phys, size_t size, int mode)
{ assert(phys == 0x85700000 && size == sizeof(firmware_ram) && mode == MEMREMAP_WC && !remaps); remaps++; return firmware_ram; }
static void memunmap(void *memory) { assert(memory == firmware_ram && remaps == 1); remaps--; }
static void release_firmware(const struct firmware *fw) { assert(fw == &firmware && fw_refs == 1); fw_refs--; }
static void pm_stay_awake(struct device *dev) { assert(dev && !awake); awake++; }
static void pm_relax(struct device *dev) { assert(dev && awake == 1); awake--; }
static int qcom_mdt_load(struct device *dev, const struct firmware *fw, const char *name, int pas,
                         void *memory, phys_addr_t phys, size_t size, void *reloc)
{ assert(dev && fw == &firmware && !strcmp(name,"vpu20_4v.mbn") && pas == 9 && memory == firmware_ram && phys == 0x85700000 && size == 8192 && !reloc && awake == 1); loads++; return mdt_error; }
static int qcom_scm_pas_auth_and_reset(int pas) { assert(pas == 9 && fw_refs == 1 && remaps == 1); auths++; return auth_error; }
static int qcom_scm_pas_shutdown(int pas) { assert(pas == 9); shutdowns++; return 0; }
static int qcom_scm_mem_protect_video_var(u32 start, u32 size, u32 nonpixel_start, u32 nonpixel_size)
{ assert(!start && size == 0x25800000 && nonpixel_start == 0x01000000 && nonpixel_size == 0x24800000); protects++; return protect_error; }
static void cancel_delayed_work(unsigned *work) { assert(work); cancels++; }
#define trace_msm_v4l2_vidc_fw_load(phase) ((void)(phase), (void)traces++)
#define trace_venus_hfi_var_done(a,b,c,d) do { (void)(a); (void)(b); (void)(c); (void)(d); } while (0)
static int __reset_ahb2axi_bridge(struct msm_vidc_core *core);
static int __acquire_regulators(struct msm_vidc_core *core);
static int host_power_on(struct msm_vidc_core *core)
{ assert(core && core->dt && regulators[0].refs && clocks[0].refs && buses[0].refs && subcaches[0].refs); power_ons++; if (on_error) return on_error; return __reset_ahb2axi_bridge(core); }
static int host_power_off(struct msm_vidc_core *core)
{ assert(core && core->power_enabled && regulators[0].refs && clocks[0].refs); power_offs++; assert(!__acquire_regulators(core)); return 0; }
static int host_setup_ucregion_memmap(struct msm_vidc_core *core)
{ assert(core && core->power_enabled && core->dt->fw_cookie == 9); return setup_error; }
#define call_venus_op(core,op,...) host_##op(__VA_ARGS__)
'''

RESOURCE_CASES = r'''
static struct regulator_info reg_info[2]; static struct clock_info clk_info[2];
static struct bus_info bus_info[3]; static struct subcache_info cache_info[2];
static struct reset_info reset_info[2]; static struct msm_vidc_core_capability caps[CORE_CAP_MAX];
static struct device parent; static struct platform_device pdev;
static struct msm_vidc_dt dt; static struct msm_vidc_core core;
static struct context_bank_info cb[2];
static void fixture(void)
{
    memset(regulators,0,sizeof(regulators)); memset(clocks,0,sizeof(clocks)); memset(buses,0,sizeof(buses));
    memset(subcaches,0,sizeof(subcaches)); memset(resets,0,sizeof(resets)); memset(client_refs,0,sizeof(client_refs));
    reg_info[0] = (struct regulator_info){.name="r0",.has_hw_power_collapse=true};
    reg_info[1] = (struct regulator_info){.name="r1",.has_hw_power_collapse=true};
    clk_info[0] = (struct clock_info){.name="c0",.clk_id=0,.has_scaling=true};
    clk_info[1] = (struct clock_info){.name="c1",.clk_id=1,.has_scaling=true};
    bus_info[0] = (struct bus_info){.name="b0",.dev=&pdev.dev};
    bus_info[1] = (struct bus_info){.name="b1",.dev=&pdev.dev};
    bus_info[2] = (struct bus_info){.name="b2",.dev=&pdev.dev};
    cache_info[0] = (struct subcache_info){.name="vidsc0"}; cache_info[1] = (struct subcache_info){.name="vidsc1"};
    reset_info[0] = (struct reset_info){.name="x0"}; reset_info[1] = (struct reset_info){.name="x1"};
    dt = (struct msm_vidc_dt){.regulator_set={reg_info,2},.clock_set={clk_info,2},.bus_set={bus_info,3},
        .subcache_set={cache_info,2},.reset_set={reset_info,2},.sys_cache_present=true,.fw_name="vpu20_4v"};
    dt.context_banks.next = dt.context_banks.prev = &dt.context_banks;
    cb[0] = (struct context_bank_info){.name="venus_ns",.addr_range={0x25800000,0xba800000}};
    cb[1] = (struct context_bank_info){.name="venus_sec_non_pixel",.addr_range={0x01000000,0x24800000}};
    add_tail(&cb[0].list,&dt.context_banks); add_tail(&cb[1].list,&dt.context_banks);
    pdev.dev.of_node = &node; pdev.dev.parent = &parent;
    caps[MMRM].value = 1; core = (struct msm_vidc_core){.dt=&dt,.pdev=&pdev,.capabilities=caps};
    fail_stage=NONE; fail_index=0; return_null_reset=false; assert_error=deassert_error=0;
    on_error=mdt_error=auth_error=protect_error=handoff_error=setup_error=0;
    event_count=0;
}
static void released(void)
{
    for (unsigned i=0;i<2;i++) assert(!regulators[i].refs && !clocks[i].refs && !subcaches[i].refs && !client_refs[i]);
    for (unsigned i=0;i<3;i++) assert(!buses[i].refs);
    assert(!fw_refs && !remaps && !awake && !node.refs);
}
int main(int argc,char **argv)
{
    assert(argc==2); const char *t=argv[1]; fixture();
    if (!strcmp(t,"reset-acquire-retry")) {
        fail_stage=RESET; fail_index=0;
        assert(__handle_reset_clk(&core,0,INIT)==-EPROBE_DEFER && !reset_info[0].rst);
        fail_stage=NONE; assert(!__handle_reset_clk(&core,0,INIT));
        assert(!__handle_reset_clk(&core,0,INIT) && reset_gets==2 && reset_info[0].rst==&resets[0]);
        reset_info[1].rst=ERR_PTR(-EPROBE_DEFER); assert(!__handle_reset_clk(&core,1,INIT) && reset_gets==3);
    } else if (!strcmp(t,"reset-action-errors")) {
        assert(!__handle_reset_clk(&core,0,INIT)); assert_error=-EIO;
        assert(__handle_reset_clk(&core,0,ASSERT)==-EIO && asserts==1 && !deasserts);
        deassert_error=-ETIMEDOUT;
        assert(__handle_reset_clk(&core,0,DEASSERT)==-ETIMEDOUT && deasserts==1);
        assert_error=deassert_error=0;
        assert(!__handle_reset_clk(&core,0,ASSERT) && !__handle_reset_clk(&core,0,DEASSERT));
    } else if (!strcmp(t,"reset-invalid-inputs")) {
        assert(__handle_reset_clk(NULL,0,INIT)==-EINVAL);
        assert(__handle_reset_clk(&core,-1,INIT)==-EINVAL && __handle_reset_clk(&core,2,INIT)==-EINVAL);
        assert(__handle_reset_clk(&core,0,ASSERT)==-ENODEV && __handle_reset_clk(&core,0,DEASSERT)==-ENODEV);
        assert(__handle_reset_clk(&core,0,99)==-EINVAL);
        return_null_reset=true; assert(__handle_reset_clk(&core,0,INIT)==-ENODEV && !reset_info[0].rst);
        dt.reset_set.reset_tbl=NULL; assert(__handle_reset_clk(&core,0,INIT)==-EINVAL);
        dt.reset_set.count=0; assert(!__handle_reset_clk(&core,0,INIT));
    } else if (!strcmp(t,"reset-bridge-stop")) {
        assert(!__handle_reset_clk(&core,0,INIT) && !__handle_reset_clk(&core,1,INIT));
        assert_error=-EIO; assert(__reset_ahb2axi_bridge(&core)==-EIO && asserts==1 && !deasserts && !sleeps);
        assert_error=0; deassert_error=-ETIMEDOUT;
        assert(__reset_ahb2axi_bridge(&core)==-ETIMEDOUT && asserts==3 && deasserts==1 && sleeps==2);
    } else if (!strncmp(t,"resources-",10) && strcmp(t,"resources-success-retry")) {
        enum fail_stage stage = !strcmp(t,"resources-regulator-failure") ? REGULATOR :
            !strcmp(t,"resources-clock-failure") ? CLOCK : !strcmp(t,"resources-mmrm-failure") ? MMRM_STAGE :
            !strcmp(t,"resources-reset-failure") ? RESET : !strcmp(t,"resources-bus-failure") ? BUS : SUBCACHE;
        unsigned count=stage==BUS?3:2;
        for (unsigned i=0;i<count;i++) {
            fixture(); fail_stage=stage; fail_index=i;
            int expected=stage==MMRM_STAGE?-EINVAL:-EPROBE_DEFER;
            assert(__init_resources(&core)==expected); released();
            unsigned puts=regulator_puts+clock_puts+mmrm_puts+bus_puts+cache_puts;
            __unload_fw(&core); assert(puts==regulator_puts+clock_puts+mmrm_puts+bus_puts+cache_puts);
        }
        assert(!power_ons && !loads && !auths);
    } else if (!strcmp(t,"resources-success-retry")) {
        for (unsigned i=0;i<2;i++) {
            assert(!__init_resources(&core) && !dt.fw_cookie);
            __unload_fw(&core); released();
            unsigned puts=regulator_puts+clock_puts+mmrm_puts+bus_puts+cache_puts;
            __unload_fw(&core); assert(puts==regulator_puts+clock_puts+mmrm_puts+bus_puts+cache_puts);
        }
        assert(reset_gets==2 && !shutdowns && !power_ons && !loads && !auths);
    } else if (!strcmp(t,"load-resource-failure")) {
        fail_stage=SUBCACHE; fail_index=1;
        assert(__load_fw(&core)==-EPROBE_DEFER); released();
        assert(!power_ons && !loads && !auths && !dt.fw_cookie);
        assert(event_count>=10 && !memcmp(events+event_count-10,"SBBBMMCCRR",10));
    } else if (!strcmp(t,"load-power-failure")) {
        on_error=-EBUSY; assert(__load_fw(&core)==-EBUSY); released();
        assert(power_ons==1 && !power_offs && !loads && !auths && !core.power_enabled);
    } else if (!strcmp(t,"load-mdt-auth-failures")) {
        mdt_error=-EIO; assert(__load_fw(&core)==-EIO); released();
        assert(loads==1 && !auths && power_offs==1 && !dt.fw_cookie);
        mdt_error=0; auth_error=-EACCES; assert(__load_fw(&core)==-EACCES); released();
        assert(loads==2 && auths==1 && power_offs==2 && !shutdowns);
    } else if (!strcmp(t,"load-protect-handoff-setup-failures")) {
        protect_error=-EACCES; assert(__load_fw(&core)==-EACCES); released();
        protect_error=0; handoff_error=-EIO; assert(__load_fw(&core)==-EIO); released();
        handoff_error=0; setup_error=-EINVAL; assert(__load_fw(&core)==-EINVAL); released();
        assert(loads==3 && auths==3 && shutdowns==3 && power_offs==3 && !dt.fw_cookie);
    } else if (!strcmp(t,"load-success-unload-retry")) {
        for (unsigned i=0;i<2;i++) {
            assert(!__load_fw(&core) && dt.fw_cookie==9 && core.power_enabled && !fw_refs && !remaps);
            __unload_fw(&core); released(); assert(!core.power_enabled && !dt.fw_cookie);
        }
        assert(loads==2 && auths==2 && protects==2 && shutdowns==2 && power_offs==2 && reset_gets==2);
    } else if (!strcmp(t,"control-reset-defer")) {
        fail_stage=RESET; assert(__handle_reset_clk(&core,0,INIT)==-EPROBE_DEFER);
    } else if (!strcmp(t,"control-llcc-unwind")) {
        fail_stage=SUBCACHE; fail_index=1; assert(__load_fw(&core)==-EPROBE_DEFER); released();
    } else {
        assert(!strcmp(t,"control-no-cookie-unload")); assert(!__init_resources(&core)); __unload_fw(&core); released();
    }
    assert(!warnings); puts("ok"); return 0;
}
'''

RESOURCE_NAMES = ("reset-acquire-retry", "reset-action-errors", "reset-invalid-inputs", "reset-bridge-stop",
                  "resources-regulator-failure", "resources-clock-failure", "resources-mmrm-failure",
                  "resources-reset-failure", "resources-bus-failure", "resources-llcc-failure",
                  "resources-success-retry", "load-resource-failure", "load-power-failure",
                  "load-mdt-auth-failures", "load-protect-handoff-setup-failures", "load-success-unload-retry")


class VideoFirmwareResourceLifecycleTests(FirmwareNativeTest):
    @classmethod
    def setUpClass(cls):
        cls.record = PROVENANCE[cls.__name__] = new_record(RESOURCE_NAMES,
            ["reset_control acquisition/assert/deassert", "clock/regulator/interconnect/LLCC/MMRM provider refs",
             "SCM/MDT/request_firmware/memremap/DT/PM", "variant power callbacks", "OS delays and diagnostics"])
        pre = PRIMITIVES + RESOURCE_CARRIERS
        for sig in ("enum mmrm_client_domain {", "enum mmrm_client_type {", "enum mmrm_client_priority {",
                    "enum mmrm_cb_type {", "struct mmrm_res_val_chng {", "struct mmrm_client_notifier_data {",
                    "struct mmrm_client {", "struct mmrm_clk_client_desc {", "struct mmrm_client_desc {"):
            if sig == "struct mmrm_clk_client_desc {":
                pre += extract(MMRM_HEADER, "MMRM_CLK_CLIENT_NAME_SIZE", cls.record, "macro")
            pre += extract(MMRM_HEADER, sig, cls.record, "declaration")
        for sig in ("struct regulator_info {", "struct regulator_set {", "struct clock_info {", "struct clock_set {",
                    "struct bus_info {", "struct bus_set {", "struct reset_info {", "struct reset_set {",
                    "struct subcache_info {", "struct subcache_set {"):
            pre += extract(DT, sig, cls.record, "declaration")
        for name in ("venus_hfi_for_each_thing", "venus_hfi_for_each_thing_reverse", "venus_hfi_for_each_thing_continue",
                     "venus_hfi_for_each_thing_reverse_continue", "venus_hfi_for_each_regulator",
                     "venus_hfi_for_each_regulator_reverse", "venus_hfi_for_each_regulator_reverse_continue",
                     "venus_hfi_for_each_clock", "venus_hfi_for_each_clock_reverse", "venus_hfi_for_each_bus",
                     "venus_hfi_for_each_bus_reverse", "venus_hfi_for_each_subcache", "venus_hfi_for_each_subcache_reverse"):
            pre += extract(DT, name, cls.record, "macro")
        pre += extract(INTERNAL, "enum msm_vidc_core_capability_type {", cls.record, "declaration")
        pre += extract(INTERNAL, "struct msm_vidc_core_capability {", cls.record, "declaration")
        pre += extract(CORE, "struct msm_vidc_core_power {", cls.record, "declaration")
        pre += RESOURCE_CORE
        pre += extract(VENUS, "struct tzbsp_memprot {", cls.record, "declaration")
        pre += extract(VENUS, "enum reset_state {", cls.record, "declaration")
        pre += RESOURCE_BOUNDARIES
        signatures = ("static void __fatal_error(", "bool is_sys_cache_present(", "int __acquire_regulator(",
            "static int __acquire_regulators(", "static int __hand_off_regulator(", "static int __hand_off_regulators(",
            "static int __protect_cp_mem(", "static void __deinit_clocks(", "static int __init_clocks(",
            "static void __deregister_mmrm(", "static int __register_mmrm(", "static int __handle_reset_clk(",
            "int __reset_ahb2axi_bridge(", "static void __deinit_bus(", "static int __init_bus(",
            "static void __deinit_regulators(", "static int __init_regulators(", "static void __deinit_subcaches(",
            "static int __init_subcaches(", "static int __init_resources(", "static void __deinit_resources(",
            "static int __venus_power_off(", "static int __venus_power_on(", "static int __load_fw_to_memory(",
            "int __load_fw(", "void __unload_fw(")
        source = pre + "".join(extract(VENUS, sig, cls.record) for sig in signatures)
        cls.binary = cls.compile_unit(source + RESOURCE_CASES, "resources-current")
        original = pre + "".join(extract(OLD_VENUS, sig, cls.record) for sig in signatures)
        control = cls.compile_unit(original + RESOURCE_CASES, "resources-original", control=True)
        for case in ("control-reset-defer", "control-llcc-unwind", "control-no-cookie-unload"):
            cls.control(control, case, "Assertion")


IRIS_BOUNDARIES = r'''
struct msm_vidc_core { unsigned host; };
static unsigned writes, reads, ready_read=1, fail_write, fail_read;
static u32 status=1;
static int __write_register(struct msm_vidc_core *core,u32 reg,u32 value)
{ assert(core && (reg==CTRL_INIT_IRIS2 || reg==CPU_CS_H2XSOFTINTEN_IRIS2 || reg==CPU_CS_X2RPMh_IRIS2));
  assert(value==(reg==CPU_CS_X2RPMh_IRIS2?0U:1U)); writes++; return writes==fail_write?-EIO:0; }
static int __read_register(struct msm_vidc_core *core,u32 reg,u32 *out)
{ assert(core && reg==CTRL_STATUS_IRIS2 && out); reads++; if (reads==fail_read) return -EACCES;
  *out = reads>=ready_read?status:0; return 0; }
'''

IRIS_CASES = r'''
int main(int argc,char **argv)
{
    assert(argc==2); const char *t=argv[1]; struct msm_vidc_core core={0};
    if (!strcmp(t,"ready-first-last")) {
        assert(!__boot_firmware_iris2(&core) && writes==3 && reads==1);
        writes=reads=sleeps=0; ready_read=1000;
        assert(!__boot_firmware_iris2(&core) && writes==3 && reads==1000);
    } else if (!strcmp(t,"uc-region-error")) {
        status=4; assert(__boot_firmware_iris2(&core)==-EINVAL && writes==1 && reads==1 && !sleeps);
        writes=reads=0; status=5; assert(__boot_firmware_iris2(&core)==-EINVAL && writes==1);
    } else if (!strcmp(t,"timeout-invalid-core")) {
        assert(__boot_firmware_iris2(NULL)==-EINVAL && !writes && !reads);
        ready_read=1001; assert(__boot_firmware_iris2(&core)==-ETIME && writes==1 && reads==1000 && sleeps==1000);
    } else if (!strcmp(t,"register-errors-stop")) {
        fail_write=1; assert(__boot_firmware_iris2(&core)==-EIO && !reads);
        writes=reads=0; fail_write=0; fail_read=1;
        assert(__boot_firmware_iris2(&core)==-EACCES && writes==1 && reads==1);
        for (unsigned stage=2;stage<=3;stage++) {
            writes=reads=0; fail_read=0; fail_write=stage;
            assert(__boot_firmware_iris2(&core)==-EIO && writes==stage && reads==1);
        }
    } else {
        assert(!strcmp(t,"control-uc-region-error")); status=4; assert(__boot_firmware_iris2(&core)==-EINVAL);
    }
    puts("ok"); return 0;
}
'''

IRIS_NAMES = ("ready-first-last", "uc-region-error", "timeout-invalid-core", "register-errors-stop")


class VideoIris2BootErrorTests(FirmwareNativeTest):
    @classmethod
    def setUpClass(cls):
        cls.record = PROVENANCE[cls.__name__] = new_record(IRIS_NAMES, ["MMIO register read/write", "usleep_range"])
        pre = PRIMITIVES
        names = ("CPU_BASE_OFFS_IRIS2", "CPU_CS_BASE_OFFS_IRIS2", "CPU_CS_SCIACMD_IRIS2",
                 "CPU_CS_SCIACMDARG0_IRIS2", "CPU_CS_SCIACMDARG0_HFI_CTRL_ERROR_STATUS_BMSK_IRIS2",
                 "CPU_CS_H2XSOFTINTEN_IRIS2", "CPU_CS_X2RPMh_IRIS2", "CTRL_INIT_IRIS2",
                 "CTRL_STATUS_IRIS2", "CTRL_ERROR_STATUS__M_IRIS2")
        for name in names:
            pre += extract(IRIS, name, cls.record, "macro")
        pre += IRIS_BOUNDARIES
        cls.binary = cls.compile_unit(pre + extract(IRIS, "static int __boot_firmware_iris2(", cls.record) + IRIS_CASES,
                                      "iris2-current")
        control = cls.compile_unit(pre + extract(OLD_IRIS, "static int __boot_firmware_iris2(", cls.record) + IRIS_CASES,
                                   "iris2-original", control=True)
        cls.control(control, "control-uc-region-error", "Assertion")


for cls, cases in ((VideoHfiReceiveBoundsTests, QUEUE_NAMES), (VideoFirmwareResourceLifecycleTests, RESOURCE_NAMES),
                   (VideoIris2BootErrorTests, IRIS_NAMES)):
    for case in cases:
        setattr(cls, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))
# Do not leave the loop variable bound: unittest discovery would load it again.
del cls, cases, case


class VideoFirmwarePreservedChainTests(unittest.TestCase):
    def test_authentication_handshake_watchdog_and_header_unchanged(self):
        record = PROVENANCE[type(self).__name__] = new_record(["preserved-chain"], [])
        proof = json.loads((BEFORE / "source-identities.json").read_bytes())
        self.assertEqual(digest(OLD_VENUS.read_bytes()), proof["before"][str(VENUS)]["sha256"])
        self.assertEqual(digest(OLD_IRIS.read_bytes()), proof["before"][str(IRIS)]["sha256"])
        self.assertEqual(digest(HFI_HEADER.read_bytes()), proof["header_before"]["sha256"])
        for source, before, signatures in (
            (VENUS, OLD_VENUS, ("static int __load_fw_to_memory(", "static int __protect_cp_mem(",
                "static int __response_handler(", "int venus_hfi_core_init(", "int venus_hfi_core_deinit(",
                "irqreturn_t venus_hfi_isr(", "irqreturn_t venus_hfi_isr_handler(")),
            (IRIS, OLD_IRIS, ("static int __watchdog_iris2(", "static int __setup_ucregion_memory_map_iris2("))):
            for sig in signatures:
                current = production_function(snapshot(source), sig)
                self.assertEqual(current, production_function(snapshot(before), sig), str(source) + "::" + sig)
                extract(source, sig, record)
        record["source_sha256"][str(HFI_HEADER)] = digest(HFI_HEADER.read_bytes())
        record["passed_cases"].append("preserved-chain")


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    changed = {str(path): digest(path.read_bytes()) for path, raw in SNAPSHOTS.items() if path.read_bytes() != raw}
    for record in PROVENANCE.values():
        record["sources_changed_during_run_sha256"] = changed
        record["run_counts"] = {"tests_run": result.testsRun, "failures": len(result.failures),
                                "errors": len(result.errors), "skips": len(result.skipped)}
    print("PROVENANCE=" + json.dumps(PROVENANCE, ensure_ascii=False, sort_keys=True), flush=True)
    raise SystemExit(0 if result.wasSuccessful() and not changed else 1)
