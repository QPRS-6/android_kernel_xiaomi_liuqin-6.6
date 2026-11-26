#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""HOST-ONLY packet witnesses executing unchanged production camera C.

The direct-payload helper, property/system commands, stream-settings serializer,
abort work item, destroy command, queue writer and LX7 CPAS callbacks come from
the production files. Wire declarations and Linux 6.6 memcpy/overflow guards are
extracted, not reconstructed. The original CPAS callback is a separate executable.

Allocation, IOVA lookup, completions, diagnostics, locks and interrupt delivery
are tracked host boundaries. A captured write is an attempt, not firmware receipt.
Completion boundaries NEVER report a firmware response: successful writes in
stream/destroy cases must subsequently time out. The queue writer's HFI_READY is
explicitly seeded RAM-only test state, not an executed initialization/handshake.
No module, device, ADB, camera, firmware, sensor or hardware readiness is tested.

Run this file alone with python3 -B. PROVENANCE binds results to the exact source
bytes compiled, and source drift fails the fixture rather than changing production.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shlex
import subprocess
import sys
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function


CAMERA = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/camera-kernel"
FROZEN = Path("/tmp/opencode/v63-camera-build01/camera")
REVIEW = KERNEL / "dist/host-v63-fingerprint-camera-review-20261125-01"
MANAGER = CAMERA / "drivers/cam_icp/icp_hw/icp_hw_mgr/cam_icp_hw_mgr.c"
MANAGER_HEADER = MANAGER.with_suffix(".h")
SESSION = CAMERA / "drivers/cam_icp/fw_inc/hfi_session_defs.h"
SYSTEM = CAMERA / "drivers/cam_icp/fw_inc/hfi_sys_defs.h"
HFI = CAMERA / "drivers/cam_icp/hfi.c"
HFI_REG = CAMERA / "drivers/cam_icp/fw_inc/hfi_reg.h"
HFI_INTF = CAMERA / "drivers/cam_icp/fw_inc/hfi_intf.h"
CPAS = CAMERA / "drivers/cam_cpas/include/cam_cpas_api.h"
LX7 = CAMERA / "drivers/cam_icp/icp_hw/lx7_hw/lx7_core.c"
FORTIFY = KERNEL / "include/linux/fortify-string.h"
OVERFLOW = KERNEL / "include/linux/overflow.h"
PROVENANCE = {}

EXTRA_FLAGS = (
    "-fno-pie", "-no-pie", "-fno-sanitize-recover=all",
    "-ftrivial-auto-var-init=pattern", "-Werror=implicit-function-declaration",
    "-Werror=incompatible-pointer-types", "-Werror=return-type",
    "-Werror=attribute-warning", "-Wno-unused-function", "-Wno-unused-parameter",
)


class ProductionFixture:
    """Capture once; retain exact declarations, definitions and macro bodies."""

    def __init__(self, paths):
        paths = set(paths) | {Path(__file__).resolve(), Path(__file__).with_name("qseecom_test_support.py")}
        self.raw = {path: path.read_bytes() for path in sorted(paths)}
        self.text = {path: data.decode("utf-8") for path, data in self.raw.items()}
        self.records = []
        self.original_hashes = {}

    def retain(self, path, body, kind, signature, compiled_symbol=None):
        text = self.text[path]
        line = text[:text.index(body.rstrip("\n"))].count("\n") + 1
        self.records.append({
            "path": str(path), "kind": kind, "signature": signature, "line": line,
            "sha256": hashlib.sha256(body.encode()).hexdigest(),
            "compiled_symbol": compiled_symbol,
        })
        return f"\n#line {line} {json.dumps(str(path), ensure_ascii=False)}\n" + body

    def declaration(self, path, signature, compiled_symbol=None):
        text = self.text[path]
        try:
            start = text.index(signature)
            body = text.index("{", start)
            depth, end = 1, body + 1
            while depth:
                depth += (text[end] == "{") - (text[end] == "}")
                end += 1
            end = text.index(";", end) + 1
            result = text[start:end] + "\n"
        except (ValueError, IndexError) as error:
            raise AssertionError(f"production declaration mismatch: {path}: {signature}") from error
        return self.retain(path, result, "declaration", signature, compiled_symbol)

    def prototype(self, path, signature):
        text = self.text[path]
        start = text.index(signature)
        # Attribute diagnostic strings themselves can contain semicolons.
        end = re.search(r";[ \t]*(?:\r?\n|$)", text[start:])
        if not end:
            raise AssertionError(f"production prototype mismatch: {path}: {signature}")
        body = text[start:start + end.start() + 1] + "\n"
        return self.retain(path, body, "prototype", signature)

    def function(self, path, signature):
        try:
            body = production_function(self.text[path], signature)
        except (ValueError, IndexError) as error:
            raise AssertionError(f"production function mismatch: {path}: {signature}") from error
        symbol = signature.split("(")[0].split()[-1]
        return self.retain(path, body, "function", signature, symbol)

    def macro(self, path, name, occurrence=0):
        lines = self.text[path].splitlines(keepends=True)
        pattern = re.compile(r"^#define\s+" + re.escape(name) + r"(?:\(|\s|$)")
        matches = [i for i, line in enumerate(lines) if pattern.match(line)]
        if len(matches) <= occurrence:
            raise AssertionError(f"production macro mismatch: {path}: {name}")
        start = end = matches[occurrence]
        while lines[end].rstrip().endswith("\\"):
            end += 1
        return self.retain(path, "".join(lines[start:end + 1]), "macro", name)

    def macros(self, path, pattern):
        names = re.findall(r"^#define\s+([A-Za-z_]\w*)\b", self.text[path], re.M)
        return "".join(self.macro(path, name) for name in dict.fromkeys(names) if re.fullmatch(pattern, name))

    def verify_original(self, path):
        inventory_path = REVIEW / "before-camera-source-inventory.json"
        inventory = json.loads(self.text[inventory_path])
        relative = str(path.relative_to(FROZEN))
        expected = inventory[relative]["sha256"]
        actual = hashlib.sha256(self.raw[path]).hexdigest()
        if actual != expected:
            raise AssertionError(f"frozen production source differs from original inventory: {path}")
        self.original_hashes[str(path)] = expected


HOST = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <setjmp.h>
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "Camera wire-byte witnesses require a little-endian host"
#endif
typedef size_t __kernel_size_t;
typedef uint32_t __u32;
typedef int32_t __s32;
typedef uint64_t __u64;
typedef uint64_t u64;
typedef uint64_t dma_addr_t;
#define __packed __attribute__((packed))
#define __iomem
#define __must_check __attribute__((warn_unused_result))
#ifndef __always_inline
#define __always_inline inline __attribute__((always_inline))
#endif
#define __gnu_inline __attribute__((gnu_inline))
#define __overloadable
#define __noreturn __attribute__((noreturn))
#define __cold __attribute__((cold))
#define __compiletime_error(msg) __attribute__((error(msg)))
#define __compiletime_warning(msg) __attribute__((warning(msg)))
#define unlikely(x) __builtin_expect(!!(x), 0)
#define IS_ENABLED(x) (x)
#define KBUILD_EXTRA_WARN1 1
#define GFP_KERNEL 0
#define U32_MAX UINT32_MAX
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define PTR_TO_U64(p) ((uint64_t)(uintptr_t)(p))
#define CAM_HFI 0
#define CAM_ICP 1
static struct { bool rate_limited; char message[256]; } logs[128];
static unsigned log_count, fortify_warnings, fortify_panics;
static bool expected_fortify_panic;
static jmp_buf fortify_target;
static void host_log(bool rate_limited, const char *format, ...)
{
    assert(log_count < ARRAY_SIZE(logs));
    logs[log_count].rate_limited = rate_limited;
    va_list args;
    va_start(args, format);
    int length = vsnprintf(logs[log_count].message, sizeof(logs[log_count].message), format, args);
    va_end(args);
    assert(length >= 0 && (size_t)length < sizeof(logs[log_count].message));
    log_count++;
}
#define CAM_ERR(category, ...) host_log(false, __VA_ARGS__)
#define CAM_ERR_RATE_LIMIT(category, ...) host_log(true, __VA_ARGS__)
#define CAM_DBG(...) ((void)0)
static bool host_warn_once(bool condition)
{ if (condition) fortify_warnings++; return condition; }
#define WARN_ONCE(condition, ...) host_warn_once(!!(condition))
void fortify_panic(const char *name)
{
    assert(name);
    fortify_panics++;
    if (expected_fortify_panic) longjmp(fortify_target, 1);
    fprintf(stderr, "unexpected production fortify panic: %s\n", name);
    abort();
}
static bool is_case(const char *actual, const char *expected)
{ return !strcmp(actual, expected); }
static void put32(uint8_t *bytes, uint32_t value)
{ for (unsigned i = 0; i < 4; i++) bytes[i] = (uint8_t)(value >> (8 * i)); }
static void put64(uint8_t *bytes, uint64_t value)
{ for (unsigned i = 0; i < 8; i++) bytes[i] = (uint8_t)(value >> (8 * i)); }
static uint32_t get32(const uint8_t *bytes)
{
    uint32_t value = 0;
    for (unsigned i = 0; i < 4; i++) value |= (uint32_t)bytes[i] << (8 * i);
    return value;
}
'''


def memory_guards(fixture):
    """Keep the real 6.6 fortified memcpy, including warnings and panic checks."""
    source = ""
    for name in ("__FORTIFY_INLINE", "__RENAME", "__compiletime_lessthan"):
        source += fixture.macro(FORTIFY, name)
    source += "\n#if __has_builtin(__builtin_dynamic_object_size)\n"
    for name in ("__struct_size", "__member_size"):
        source += fixture.macro(FORTIFY, name)
    source += "\n#else\n"
    for name in ("__struct_size", "__member_size"):
        source += fixture.macro(FORTIFY, name, occurrence=1)
    source += "\n#endif\n"
    for signature in (
        "void __read_overflow2(", "void __read_overflow2_field(",
        "void __write_overflow(", "void __write_overflow_field(",
        "extern void *__underlying_memcpy(",
    ):
        source += fixture.prototype(FORTIFY, signature)
    source += fixture.function(FORTIFY, "__FORTIFY_INLINE bool fortify_memcpy_chk(")
    source += fixture.macro(FORTIFY, "__fortify_memcpy_chk")
    source += fixture.macro(FORTIFY, "memcpy")
    return source


def overflow_guards(fixture):
    source = fixture.macro(KERNEL / "include/linux/const.h", "__is_constexpr")
    source += fixture.macro(KERNEL / "include/linux/compiler_types.h", "__same_type")
    source += fixture.macro(KERNEL / "include/linux/build_bug.h", "BUILD_BUG_ON_ZERO", occurrence=1)
    source += fixture.macro(KERNEL / "include/linux/compiler.h", "__must_be_array")
    source += fixture.function(OVERFLOW, "static inline bool __must_check __must_check_overflow(")
    for name in ("check_add_overflow", "check_mul_overflow", "flex_array_size", "struct_size"):
        source += fixture.macro(OVERFLOW, name)
    for signature in (
        "static inline size_t __must_check size_mul(",
        "static inline size_t __must_check size_add(",
    ):
        source += fixture.function(OVERFLOW, signature)
    return source


GUARD_FILES = (
    FORTIFY, OVERFLOW, KERNEL / "include/linux/const.h",
    KERNEL / "include/linux/compiler_types.h", KERNEL / "include/linux/build_bug.h",
    KERNEL / "include/linux/compiler.h",
)
SESSION_DECLARATIONS = (
    "struct mem_map_region_data {", "struct hfi_cmd_ipe_bps_map {",
    "struct abort_data {", "struct hfi_cmd_abort {",
    "struct hfi_cmd_abort_destroy {", "struct hfi_cmd_ipebps_async {",
    "struct ipe_bps_destroy {",
)
SYSTEM_DECLARATIONS = (
    "struct hfi_debug {", "struct hfi_ipe_bps_pc {", "struct hfi_cmd_ubwc_cfg {",
    "struct hfi_cmd_ubwc_cfg_ext {", "struct hfi_cmd_sys_init {", "struct hfi_cmd_pc_prep {",
    "struct hfi_cmd_prop {", "struct hfi_cmd_ping_pkt {", "struct hfi_cmd_sys_reset_pkt {",
)


def session_declarations(fixture):
    return (fixture.macros(SESSION, r"HFI_.*") + fixture.macros(SYSTEM, r"HFI_.*|NUM_HFI_.*")
            + "".join(fixture.declaration(SESSION, signature) for signature in SESSION_DECLARATIONS))


def hfi_declarations(fixture):
    source = session_declarations(fixture)
    source += "".join(fixture.declaration(SYSTEM, signature) for signature in SYSTEM_DECLARATIONS)
    source += fixture.declaration(SESSION, "struct hfi_cmd_create_handle {")
    source += "\nstruct mutex { bool held; };\n"
    for signature in ("struct hfi_mem {", "struct hfi_mem_info {", "struct hfi_ops {"):
        source += fixture.declaration(HFI_INTF, signature)
    source += fixture.macros(HFI_REG, r"MAX_ICP_HFI_QUEUES|ICP_HFI_MAX_MSG_SIZE_IN_WORDS|BYTE_WORD_SHIFT")
    for signature in (
        "enum hfi_state {", "enum qhdr_q_id {", "struct hfi_qtbl_hdr {",
        "struct hfi_q_hdr {", "struct hfi_qtbl {", "struct hfi_info {",
    ):
        source += fixture.declaration(HFI_REG, signature)
    source += "\nstatic struct hfi_info *g_hfi;\n"
    return source


WIRE_ASSERTIONS = r'''
_Static_assert(sizeof(struct hfi_cmd_ipebps_async) == 40, "nominal async wire struct");
_Static_assert(_Alignof(struct hfi_cmd_ipebps_async) == 1, "packed async wire header");
_Static_assert(offsetof(struct hfi_cmd_ipebps_async, size) == 0, "size offset");
_Static_assert(offsetof(struct hfi_cmd_ipebps_async, pkt_type) == 4, "packet type offset");
_Static_assert(offsetof(struct hfi_cmd_ipebps_async, opcode) == 8, "opcode offset");
_Static_assert(offsetof(struct hfi_cmd_ipebps_async, user_data1) == 12, "first user data offset");
_Static_assert(offsetof(struct hfi_cmd_ipebps_async, user_data2) == 20, "second user data offset");
_Static_assert(offsetof(struct hfi_cmd_ipebps_async, num_fw_handles) == 28, "handle count offset");
_Static_assert(offsetof(struct hfi_cmd_ipebps_async, fw_handles) == 32, "handle offset");
_Static_assert(offsetof(struct hfi_cmd_ipebps_async, payload.direct) == 36, "direct offset");
_Static_assert(offsetof(struct hfi_cmd_ipebps_async, payload.indirect) == 36, "indirect offset");
_Static_assert(sizeof(((struct hfi_cmd_ipebps_async *)0)->payload.direct) == 4, "direct[1] retained");
_Static_assert(sizeof(struct hfi_cmd_ipe_bps_map) == 12, "true flexible map header");
_Static_assert(offsetof(struct hfi_cmd_ipe_bps_map, mem_map_region_sets) == 12, "map rows offset");
_Static_assert(sizeof(struct mem_map_region_data) == 8, "map row size");
_Static_assert(offsetof(struct mem_map_region_data, len) == 4, "map row length offset");
_Static_assert(sizeof(struct hfi_cmd_abort) == 16, "abort payload, including u64");
_Static_assert(offsetof(struct hfi_cmd_abort, user_data) == 8, "abort user data offset");
_Static_assert(sizeof(struct hfi_cmd_abort_destroy) == 8, "destroy payload size");
'''

PACKET_CASES = r'''
static void packet_copy(const void *payload, const uint8_t *expected_payload, size_t bytes,
                        size_t padding, bool unaligned, bool exact_allocation)
{
    const size_t packet_size = 36 + bytes + padding;
    const size_t prefix = exact_allocation ? 0 : 16 + (unaligned ? 1 : 0);
    const size_t suffix = exact_allocation ? 0 : 16;
    const size_t total = prefix + packet_size + suffix;
    uint8_t *storage = malloc(total), *expected = malloc(total);
    assert(storage && expected && packet_size >= 36 && packet_size <= UINT32_MAX);
    memset(storage, 0xa5, total);
    struct hfi_cmd_ipebps_async *cmd = (void *)(storage + prefix);
    cmd->size = (uint32_t)packet_size;
    cmd->pkt_type = HFI_CMD_IPEBPS_ASYNC_COMMAND_DIRECT;
    cmd->opcode = 0x10203040;
    cmd->user_data1 = UINT64_C(0x0123456789abcdef);
    cmd->user_data2 = UINT64_C(0xfedcba9876543210);
    cmd->num_fw_handles = 1;
    cmd->fw_handles[0] = 0x76543210;
    memcpy(expected, storage, total);
    for (size_t i = 0; i < bytes; i++) expected[prefix + 36 + i] = expected_payload[i];
    assert(!cam_icp_copy_direct_payload(cmd, packet_size, payload, bytes));
    assert(!memcmp(storage, expected, total));
    assert(!fortify_warnings && !fortify_panics);
    free(expected); free(storage);
}
static void run_packet(const char *name)
{
    if (!strncmp(name, "layout-", 7)) {
        if (is_case(name, "layout-async-union-preserves-original")) {
            assert(sizeof(struct original_hfi_cmd_ipebps_async) == sizeof(struct hfi_cmd_ipebps_async));
            assert(offsetof(struct original_hfi_cmd_ipebps_async, payload.direct) == 36);
            struct hfi_cmd_ipebps_async cmd = { .payload.indirect = 0xdeadbeef };
            uint8_t bytes[40]; memcpy(bytes, &cmd, sizeof(bytes));
            assert(get32(bytes + 36) == 0xdeadbeef && cmd.payload.direct[0] == 0xdeadbeef);
        } else if (is_case(name, "layout-map-flexible-preserves-original-rows")) {
            struct original_hfi_cmd_ipe_bps_map old = { .user_data = UINT64_C(0x8877665544332211),
                .mem_map_request_num = 1, .mem_map_region_sets = {{0x12345678, 0x90abcdef}} };
            uint8_t expected[20] = {0};
            put64(expected, UINT64_C(0x8877665544332211)); put32(expected + 8, 1);
            put32(expected + 12, 0x12345678); put32(expected + 16, 0x90abcdef);
            assert(sizeof(old) == 20 && offsetof(struct original_hfi_cmd_ipe_bps_map, mem_map_region_sets) == 12);
            assert(!memcmp(&old, expected, sizeof(expected)));
            for (size_t count = 1; count <= 17; count++) {
                struct hfi_cmd_ipe_bps_map *map = NULL;
                assert(struct_size(map, mem_map_region_sets, count) == sizeof(old) + (count - 1) * 8);
            }
        } else {
            assert(is_case(name, "layout-abort-destroy-exact-packet-sizes"));
            assert(36 + sizeof(struct hfi_cmd_abort) == 52);
            assert(36 + sizeof(struct hfi_cmd_abort_destroy) == 44);
            assert(size_add(SIZE_MAX - 3, 4) == SIZE_MAX);
            struct hfi_cmd_ipe_bps_map *map = NULL;
            volatile size_t huge = SIZE_MAX;
            assert(struct_size(map, mem_map_region_sets, huge) == SIZE_MAX);
        }
        return;
    }
    if (!strncmp(name, "copy-abort-", 11)) {
        bool zero = is_case(name, "copy-abort-all-requests-zero");
        struct hfi_cmd_abort payload = { .abort = {zero ? 0 : 1, {zero ? 0 : 0xf1e2d3c4}},
                                        .user_data = UINT64_C(0x8877665544332211) };
        if (zero) payload.user_data = 0;
        uint8_t expected[16] = {0};
        put32(expected, payload.abort.num_req_ids); put32(expected + 4, payload.abort.num_req_id[0]);
        put64(expected + 8, payload.user_data);
        packet_copy(&payload, expected, sizeof(payload), 0, false,
                    is_case(name, "copy-abort-exact-asan-allocation"));
    } else if (!strncmp(name, "copy-destroy-", 13)) {
        struct hfi_cmd_abort_destroy payload = { .user_data = UINT64_C(0xfedcba9876543210) };
        uint8_t expected[8]; put64(expected, payload.user_data);
        packet_copy(&payload, expected, sizeof(payload), 0, false,
                    is_case(name, "copy-destroy-exact-asan-allocation"));
    } else if (!strncmp(name, "copy-map-", 9)) {
        size_t count = is_case(name, "copy-map-one-row") ? 1 :
                       is_case(name, "copy-map-seventeen-rows") ? 17 : 4;
        struct hfi_cmd_ipe_bps_map *map;
        size_t bytes = struct_size(map, mem_map_region_sets, count);
        map = malloc(bytes); uint8_t *expected = calloc(1, bytes);
        assert(map && expected && bytes == 12 + count * 8);
        map->user_data = UINT64_C(0xc3d4e5f60718293a); map->mem_map_request_num = count;
        put64(expected, map->user_data); put32(expected + 8, count);
        for (size_t i = 0; i < count; i++) {
            map->mem_map_region_sets[i].start_addr = 0x10002000 + i * 0x112233;
            map->mem_map_region_sets[i].len = 0x10203040 + i * 0x1234;
            put32(expected + 12 + i * 8, map->mem_map_region_sets[i].start_addr);
            put32(expected + 16 + i * 8, map->mem_map_region_sets[i].len);
        }
        packet_copy(map, expected, bytes, 0, false, is_case(name, "copy-map-exact-asan-allocation"));
        free(expected); free(map);
    } else if (!strncmp(name, "copy-", 5)) {
        uint8_t source[32]; for (unsigned i = 0; i < sizeof(source); i++) source[i] = 0x80 + i;
        size_t bytes = 16, padding = 0; const void *payload = source;
        bool unaligned = false, exact = false;
        if (is_case(name, "copy-unaligned-source")) payload = source + 1;
        else if (is_case(name, "copy-unaligned-destination")) unaligned = true;
        else if (is_case(name, "copy-short-preserves-padding-and-metadata")) bytes = 3, padding = 13;
        else if (is_case(name, "copy-zero-preserves-payload-and-metadata")) bytes = 0, padding = 16;
        else if (is_case(name, "copy-header-only-zero-bytes")) bytes = 0, exact = true;
        else { assert(is_case(name, "copy-nominal-four-byte-direct")); bytes = 4; }
        packet_copy(payload, payload, bytes, padding, unaligned, exact);
    } else if (!strncmp(name, "reject-", 7)) {
        uint8_t *storage = malloc(52), expected[52], payload[32] = {0};
        assert(storage); memset(storage, 0xa5, 52);
        struct hfi_cmd_ipebps_async *cmd = (void *)storage, *argument = cmd;
        cmd->size = 52;
        const void *source = payload; size_t allocated = 52, bytes = 16;
        if (is_case(name, "reject-null-command")) argument = NULL;
        else if (is_case(name, "reject-null-payload")) source = NULL;
        else if (is_case(name, "reject-null-payload-even-zero-bytes")) source = NULL, bytes = 0;
        else if (is_case(name, "reject-allocation-zero")) allocated = 0;
        else if (is_case(name, "reject-allocation-below-header")) allocated = 35;
        else if (is_case(name, "reject-tiny-object-before-reading-size")) {
            uint8_t *tiny = malloc(1); assert(tiny); *tiny = 0x5a;
            assert(cam_icp_copy_direct_payload((void *)tiny, 1, payload, 0) == -EINVAL);
            assert(*tiny == 0x5a); free(tiny); free(storage); return;
        } else if (is_case(name, "reject-size-less-than-allocation")) cmd->size = 51;
        else if (is_case(name, "reject-size-greater-than-allocation")) cmd->size = 53;
        else if (is_case(name, "reject-zero-declared-size")) cmd->size = 0;
        else if (is_case(name, "reject-header-only-nonzero-payload")) allocated = cmd->size = 36, bytes = 1;
        else if (is_case(name, "reject-nominal-direct-overrun")) allocated = cmd->size = 40, bytes = 8;
        else if (is_case(name, "reject-one-byte-over-capacity")) bytes = 17;
        else if (is_case(name, "reject-size-max-payload-bytes")) bytes = SIZE_MAX;
        else if (is_case(name, "reject-size-max-allocation")) allocated = SIZE_MAX;
        else { assert(is_case(name, "reject-u32-max-size-small-allocation")); cmd->size = UINT32_MAX; }
        memcpy(expected, storage, sizeof(expected));
        assert(cam_icp_copy_direct_payload(argument, allocated, source, bytes) == -EINVAL);
        assert(!memcmp(storage, expected, sizeof(expected)) && !fortify_warnings && !fortify_panics);
        free(storage);
    } else if (is_case(name, "fortify-field-spanning-write-still-warns")) {
        struct { uint32_t before; uint8_t field[4]; uint32_t after; } object = { .before = 0x12345678 };
        uint8_t source[8] = {1,2,3,4,5,6,7,8}; volatile size_t wanted = sizeof(source);
        memcpy(object.field, source, wanted);
        assert(object.before == 0x12345678 && !memcmp(object.field, source, sizeof(source)));
        assert(fortify_warnings == 1 && !fortify_panics);
    } else {
        bool source_overflow = is_case(name, "fortify-enclosing-read-overflow-still-panics");
        assert(source_overflow || is_case(name, "fortify-enclosing-write-overflow-still-panics"));
        expected_fortify_panic = true;
        if (!setjmp(fortify_target)) {
            volatile size_t wanted = 8;
            fortify_memcpy_chk(wanted, source_overflow ? SIZE_MAX : 4,
                              source_overflow ? 4 : SIZE_MAX, SIZE_MAX, SIZE_MAX, "memcpy");
            assert(!"production fortify guard did not panic");
        }
        expected_fortify_panic = false;
        assert(fortify_panics == 1 && !fortify_warnings);
    }
}
int main(int argc, char **argv)
{ assert(argc == 2); run_packet(argv[1]); puts("ok"); return 0; }
'''

PACKET_NAMES = (
    "layout-async-union-preserves-original", "layout-map-flexible-preserves-original-rows",
    "layout-abort-destroy-exact-packet-sizes", "copy-abort-one-request-full-u64",
    "copy-abort-all-requests-zero", "copy-abort-exact-asan-allocation",
    "copy-destroy-full-u64", "copy-destroy-exact-asan-allocation", "copy-map-one-row",
    "copy-map-four-rows", "copy-map-seventeen-rows", "copy-map-exact-asan-allocation",
    "copy-unaligned-source", "copy-unaligned-destination", "copy-nominal-four-byte-direct",
    "copy-short-preserves-padding-and-metadata", "copy-zero-preserves-payload-and-metadata",
    "copy-header-only-zero-bytes", "reject-null-command", "reject-null-payload",
    "reject-null-payload-even-zero-bytes", "reject-allocation-zero", "reject-allocation-below-header",
    "reject-tiny-object-before-reading-size", "reject-size-less-than-allocation",
    "reject-size-greater-than-allocation", "reject-zero-declared-size",
    "reject-header-only-nonzero-payload", "reject-nominal-direct-overrun",
    "reject-one-byte-over-capacity", "reject-size-max-payload-bytes", "reject-size-max-allocation",
    "reject-u32-max-size-small-allocation", "fortify-field-spanning-write-still-warns",
    "fortify-enclosing-read-overflow-still-panics", "fortify-enclosing-write-overflow-still-panics",
)

TRACKED_BOUNDARIES = r'''
static struct { void *pointer; size_t size; bool live; } allocations[128];
static unsigned allocation_calls, allocation_successes, allocation_frees, allocation_live;
static int allocation_fail_call = -1;
static void *kzalloc(size_t size, int flags)
{
    assert(flags == GFP_KERNEL && size && allocation_successes < ARRAY_SIZE(allocations));
    unsigned call = allocation_calls++;
    if ((int)call == allocation_fail_call) return NULL;
    void *pointer = calloc(1, size); assert(pointer);
    allocations[allocation_successes].pointer = pointer;
    allocations[allocation_successes].size = size;
    allocations[allocation_successes++].live = true; allocation_live++;
    return pointer;
}
static void kfree(void *pointer)
{
    if (!pointer) return;
    for (unsigned i = allocation_successes; i; i--) {
        if (allocations[i - 1].pointer == pointer && allocations[i - 1].live) {
            allocations[i - 1].live = false; allocation_live--; allocation_frees++;
            free(pointer); return;
        }
    }
    assert(!"production freed an unowned or already freed allocation");
}
static uint8_t written[4096];
static uint32_t written_size;
static size_t writer_capacity;
static unsigned writer_calls;
static int writer_error;
static bool writer_heap_packet;
static int hfi_write_cmd(void *packet)
{
    assert(packet); uint32_t size;
    memcpy(&size, packet, sizeof(size));
    assert(size >= 8 && size <= sizeof(written));
    writer_calls++; written_size = size; writer_heap_packet = false; writer_capacity = 0;
    for (unsigned i = 0; i < allocation_successes; i++) {
        if (allocations[i].pointer == packet && allocations[i].live) {
            writer_heap_packet = true; writer_capacity = allocations[i].size;
            assert(writer_capacity == size); break;
        }
    }
    memcpy(written, packet, size);
    return writer_error;
}
static void finish_allocations(void)
{
    assert(!allocation_live && allocation_successes == allocation_frees);
    assert(!fortify_warnings && !fortify_panics);
}
'''

COMMAND_CASES = r'''
_Static_assert(sizeof(struct hfi_cmd_prop) == 12, "true flexible property header");
_Static_assert(offsetof(struct hfi_cmd_prop, prop_data) == 12, "property data offset");
_Static_assert(sizeof(struct original_hfi_cmd_prop) == 16, "original property id occupies one word");
_Static_assert(offsetof(struct original_hfi_cmd_prop, prop_data) == 12, "property wire id offset unchanged");
_Static_assert(sizeof(struct hfi_cmd_ubwc_cfg) == 8, "UBWC payload");
_Static_assert(sizeof(struct hfi_cmd_ubwc_cfg_ext) == 16, "extended UBWC payload");
_Static_assert(sizeof(struct hfi_ipe_bps_pc) == 8 && sizeof(struct hfi_debug) == 8, "PC and debug payloads");
static struct hfi_info fixture_hfi;
static uint32_t ubwc[2] = {0xa1b2c3d4, 0x10203040};
static uint32_t bps[2] = {0x55aa33cc, 0xf0e1d2c3};
static bool pc_enable = true;
static uint32_t pc_core = 0x6543210f, debug_level = HFI_DEBUG_MSG_LOW | HFI_DEBUG_MSG_PERF;
static uint64_t debug_mode = HFI_DEBUG_MODE_QDSS;
static uint32_t dump_level = HFI_FW_DUMP_ON_FAILURE;
static int32_t frequency = 600000000;
static int invoke_property(const char *kind)
{
    if (is_case(kind, "ubwc")) return hfi_cmd_ubwc_config(ubwc);
    if (is_case(kind, "ubwc-ext")) return hfi_cmd_ubwc_config_ext(ubwc, bps);
    if (is_case(kind, "pc")) return hfi_enable_ipe_bps_pc(pc_enable, pc_core);
    if (is_case(kind, "debug")) return hfi_set_debug_level(debug_mode, debug_level);
    if (is_case(kind, "dump")) return hfi_set_fw_dump_level(dump_level);
    assert(is_case(kind, "freq")); return hfi_send_freq_info(frequency);
}
static void expect_property(const char *kind)
{
    uint8_t expected[32] = {0}; uint32_t size = 24, id, values[4] = {0}; unsigned count = 2;
    if (is_case(kind, "ubwc")) id = HFI_PROP_SYS_UBWC_CFG, values[0] = ubwc[0], values[1] = ubwc[1];
    else if (is_case(kind, "ubwc-ext")) {
        id = HFI_PROPERTY_SYS_UBWC_CONFIG_EX; size = 32; count = 4;
        values[0] = bps[0]; values[1] = bps[1]; values[2] = ubwc[0]; values[3] = ubwc[1];
    } else if (is_case(kind, "pc")) id = HFI_PROP_SYS_IPEBPS_PC, values[0] = pc_enable, values[1] = pc_core;
    else if (is_case(kind, "debug")) id = HFI_PROP_SYS_DEBUG_CFG, values[0] = debug_level, values[1] = debug_mode;
    else if (is_case(kind, "dump")) id = HFI_PROP_SYS_FW_DUMP_CFG, values[0] = dump_level, size = 20, count = 1;
    else { assert(is_case(kind, "freq")); id = HFI_PROPERTY_SYS_ICP_HW_FREQUENCY; values[0] = frequency; size = 20; count = 1; }
    put32(expected, size); put32(expected + 4, HFI_CMD_SYS_SET_PROPERTY); put32(expected + 8, 1);
    put32(expected + 12, id);
    for (unsigned i = 0; i < count; i++) put32(expected + 16 + i * 4, values[i]);
    assert(writer_calls == 1 && writer_heap_packet && writer_capacity == size && written_size == size);
    assert(!memcmp(written, expected, size));
}
static void run_property(const char *name)
{
    fixture_hfi.dbg_lvl = HFI_DEBUG_MSG_PERF; g_hfi = &fixture_hfi;
    if (is_case(name, "prop-ubwc-null-input")) {
        assert(hfi_cmd_ubwc_config(NULL) == -EINVAL);
    } else if (is_case(name, "prop-ubwc-ext-null-ipe")) {
        assert(hfi_cmd_ubwc_config_ext(NULL, bps) == -EINVAL);
    } else if (is_case(name, "prop-ubwc-ext-null-bps")) {
        assert(hfi_cmd_ubwc_config_ext(ubwc, NULL) == -EINVAL);
    } else if (is_case(name, "prop-debug-invalid-level")) {
        assert(hfi_set_debug_level(HFI_DEBUG_MODE_QUEUE, UINT32_MAX) == -EINVAL);
        assert(fixture_hfi.dbg_lvl == HFI_DEBUG_MSG_PERF);
    } else if (is_case(name, "prop-freq-missing-interface")) {
        g_hfi = NULL; assert(hfi_send_freq_info(frequency) == -ENODEV);
    } else if (is_case(name, "prop-freq-performance-disabled")) {
        fixture_hfi.dbg_lvl = HFI_DEBUG_MSG_LOW; assert(hfi_send_freq_info(frequency) == -EINVAL);
    } else {
        const char *kinds[] = {"ubwc-ext", "ubwc", "pc", "debug", "dump", "freq"};
        const char *kind = NULL, *variant = NULL;
        for (unsigned i = 0; i < ARRAY_SIZE(kinds); i++) {
            size_t length = strlen(kinds[i]);
            if (!strncmp(name + 5, kinds[i], length) && name[5 + length] == '-') {
                kind = kinds[i]; variant = name + 6 + length; break;
            }
        }
        assert(kind && variant); int expected = 0;
        if (is_case(variant, "writer-eio")) writer_error = expected = -EIO;
        else if (is_case(variant, "writer-timeout")) writer_error = expected = -ETIMEDOUT;
        else if (is_case(variant, "writer-enodev")) writer_error = expected = -ENODEV;
        else if (is_case(variant, "alloc-fail")) allocation_fail_call = 0, expected = -ENOMEM;
        else if (is_case(variant, "disable")) pc_enable = false;
        else if (is_case(variant, "zero-level")) debug_level = 0;
        else if (is_case(variant, "mode-low32-preserved")) debug_mode = UINT64_C(0xaabbccdd00000002);
        else if (is_case(variant, "missing-interface-writer-enodev")) g_hfi = NULL, writer_error = expected = -ENODEV;
        else if (is_case(variant, "always")) dump_level = HFI_FW_DUMP_ALWAYS;
        else if (is_case(variant, "disabled")) dump_level = HFI_FW_DUMP_DISABLED;
        else assert(is_case(variant, "ok"));
        uint32_t ubwc_before[2], bps_before[2];
        memcpy(ubwc_before, ubwc, sizeof(ubwc)); memcpy(bps_before, bps, sizeof(bps));
        assert(invoke_property(kind) == expected);
        assert(!memcmp(ubwc_before, ubwc, sizeof(ubwc)) && !memcmp(bps_before, bps, sizeof(bps)));
        if (allocation_fail_call >= 0) assert(allocation_calls == 1 && !writer_calls && !allocation_successes);
        else { expect_property(kind); assert(allocation_calls == 1 && allocation_frees == 1); }
        if (is_case(kind, "debug") && g_hfi) assert(g_hfi->dbg_lvl == debug_level);
        return;
    }
    assert(!allocation_calls && !writer_calls);
}
static void run_system(const char *name)
{
    uint64_t data = UINT64_C(0xfedcba9876543210); uint32_t type, size = 8;
    const char *kinds[] = {"pc-prep", "debug-prop", "create-handle", "init", "ping", "reset"};
    const char *kind = NULL, *variant = NULL;
    for (unsigned i = 0; i < ARRAY_SIZE(kinds); i++) {
        size_t length = strlen(kinds[i]);
        if (!strncmp(name + 7, kinds[i], length) && name[7 + length] == '-') {
            kind = kinds[i]; variant = name + 8 + length; break;
        }
    }
    if (!kind) {
        if (is_case(name, "system-get-property-unsupported")) type = HFI_CMD_SYS_GET_PROPERTY;
        else if (is_case(name, "system-indirect-unsupported")) type = HFI_CMD_IPEBPS_ASYNC_COMMAND_INDIRECT;
        else if (is_case(name, "system-unknown-command-unsupported")) type = UINT32_MAX;
        else { assert(is_case(name, "system-other-property-unsupported")); type = HFI_CMD_SYS_SET_PROPERTY; }
        assert(hfi_send_system_cmd(type, data, UINT32_MAX) == -EOPNOTSUPP);
        assert(!writer_calls && !allocation_calls); return;
    }
    if (is_case(kind, "init")) type = HFI_CMD_SYS_INIT;
    else if (is_case(kind, "pc-prep")) type = HFI_CMD_SYS_PC_PREP;
    else if (is_case(kind, "debug-prop")) type = HFI_CMD_SYS_SET_PROPERTY, size = 16, data = HFI_PROP_SYS_DEBUG_CFG;
    else if (is_case(kind, "ping")) type = HFI_CMD_SYS_PING, size = 16;
    else if (is_case(kind, "reset")) type = HFI_CMD_SYS_RESET, size = 16;
    else { assert(is_case(kind, "create-handle")); type = HFI_CMD_IPEBPS_CREATE_HANDLE; size = 28; data = HFI_IPEBPS_HANDLE_TYPE_IPE_RT; }
    if (is_case(variant, "writer-eio")) writer_error = -EIO;
    else if (is_case(variant, "writer-timeout")) writer_error = -ETIMEDOUT;
    else if (is_case(variant, "writer-enodev")) writer_error = -ENODEV;
    else assert(is_case(variant, "ok"));
    assert(hfi_send_system_cmd(type, data, UINT32_MAX) == writer_error);
    uint8_t expected[28] = {0}; put32(expected, size); put32(expected + 4, type);
    if (is_case(kind, "debug-prop")) put32(expected + 8, 1), put32(expected + 12, HFI_PROP_SYS_DEBUG_CFG);
    else if (is_case(kind, "ping") || is_case(kind, "reset")) put64(expected + 8, data);
    else if (is_case(kind, "create-handle")) put32(expected + 8, (uint32_t)data);
    assert(writer_calls == 1 && !writer_heap_packet && written_size == size && !allocation_calls);
    assert(!memcmp(written, expected, size));
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strncmp(argv[1], "prop-", 5)) run_property(argv[1]);
    else run_system(argv[1]);
    finish_allocations(); puts("ok"); return 0;
}
'''

COMMAND_NAMES = (
    *(f"prop-{kind}-{variant}" for kind in ("ubwc", "ubwc-ext", "pc", "debug", "dump", "freq")
      for variant in ("ok", "writer-eio", "writer-timeout", "writer-enodev", "alloc-fail")),
    "prop-ubwc-null-input", "prop-ubwc-ext-null-ipe", "prop-ubwc-ext-null-bps",
    "prop-pc-disable", "prop-debug-invalid-level", "prop-debug-zero-level",
    "prop-debug-mode-low32-preserved", "prop-debug-missing-interface-writer-enodev",
    "prop-dump-always", "prop-dump-disabled", "prop-freq-missing-interface",
    "prop-freq-performance-disabled",
    *(f"system-{kind}-{variant}" for kind in ("init", "pc-prep", "debug-prop", "ping", "reset", "create-handle")
      for variant in ("ok", "writer-eio", "writer-timeout", "writer-enodev")),
    "system-get-property-unsupported", "system-indirect-unsupported",
    "system-unknown-command-unsupported", "system-other-property-unsupported",
)

ICP_BOUNDARIES = r'''
/* Reduced NON-WIRE context/manager shells; not kernel structure-layout claims. */
struct completion { unsigned reinitializations; };
struct cam_icp_hw_ctx_data {
    uint32_t fw_handle, ctx_id;
    struct cam_icp_acquire_dev_info *icp_dev_acquire_info;
    struct completion wait_complete;
    struct ipe_bps_destroy temp_payload;
    bool abort_timed_out;
};
static struct { int iommu_hdl; } icp_hw_mgr = { .iommu_hdl = 77 };
static unsigned io_lookups, completion_waits, debug_dumps;
static int io_fail_call = -1;
static bool dump_skip;
static struct cam_icp_hw_ctx_data context;
static int cam_mem_get_io_buf(int32_t handle, int iommu, dma_addr_t *iova, size_t *length, void *unused)
{
    assert(iommu == 77 && !unused && handle >= 100 && handle < 117);
    unsigned call = io_lookups++;
    if ((int)call == io_fail_call) return -EACCES;
    *iova = 0x10002000 + (uint32_t)(handle - 100) * 0x102030;
    *length = 0x12340 + (uint32_t)(handle - 100) * 0x234;
    return 0;
}
static void reinit_completion(struct completion *completion)
{ assert(completion == &context.wait_complete); completion->reinitializations++; }
static unsigned long msecs_to_jiffies(unsigned long milliseconds) { return milliseconds; }
static unsigned long cam_common_wait_for_completion_timeout(struct completion *completion, unsigned long timeout)
{
    assert(completion == &context.wait_complete && completion->reinitializations == 1);
    assert(writer_calls == 1 && !writer_error && (timeout == 5000 || timeout == 1000));
    completion_waits++;
    return 0; /* No firmware response is invented, even after a modeled accepted write. */
}
static void cam_icp_dump_debug_info(bool skip)
{ debug_dumps++; dump_skip = skip; }
'''

ICP_CASES = r'''
static void expect_async_header(uint8_t *expected, uint32_t size, uint32_t opcode)
{
    put32(expected, size); put32(expected + 4, HFI_CMD_IPEBPS_ASYNC_COMMAND_DIRECT);
    put32(expected + 8, opcode); put64(expected + 12, (uintptr_t)&context);
    put64(expected + 20, 0); put32(expected + 28, 1); put32(expected + 32, context.fw_handle);
}
static void run_stream(const char *name)
{
    size_t count = is_case(name, "stream-seventeen-rows-no-response") ? 17 :
                   (strstr(name, "multiple") || strstr(name, "last")) ? 4 : 1;
    size_t bytes = 8 + count * sizeof(struct cam_cmd_mem_region_info);
    bool padded = is_case(name, "stream-multiple-rows-padding-untouched");
    if (padded) bytes += 7;
    uint8_t *storage = calloc(1, bytes), *before = malloc(bytes); assert(storage && before);
    struct cam_cmd_mem_regions *regions = (void *)storage;
    regions->version = 0x10203040; regions->num_regions = count;
    struct cam_cmd_mem_region_info *rows = (void *)(storage + 8);
    for (size_t i = 0; i < count; i++) {
        rows[i].mem_handle = 100 + i; rows[i].offset = 0x31 + i * 0x234;
        rows[i].size = 0x4567 + i * 0x89; rows[i].flags = 0xdead0000 + i;
    }
    if (padded) memset(storage + bytes - 7, 0xa5, 7);
    struct cam_icp_hw_ctx_data *ctx = &context;
    struct cam_cmd_mem_regions *argument = regions;
    size_t supplied = bytes; bool map = !strstr(name, "unmap"); int expected = -ETIMEDOUT;
    bool invalid = false;
    if (is_case(name, "stream-null-context")) ctx = NULL, invalid = true;
    else if (is_case(name, "stream-null-regions")) argument = NULL, invalid = true;
    else if (is_case(name, "stream-zero-region-count")) regions->num_regions = 0, invalid = true;
    else if (is_case(name, "stream-short-header")) supplied = 7, invalid = true;
    else if (is_case(name, "stream-header-without-row")) supplied = 8, invalid = true;
    else if (is_case(name, "stream-row-one-byte-short")) supplied = bytes - 1, invalid = true;
    else if (is_case(name, "stream-count-exceeds-caller-bytes")) regions->num_regions = 2, invalid = true;
    else if (is_case(name, "stream-u32-max-count-small-buffer")) regions->num_regions = UINT32_MAX, invalid = true;
    else if (is_case(name, "stream-tiny-object-before-reading-count")) {
        uint8_t *tiny = malloc(1); assert(tiny); *tiny = 0x5a;
        assert(cam_icp_process_stream_settings(&context, (void *)tiny, true, 1) == -EINVAL);
        assert(*tiny == 0x5a && !allocation_calls && !io_lookups && !writer_calls);
        free(tiny); free(before); free(storage); return;
    } else if (is_case(name, "stream-map-allocation-fails")) allocation_fail_call = 0, expected = -ENOMEM;
    else if (is_case(name, "stream-packet-allocation-fails")) allocation_fail_call = 1, expected = -ENOMEM;
    else if (is_case(name, "stream-first-iova-lookup-fails")) io_fail_call = 0, expected = -EINVAL;
    else if (is_case(name, "stream-multiple-last-iova-lookup-fails")) io_fail_call = 3, expected = -EINVAL;
    else if (is_case(name, "stream-multiple-writer-eio")) writer_error = expected = -EIO;
    else if (is_case(name, "stream-multiple-writer-timeout")) writer_error = expected = -ETIMEDOUT;
    else assert(is_case(name, "stream-one-row-no-response") || is_case(name, "stream-multiple-rows-no-response") ||
                is_case(name, "stream-unmap-multiple-rows-no-response") || padded || count == 17);
    if (invalid) expected = -EINVAL;
    memcpy(before, storage, bytes);
    assert(cam_icp_process_stream_settings(ctx, argument, map, supplied) == expected);
    assert(!memcmp(before, storage, bytes));
    if (invalid) assert(!allocation_calls && !io_lookups && !writer_calls && !completion_waits);
    else if (allocation_fail_call == 0) assert(allocation_calls == 1 && !io_lookups && !writer_calls);
    else if (io_fail_call >= 0) assert(io_lookups == (unsigned)io_fail_call + 1 && !writer_calls && allocation_frees == 1);
    else if (allocation_fail_call == 1) assert(io_lookups == count && allocation_calls == 2 && allocation_frees == 1 && !writer_calls);
    else {
        uint32_t size = 48 + count * 8; uint8_t expected_packet[184] = {0};
        assert(size <= sizeof(expected_packet));
        expect_async_header(expected_packet, size, map ? HFI_IPEBPS_CMD_OPCODE_MEM_MAP : HFI_IPEBPS_CMD_OPCODE_MEM_UNMAP);
        put64(expected_packet + 36, 0); put32(expected_packet + 44, count);
        for (size_t i = 0; i < count; i++) {
            put32(expected_packet + 48 + i * 8, 0x10002000 + i * 0x102030 + rows[i].offset);
            /* Actual serializer uses mapped buffer length, not rows[i].size. */
            put32(expected_packet + 52 + i * 8, 0x12340 + i * 0x234);
        }
        assert(writer_calls == 1 && writer_heap_packet && writer_capacity == size && written_size == size);
        assert(!memcmp(written, expected_packet, size) && allocation_successes == 2 && allocation_frees == 2);
        assert(io_lookups == count && context.wait_complete.reinitializations == 1);
        assert(completion_waits == (writer_error ? 0U : 1U));
        assert(debug_dumps == (writer_error ? 0U : 1U) && !dump_skip);
    }
    free(before); free(storage);
}
static void run_abort_destroy(const char *name)
{
    struct cam_icp_acquire_dev_info acquire = { .dev_type = strstr(name, "bps") ? CAM_ICP_RES_TYPE_BPS : CAM_ICP_RES_TYPE_IPE_RT };
    context.icp_dev_acquire_info = &acquire;
    bool destroy = !strncmp(name, "destroy-", 8);
    int expected = destroy ? -ETIMEDOUT : 0;
    if (strstr(name, "writer-eio")) writer_error = expected = -EIO;
    else if (strstr(name, "writer-timeout")) writer_error = expected = -ETIMEDOUT;
    else if (strstr(name, "alloc-fail")) allocation_fail_call = 0, expected = -ENOMEM;
    uint32_t size = destroy ? 44 : 52, opcode;
    uint8_t expected_packet[52] = {0};
    if (destroy) {
        context.temp_payload.userdata = UINT64_C(0xfedcba9876543210);
        context.abort_timed_out = strstr(name, "prior-abort-timeout") != NULL;
        assert(cam_icp_mgr_destroy_handle(&context) == expected);
        opcode = acquire.dev_type == CAM_ICP_RES_TYPE_BPS ? HFI_IPEBPS_CMD_OPCODE_BPS_DESTROY : HFI_IPEBPS_CMD_OPCODE_IPE_DESTROY;
        put64(expected_packet + 36, context.temp_payload.userdata);
    } else {
        struct hfi_cmd_work_data task = { .data = &context, .request_id = strstr(name, "all") ? 0 : 0x12345678 };
        if (is_case(name, "abort-null-private") || is_case(name, "abort-null-task")) {
            assert(cam_icp_mgr_abort_handle_wq(is_case(name, "abort-null-private") ? NULL : &context,
                                            is_case(name, "abort-null-task") ? NULL : &task) == -EINVAL);
            assert(!allocation_calls && !writer_calls); return;
        }
        assert(cam_icp_mgr_abort_handle_wq(&context, &task) == expected);
        opcode = acquire.dev_type == CAM_ICP_RES_TYPE_BPS ? HFI_IPEBPS_CMD_OPCODE_BPS_ABORT : HFI_IPEBPS_CMD_OPCODE_IPE_ABORT;
        put32(expected_packet + 36, task.request_id ? 1 : 0); put32(expected_packet + 40, task.request_id);
        put64(expected_packet + 44, 0);
    }
    assert(allocation_calls == 1);
    if (allocation_fail_call >= 0) assert(!writer_calls && !allocation_successes && !completion_waits);
    else {
        expect_async_header(expected_packet, size, opcode);
        assert(writer_calls == 1 && writer_heap_packet && writer_capacity == size && written_size == size);
        assert(!memcmp(written, expected_packet, size) && allocation_frees == 1);
        assert(completion_waits == (destroy && !writer_error ? 1U : 0U));
        assert(debug_dumps == completion_waits);
        if (debug_dumps) assert(dump_skip == context.abort_timed_out);
    }
}
int main(int argc, char **argv)
{
    assert(argc == 2); context.fw_handle = 0x87654321; context.ctx_id = 19;
    if (!strncmp(argv[1], "stream-", 7)) run_stream(argv[1]);
    else run_abort_destroy(argv[1]);
    finish_allocations(); puts("ok"); return 0;
}
'''

ICP_NAMES = (
    "stream-one-row-no-response", "stream-multiple-rows-no-response", "stream-seventeen-rows-no-response",
    "stream-unmap-multiple-rows-no-response", "stream-multiple-rows-padding-untouched",
    "stream-null-context", "stream-null-regions", "stream-zero-region-count", "stream-short-header",
    "stream-header-without-row", "stream-row-one-byte-short", "stream-count-exceeds-caller-bytes",
    "stream-u32-max-count-small-buffer", "stream-tiny-object-before-reading-count",
    "stream-map-allocation-fails", "stream-packet-allocation-fails", "stream-first-iova-lookup-fails",
    "stream-multiple-last-iova-lookup-fails", "stream-multiple-writer-eio", "stream-multiple-writer-timeout",
    "abort-bps-request", "abort-ipe-request", "abort-bps-all", "abort-ipe-all",
    "abort-writer-eio", "abort-writer-timeout", "abort-alloc-fail", "abort-null-private", "abort-null-task",
    "destroy-bps-no-response", "destroy-ipe-no-response", "destroy-prior-abort-timeout-no-response",
    "destroy-writer-eio", "destroy-writer-timeout", "destroy-alloc-fail",
)

WRITER_BOUNDARIES = r'''
static struct mutex hfi_cmd_q_mutex;
static unsigned locks, unlocks, barriers, interrupts;
static char events[32]; static unsigned event_count;
static uint32_t queue[64], expected_queue[64], packet[80];
static struct hfi_qtbl table, expected_table;
static struct hfi_info interface;
static uint32_t original_write_index, expected_write_index;
static int interrupt_cookie;
static void event(char value) { assert(event_count + 1 < sizeof(events)); events[event_count++] = value; }
static void mutex_lock(struct mutex *lock)
{ assert(lock == &hfi_cmd_q_mutex && !lock->held); lock->held = true; locks++; event('L'); }
static void mutex_unlock(struct mutex *lock)
{ assert(lock == &hfi_cmd_q_mutex && lock->held); lock->held = false; unlocks++; event('U'); }
static void wmb(void)
{
    assert(hfi_cmd_q_mutex.held && !memcmp(queue, expected_queue, sizeof(queue)));
    assert(table.q_hdr[Q_CMD].qhdr_write_idx == (barriers ? expected_write_index : original_write_index));
    barriers++; event('B');
}
static void host_irq_raise(void *private)
{
    assert(private == &interrupt_cookie && hfi_cmd_q_mutex.held && barriers == 2);
    assert(table.q_hdr[Q_CMD].qhdr_write_idx == expected_write_index);
    assert(!memcmp(queue, expected_queue, sizeof(queue)));
    interrupts++; event('I');
}
'''

WRITER_CASES = r'''
int main(int argc, char **argv)
{
    assert(argc == 2); const char *name = argv[1];
    memset(queue, 0xa5, sizeof(queue)); memset(&table, 0x5a, sizeof(table));
    for (unsigned i = 0; i < ARRAY_SIZE(packet); i++) packet[i] = 0x10203040 + i * 0x10203;
    packet[0] = 24;
    /* Seeded RAM-only state. cam_hfi_init/resume and firmware responses DO NOT run. */
    interface.hfi_state = HFI_READY; interface.cmd_q_state = true;
    interface.map.qtbl.kva = (uintptr_t)&table; interface.map.qtbl.len = sizeof(table);
    interface.map.cmd_q.kva = (uintptr_t)queue; interface.map.cmd_q.len = sizeof(queue);
    interface.ops.irq_raise = host_irq_raise; interface.priv = &interrupt_cookie; g_hfi = &interface;
    struct hfi_q_hdr *q = &table.q_hdr[Q_CMD];
    q->qhdr_q_size = ARRAY_SIZE(queue); q->qhdr_write_idx = 4; q->qhdr_read_idx = 20;
    void *argument = packet; int expected = 0; bool success = true;
    if (is_case(name, "writer-null-command")) argument = NULL, expected = -EINVAL;
    else if (is_case(name, "writer-interface-absent")) g_hfi = NULL, expected = -ENODEV;
    else if (is_case(name, "writer-deinitialized-state")) interface.hfi_state = HFI_DEINIT, expected = -ENODEV;
    else if (is_case(name, "writer-not-ready-state")) interface.hfi_state = HFI_INIT, expected = -ENODEV;
    else if (is_case(name, "writer-command-queue-disabled")) interface.cmd_q_state = false, expected = -ENODEV;
    else if (is_case(name, "writer-zero-declared-size")) packet[0] = 0, expected = -EINVAL;
    else if (is_case(name, "writer-size-below-one-word")) packet[0] = 3, expected = -EINVAL;
    else if (is_case(name, "writer-queue-full-eio")) q->qhdr_read_idx = 5, expected = -EIO;
    else if (is_case(name, "writer-exact-free-space-eio")) q->qhdr_read_idx = 10, expected = -EIO;
    else if (is_case(name, "writer-packet-larger-than-queue-eio")) packet[0] = 260, expected = -EIO;
    else if (is_case(name, "writer-wrap-preserves-all-other-bytes")) q->qhdr_write_idx = 61, q->qhdr_read_idx = 32;
    else if (is_case(name, "writer-exact-end-wraps-index-to-zero")) q->qhdr_write_idx = 58, q->qhdr_read_idx = 32;
    else if (is_case(name, "writer-leaves-one-free-word")) q->qhdr_read_idx = 11;
    else if (is_case(name, "writer-absent-interrupt-callback")) interface.ops.irq_raise = NULL;
    else assert(is_case(name, "writer-contiguous-full-packet"));
    if (expected) success = false;
    uint32_t before_packet[80]; memcpy(before_packet, packet, sizeof(packet));
    memcpy(expected_queue, queue, sizeof(queue)); expected_table = table;
    original_write_index = q->qhdr_write_idx;
    expected_write_index = original_write_index;
    if (success) {
        uint32_t words = packet[0] / 4;
        for (uint32_t i = 0; i < words; i++) expected_queue[(original_write_index + i) % 64] = packet[i];
        expected_write_index = (original_write_index + words) % 64;
        expected_table.q_hdr[Q_CMD].qhdr_write_idx = expected_write_index;
    }
    assert(hfi_write_cmd(argument) == expected);
    assert(!memcmp(packet, before_packet, sizeof(packet)) && !memcmp(queue, expected_queue, sizeof(queue)));
    assert(!memcmp(&table, &expected_table, sizeof(table)) && !hfi_cmd_q_mutex.held && locks == unlocks);
    assert(locks == (argument ? 1U : 0U));
    assert(barriers == (success ? 3U : 0U) && interrupts == (success && interface.ops.irq_raise ? 1U : 0U));
    assert(!strcmp(events, success ? (interface.ops.irq_raise ? "LBBIBU" : "LBBBU") : argument ? "LU" : ""));
    assert(!fortify_warnings && !fortify_panics); puts("ok"); return 0;
}
'''

WRITER_NAMES = (
    "writer-null-command", "writer-interface-absent", "writer-deinitialized-state", "writer-not-ready-state",
    "writer-command-queue-disabled", "writer-zero-declared-size", "writer-size-below-one-word",
    "writer-queue-full-eio", "writer-exact-free-space-eio", "writer-packet-larger-than-queue-eio",
    "writer-contiguous-full-packet", "writer-wrap-preserves-all-other-bytes",
    "writer-exact-end-wraps-index-to-zero", "writer-leaves-one-free-word", "writer-absent-interrupt-callback",
)

CPAS_DECLARATIONS = (
    "enum cam_camnoc_irq_type {", "struct cam_camnoc_irq_slave_err_data {",
    "struct cam_camnoc_irq_ubwc_enc_data {", "struct cam_camnoc_irq_ubwc_dec_data {",
    "struct cam_camnoc_irq_ahb_timeout_data {", "struct cam_cpas_irq_data {",
)
CPAS_CASES = r'''
_Static_assert(offsetof(struct cam_cpas_irq_data, u.dec_err.decerr_status.value) ==
               offsetof(struct cam_cpas_irq_data, u.enc_err.encerr_status.value), "REAL union shares status bytes");
static void expect_status_log(unsigned index, bool rate, const char *format, uint32_t status)
{
    char expected[256]; snprintf(expected, sizeof(expected), format, status);
    assert(index < log_count && logs[index].rate_limited == rate && !strcmp(logs[index].message, expected));
}
static void invoke_event(enum cam_camnoc_irq_type type, uint32_t status)
{
    struct cam_cpas_irq_data irq, before; memset(&irq, 0xa5, sizeof(irq)); irq.irq_type = type;
    if (type == CAM_CAMNOC_IRQ_IPE_BPS_UBWC_DECODE_ERROR) irq.u.dec_err.decerr_status.value = status;
    else irq.u.enc_err.encerr_status.value = status;
    memcpy(&before, &irq, sizeof(irq)); unsigned first = log_count;
    bool decode = type == CAM_CAMNOC_IRQ_IPE_BPS_UBWC_DECODE_ERROR;
    bool encode = type == CAM_CAMNOC_IRQ_IPE_BPS_UBWC_ENCODE_ERROR;
    assert(cam_lx7_cpas_cb(0x76543210, &before, &irq) == (decode || encode));
    assert(!memcmp(&before, &irq, sizeof(irq)));
    if (decode) {
        expect_status_log(first, true, "IPE/BPS UBWC decode error status=0x%08x", status);
        if (ORIGINAL_CALLBACK) {
            /* Not two separate status values: original fallthrough reinterprets the SAME union bytes. */
            expect_status_log(first + 1, true, "IPE/BPS UBWC encode error status=0x%08x", status);
            expect_status_log(first + 2, false, "unhandled irq_type=%d", (uint32_t)type);
            assert(log_count == first + 3);
        } else assert(log_count == first + 1);
    } else if (encode) {
        expect_status_log(first, true, "IPE/BPS UBWC encode error status=0x%08x", status);
        if (ORIGINAL_CALLBACK) {
            expect_status_log(first + 1, false, "unhandled irq_type=%d", (uint32_t)type);
            assert(log_count == first + 2);
        } else assert(log_count == first + 1);
    } else {
        expect_status_log(first, false, "unhandled irq_type=%d", (uint32_t)type);
        assert(log_count == first + 1);
    }
}
int main(int argc, char **argv)
{
    assert(argc == 2); const char *name = argv[1];
    if (is_case(name, "cpas-null-event-no-log")) {
        assert(!cam_lx7_cpas_cb(0x12345678, NULL, NULL) && !log_count);
    } else if (is_case(name, "cpas-all-other-events-remain-unhandled")) {
        for (int type = CAM_CAMNOC_IRQ_SLAVE_ERROR; type <= CAM_CAMNOC_IRQ_AHB_TIMEOUT; type++) {
            if (type == CAM_CAMNOC_IRQ_IPE_BPS_UBWC_DECODE_ERROR || type == CAM_CAMNOC_IRQ_IPE_BPS_UBWC_ENCODE_ERROR) continue;
            invoke_event((enum cam_camnoc_irq_type)type, 0xfedcba98);
        }
        invoke_event((enum cam_camnoc_irq_type)0x1234, 0x87654321);
    } else if (is_case(name, "cpas-mixed-event-sequence")) {
        invoke_event(CAM_CAMNOC_IRQ_IPE_BPS_UBWC_DECODE_ERROR, 0x89abcdef);
        invoke_event(CAM_CAMNOC_IRQ_IPE_BPS_UBWC_ENCODE_ERROR, 0xfedcba98);
        invoke_event(CAM_CAMNOC_IRQ_AHB_TIMEOUT, 0xaabbccdd);
        unsigned before = log_count; assert(!cam_lx7_cpas_cb(0, NULL, NULL) && log_count == before);
    } else {
        bool decode = !strncmp(name, "cpas-decode-", 12);
        const char *value = name + 12;
        uint32_t status;
        if (is_case(value, "zero")) status = 0;
        else if (is_case(value, "bit0")) status = 1;
        else if (is_case(value, "bit1")) status = 2;
        else if (is_case(value, "bit2")) status = 4;
        else if (is_case(value, "bit3")) status = 8;
        else { assert(is_case(value, "full32")); status = 0xa1b2c3df; }
        invoke_event(decode ? CAM_CAMNOC_IRQ_IPE_BPS_UBWC_DECODE_ERROR : CAM_CAMNOC_IRQ_IPE_BPS_UBWC_ENCODE_ERROR, status);
    }
    puts("ok"); return 0;
}
'''

CPAS_NAMES = (
    "cpas-null-event-no-log", "cpas-all-other-events-remain-unhandled", "cpas-mixed-event-sequence",
    *(f"cpas-decode-{value}" for value in ("zero", "bit0", "bit1", "bit2", "bit3", "full32")),
    *(f"cpas-encode-{value}" for value in ("zero", "bit0", "bit1", "bit2", "full32")),
)

COMMON_LIMITATIONS = [
    "HOST ONLY: unchanged extracted C with NativeTest ASAN/UBSAN, not a complete kernel/module execution",
    "No ADB/device access, firmware image, firmware execution/response, sensor streaming, image output or hardware-ready assertion",
    "Compiler attributes/types and OS boundaries are host compatibility primitives; this is not the target ARM64 compiler/config/BTF build",
]


class CameraNativeTest(NativeTest):
    @classmethod
    def compile_fixture(cls, fixture, source, limitations, **details):
        _, hard_limit = resource.getrlimit(resource.RLIMIT_CORE)
        resource.setrlimit(resource.RLIMIT_CORE, (0, hard_limit))
        cls.fixture = fixture
        cls.entry = PROVENANCE[cls.__name__] = {
            "source_sha256": {str(path): hashlib.sha256(data).hexdigest() for path, data in fixture.raw.items()},
            "original_source_sha256_verified_against_inventory": fixture.original_hashes,
            "extracted_production": fixture.records,
            "production_function_sha256": {record["path"] + "::" + record["signature"]: record["sha256"]
                                           for record in fixture.records if record["kind"] == "function"},
            "production_function_bodies_rewritten": False, "production_declarations_rewritten": False,
            "compiled_fixture_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "sanitizers": ["address", "undefined"], "extra_compiler_flags": list(EXTRA_FLAGS),
            "compiler": os.environ.get("HOSTCC", "cc"), "hardware_executed": False,
            "firmware_response_simulated": False, "case_count": len(cls.case_names), "passed_cases": [],
            "limitations": COMMON_LIMITATIONS + limitations, **details,
        }
        compiler = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) + ["--version"],
                                  capture_output=True, text=True, timeout=10)
        cls.entry["compiler_version"] = compiler.stdout.splitlines()[0] if compiler.stdout else compiler.stderr.strip()
        cls.compile(source, "camera-firmware-packets-", extra_flags=EXTRA_FLAGS)
        cls.entry["compiled_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()
        cls.assert_source_snapshot("compilation")

    @classmethod
    def assert_source_snapshot(cls, phase):
        current = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in cls.fixture.raw}
        cls.entry["source_sha256_after_" + phase] = current
        drift = {path: {"compiled": digest, "current": current[path]}
                 for path, digest in cls.entry["source_sha256"].items() if current[path] != digest}
        cls.entry["fixture_source_compatible"] = not drift
        if drift:
            cls.entry["source_incompatibility"] = drift
            raise AssertionError("production/fixture source changed during " + phase + ": " + json.dumps(drift, ensure_ascii=False))

    @classmethod
    def tearDownClass(cls):
        cls.assert_source_snapshot("execution")

    def check(self, case):
        super().check(case)
        self.entry["passed_cases"].append(case)


class CameraDirectPayloadProductionTests(CameraNativeTest, unittest.TestCase):
    case_names = PACKET_NAMES

    @classmethod
    def setUpClass(cls):
        original = FROZEN / SESSION.relative_to(CAMERA)
        fixture = ProductionFixture((MANAGER, SESSION, SYSTEM, original,
                                     REVIEW / "before-camera-source-inventory.json", *GUARD_FILES))
        fixture.verify_original(original)
        source = HOST + memory_guards(fixture) + overflow_guards(fixture) + session_declarations(fixture)
        aliases = {"mem_map_region_data": "original_mem_map_region_data",
                   "hfi_cmd_ipe_bps_map": "original_hfi_cmd_ipe_bps_map",
                   "hfi_cmd_ipebps_async": "original_hfi_cmd_ipebps_async"}
        source += "\n" + "".join(f"#define {name} {alias}\n" for name, alias in aliases.items())
        for name, alias in aliases.items():
            source += fixture.declaration(original, "struct " + name + " {", compiled_symbol=alias)
        source += "\n" + "".join(f"#undef {name}\n" for name in aliases)
        source += WIRE_ASSERTIONS + fixture.function(MANAGER, "static int cam_icp_copy_direct_payload(")
        source += '\n#line 1 "camera_direct_payload_host_cases.c"\n' + PACKET_CASES
        cls.compile_fixture(fixture, source, [
            "Helper checks pointer, caller-supplied allocation, cmd->size and destination capacity; it is not a command/opcode or firmware protocol validator",
            "Source extent and truthful allocation arguments remain caller obligations; overlapping memcpy/source overreads are outside its contract",
            "Original map/async declarations receive ONLY preprocessor type-name aliases for layout comparison",
            "Production fortified memcpy guards are retained; deliberate field-span warning and panic witnesses do not execute an out-of-object memcpy",
        ], original_declaration_type_aliases=aliases, kernel_fortified_memcpy_executed=True)


class CameraHfiCommandProductionTests(CameraNativeTest, unittest.TestCase):
    case_names = COMMAND_NAMES

    @classmethod
    def setUpClass(cls):
        original = FROZEN / SYSTEM.relative_to(CAMERA)
        fixture = ProductionFixture((HFI, SESSION, SYSTEM, HFI_REG, HFI_INTF, original, FORTIFY,
                                     REVIEW / "before-camera-source-inventory.json"))
        fixture.verify_original(original)
        source = HOST + memory_guards(fixture) + hfi_declarations(fixture) + TRACKED_BOUNDARIES
        source += "\n#define hfi_cmd_prop original_hfi_cmd_prop\n"
        source += fixture.declaration(original, "struct hfi_cmd_prop {", compiled_symbol="original_hfi_cmd_prop")
        source += "\n#undef hfi_cmd_prop\n"
        source += fixture.prototype(HFI_INTF, "int hfi_send_system_cmd(")
        for signature in (
            "int hfi_cmd_ubwc_config(", "int hfi_cmd_ubwc_config_ext(", "int hfi_enable_ipe_bps_pc(",
            "int hfi_set_debug_level(", "int hfi_set_fw_dump_level(", "int hfi_send_freq_info(",
            "int hfi_send_system_cmd(",
        ):
            source += fixture.function(HFI, signature)
        source += '\n#line 1 "camera_hfi_command_host_cases.c"\n' + COMMAND_CASES
        cls.compile_fixture(fixture, source, [
            "hfi_write_cmd is a tracked packet-copy boundary in this fixture; 0/-EIO/-ETIMEDOUT/-ENODEV are injected return values, not observed firmware outcomes",
            "The real queue writer is exercised separately; accepted property/system writes do not imply successful firmware configuration",
            "kzalloc/kfree track exact allocation sizes, failures and ownership; wire bytes include every payload/header byte",
            "Debug mode's existing u64-to-u32 narrowing and debug-level update-before-write are recorded behavior, not firmware validation",
            "System debug-property packet remains the existing header-plus-id command, not an invented configuration response",
        ], property_wire_sizes={"ubwc": 24, "ubwc_ext": 32, "pc": 24, "debug": 24, "dump": 20, "frequency": 20},
            writer_boundary_injected=True, kernel_fortified_memcpy_executed=True)


class CameraIcpPacketCallerProductionTests(CameraNativeTest, unittest.TestCase):
    case_names = ICP_NAMES

    @classmethod
    def setUpClass(cls):
        definitions = CAMERA / "include/uapi/camera/media/cam_defs.h"
        icp_uapi = CAMERA / "include/uapi/camera/media/cam_icp.h"
        fixture = ProductionFixture((MANAGER, MANAGER_HEADER, SESSION, SYSTEM, definitions, icp_uapi, *GUARD_FILES))
        source = HOST + memory_guards(fixture) + overflow_guards(fixture) + session_declarations(fixture)
        source += WIRE_ASSERTIONS
        for signature in ("struct cam_cmd_mem_region_info {", "struct cam_cmd_mem_regions {"):
            source += fixture.declaration(definitions, signature)
        for signature in ("struct cam_icp_res_info {", "struct cam_icp_acquire_dev_info {"):
            source += fixture.declaration(icp_uapi, signature)
        source += fixture.macros(icp_uapi, r"CAM_ICP_RES_TYPE_.*")
        source += fixture.declaration(MANAGER_HEADER, "struct hfi_cmd_work_data {")
        source += TRACKED_BOUNDARIES + ICP_BOUNDARIES
        for signature in (
            "static int cam_icp_copy_direct_payload(", "static int cam_icp_process_stream_settings(",
            "static int cam_icp_mgr_abort_handle_wq(", "static int cam_icp_mgr_destroy_handle(",
        ):
            source += fixture.function(MANAGER, signature)
        source += '\n#line 1 "camera_icp_packet_caller_host_cases.c"\n' + ICP_CASES
        cls.compile_fixture(fixture, source, [
            "IOVA lookup returns deterministic host addresses/lengths, not real SMMU mappings; lookup errno is deliberately normalized to -EINVAL by production",
            "ICP context/manager are reduced NON-WIRE host shells; packet/UAPI/work-item declarations remain actual production declarations",
            "Completion boundary ALWAYS returns zero; accepted stream/destroy writes execute production timeout and cleanup, never a fake firmware acknowledgment",
            "Stream count is checked against the actual supplied caller byte count; producer blob parsing/call-site construction is outside this fixture",
            "Mapped length, rather than UAPI region size, is the existing serialized row length; 32-bit IOVA/range validation is not established",
            "Abort workqueue serializer is covered; synchronous abort retry/escalation and concurrent request-manager behavior are not executed",
        ], writer_boundary_injected=True, completion_boundary_returns_success=False,
            stream_region_byte_argument_tested=True, kernel_fortified_memcpy_executed=True)


class CameraHfiQueueWriterProductionTests(CameraNativeTest, unittest.TestCase):
    case_names = WRITER_NAMES

    @classmethod
    def setUpClass(cls):
        fixture = ProductionFixture((HFI, SESSION, SYSTEM, HFI_REG, HFI_INTF, FORTIFY))
        source = HOST + memory_guards(fixture) + hfi_declarations(fixture) + WRITER_BOUNDARIES
        source += fixture.function(HFI, "static void hfi_irq_raise(")
        source += fixture.function(HFI, "int hfi_write_cmd(")
        source += '\n#line 1 "camera_hfi_queue_writer_host_cases.c"\n' + WRITER_CASES
        cls.compile_fixture(fixture, source, [
            "hfi_write_cmd and hfi_irq_raise are the unchanged real functions, not injected writer returns",
            "Command queue, HFI state and firmware read index are explicitly seeded host RAM, not handshake or live queue evidence",
            "Mutex, wmb and interrupt callback are tracked sequential host boundaries, not proof of ARM64 memory ordering or interrupt delivery",
            "Writer validates available words/state for these cases; arbitrary malformed queue pointers/indices and source buffer sizes are not claimed safe",
            "No firmware reads/response/dequeue are simulated; successful writes prove only serialization/index/ordering calls in the host fixture",
        ], writer_boundary_injected=False, hfi_init_or_resume_executed=False,
            kernel_fortified_memcpy_executed=True)


def compile_cpas(cls, original):
    header = FROZEN / CPAS.relative_to(CAMERA) if original else CPAS
    implementation = FROZEN / LX7.relative_to(CAMERA) if original else LX7
    paths = [header, implementation]
    if original:
        paths += [REVIEW / "before-camera-source-inventory.json", CPAS]
    fixture = ProductionFixture(paths)
    if original:
        fixture.verify_original(header); fixture.verify_original(implementation)
    source = HOST
    for signature in CPAS_DECLARATIONS:
        source += fixture.declaration(header, signature)
        if original:
            # The old event callback must receive its REAL original union layout.
            current = ProductionFixture((CPAS,)).declaration(CPAS, signature)
            old_body = fixture.records[-1]["sha256"]
            current_body = current[current.index("\n", current.index("#line")) + 1:]
            if hashlib.sha256(current_body.encode()).hexdigest() != old_body:
                raise AssertionError("original CPAS callback requires unchanged event declarations: " + signature)
    source += fixture.function(implementation, "static bool cam_lx7_cpas_cb(")
    source += f"\n#define ORIGINAL_CALLBACK {int(original)}\n"
    source += '\n#line 1 "camera_lx7_cpas_host_cases.c"\n' + CPAS_CASES
    cls.compile_fixture(fixture, source, [
        "Actual CPAS enum, full event union and decode/encode bitfield declarations execute unchanged; no separate fake status structures",
        "Diagnostics capture production format strings and selected raw 32-bit status; actual kernel rate limiting/log transport are not executed",
        "Injected events test callback dispatch only, not real CAMNOC interrupt cause, UBWC configuration or hardware error recovery",
        "Original fallthrough witnesses intentionally expect its extra encode/unhandled logs; they are regression evidence, not desired current behavior",
    ], original_callback=original, original_callback_symbol_or_body_rewritten=False)


class CameraLx7CpasProductionTests(CameraNativeTest, unittest.TestCase):
    case_names = CPAS_NAMES

    @classmethod
    def setUpClass(cls):
        compile_cpas(cls, original=False)


class CameraOriginalLx7CpasRegressionTests(CameraNativeTest, unittest.TestCase):
    case_names = CPAS_NAMES

    @classmethod
    def setUpClass(cls):
        compile_cpas(cls, original=True)


for test_class in (
    CameraDirectPayloadProductionTests, CameraHfiCommandProductionTests,
    CameraIcpPacketCallerProductionTests, CameraHfiQueueWriterProductionTests,
    CameraLx7CpasProductionTests, CameraOriginalLx7CpasRegressionTests,
):
    for case in test_class.case_names:
        setattr(test_class, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))
del test_class, case


if __name__ == "__main__":
    os.environ.setdefault("ASAN_OPTIONS", "detect_leaks=1:halt_on_error=1")
    os.environ.setdefault("UBSAN_OPTIONS", "halt_on_error=1:print_stacktrace=1")
    program = unittest.main(verbosity=2, exit=False)
    result = program.result
    PROVENANCE["standalone_result"] = {
        "tests_run": result.testsRun,
        "passing_cases": sum(len(entry.get("passed_cases", [])) for entry in PROVENANCE.values()),
        "failures": [test.id() for test, _ in result.failures],
        "errors": [test.id() for test, _ in result.errors],
        "skips": [test.id() for test, _ in result.skipped], "successful": result.wasSuccessful(),
        "test_file_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "asan_options": os.environ.get("ASAN_OPTIONS"), "ubsan_options": os.environ.get("UBSAN_OPTIONS"),
    }
    print("PROVENANCE=" + json.dumps(PROVENANCE, ensure_ascii=False, sort_keys=True), flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
