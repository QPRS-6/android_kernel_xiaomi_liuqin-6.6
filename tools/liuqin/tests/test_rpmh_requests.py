#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile real RPMh request/IRQ routines with fake MMIO and scheduled IRQs.

ASan/UBSan cover data lifetime and complete batches without touching hardware.
These tests do not establish RSC register correctness or device boot success.
"""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]


def function(source, marker):
    start = source.index(marker)
    opening = source.index("{", start)
    depth = 0
    for i in range(opening, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if not depth:
                return source[start:i + 1] + "\n"
    raise ValueError("unclosed function: " + marker)


SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
typedef uint32_t u32;
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define MAX_RPMH_PAYLOAD 16
#define MAX_TCS_PER_TYPE 3
#define MAX_TCS_NR 15
#define MAX_RPMH_BATCHES MAX_TCS_NR
#define MAX_CHANNEL 2
#define CMD_DB_MAX_RESOURCES 32
#define ACTIVE_TCS 2
#define WAKE_TCS 1
#define SLEEP_TCS 0
#define SOLVER_PRESENT 1
#define RPMH_TIMEOUT_MS 100UL
#define CONFIG_QCOM_RPMH_TIMEOUT 100
#define GFP_ATOMIC 0
#define GFP_KERNEL 0
#define IS_ENABLED(x) 0
#define BITS_PER_TYPE(x) (8 * sizeof(x))
#define BIT(x) (1UL << (x))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define struct_size(p, m, n) (sizeof(*(p)) + sizeof((p)->m[0]) * (n))
#define WARN_ON(x) ((x) ? (fprintf(stderr, "unexpected WARN\n"), abort(), 1) : 0)
#define might_sleep() ((void)0)
#define pr_err(...) ((void)0)
static unsigned long jiffies;
#define time_before(a, b) ((long)((a) - (b)) < 0)
#define msecs_to_jiffies(n) ((unsigned long)(n))
struct fake_lock { unsigned depth; };
static void spin_lock(struct fake_lock *l) { assert(!l->depth); l->depth = 1; }
static void spin_unlock(struct fake_lock *l) { assert(l->depth == 1); l->depth = 0; }
#define spin_lock_irq(l) spin_lock(l)
#define spin_unlock_irq(l) spin_unlock(l)
#define spin_lock_irqsave(l, f) do { (f) = 0; spin_lock(l); } while (0)
#define spin_unlock_irqrestore(l, f) do { (void)(f); spin_unlock(l); } while (0)
#define lockdep_assert_held(l) assert((l)->depth)
struct list_head { struct list_head *next, *prev; };
#define INIT_LIST_HEAD(h) do { (h)->next = (h); (h)->prev = (h); } while (0)
static void list_add_tail(struct list_head *n, struct list_head *h)
{ n->prev = h->prev; n->next = h; h->prev->next = n; h->prev = n; }
static void list_del(struct list_head *n) { n->prev->next = n->next; n->next->prev = n->prev; }
#define list_entry(p, t, m) container_of(p, t, m)
#define list_for_each_entry(p, h, m) \
 for (p = list_entry((h)->next, __typeof__(*p), m); &p->m != h; p = list_entry(p->m.next, __typeof__(*p), m))
#define list_for_each_entry_safe(p, t, h, m) \
 for (p = list_entry((h)->next, __typeof__(*p), m), t = list_entry(p->m.next, __typeof__(*p), m); \
      &p->m != h; p = t, t = list_entry(t->m.next, __typeof__(*t), m))
static unsigned allocations, allocation_calls, fail_allocation;
static void *kzalloc(size_t n, int flags)
{ (void)flags; allocation_calls++; if (fail_allocation == allocation_calls) return NULL;
  void *p = calloc(1, n); if (p) allocations++; return p; }
static void *kcalloc(size_t n, size_t size, int flags) { return kzalloc(n * size, flags); }
static void kfree(void *p) { if (p) { assert(allocations); allocations--; free(p); } }
struct completion { unsigned done; };
static unsigned callbacks;
static void init_completion(struct completion *c) { c->done = 0; }
static void complete(struct completion *c) { c->done++; callbacks++; }
static bool completion_done(struct completion *c) { return c->done != 0; }
#define DECLARE_COMPLETION_ONSTACK(c) struct completion c = { 0 }
enum rpmh_state { RPMH_SLEEP_STATE, RPMH_WAKE_ONLY_STATE, RPMH_ACTIVE_ONLY_STATE };
struct tcs_cmd { u32 addr, data, wait; };
struct tcs_request { enum rpmh_state state; u32 wait_for_compl, num_cmds; struct tcs_cmd *cmds; };
struct cache_req { u32 addr, sleep_val, wake_val; struct list_head list; };
struct rpmh_request {
 struct tcs_request msg; struct tcs_cmd cmd[MAX_RPMH_PAYLOAD];
 struct completion *completion; const struct device *dev; bool needs_free;
};
struct batch_cache_req { struct list_head list; u32 count; struct rpmh_request rpm_msgs[]; };
struct rpmh_ctrlr {
 struct fake_lock cache_lock; bool dirty, in_solver_mode; u32 flags;
 struct list_head batch_cache; u32 non_batch_cache_idx; struct cache_req *non_batch_cache;
};
struct tcs_group { u32 mask, offset; int type, num_tcs, ncpt; const struct tcs_request *req[MAX_TCS_PER_TYPE]; };
struct drv_channel { bool initialized; struct tcs_group tcs[3]; };
struct rsc_drv { struct fake_lock lock; bool in_solver_mode; struct drv_channel ch[MAX_CHANNEL]; unsigned long tcs_in_use[1];
 struct rpmh_ctrlr client; void *tcs_base; u32 *regs; int tcs_wait; const char *name; };
struct device { struct device *parent; struct rsc_drv *data; };
static void *dev_get_drvdata(const struct device *dev) { return dev->data; }
#define ctrlr_to_drv(p) container_of(p, struct rsc_drv, client)
static bool rpmh_standalone;
#define DEFINE_RPMH_MSG_ONSTACK(device, s, q, name) \
 struct rpmh_request name = { .msg = { .state = s, .cmds = name.cmd, .wait_for_compl = true }, \
                             .completion = q, .dev = device }
enum { RSC_DRV_IRQ_STATUS, RSC_DRV_IRQ_CLEAR, RSC_DRV_CMD_ENABLE, RSC_DRV_CMD_WAIT_FOR_CMPL };
static struct rsc_drv driver;
static struct device parent, child;
static u32 mmio[8], offsets[4];
static unsigned writes, triggers, waits, debug_calls, flush_calls, send_calls, fail_send;
static int wait_mode; /* 0=timeout, 1=real IRQ, 2=IRQ racing the timeout */
static unsigned sent_counts[32];
static struct tcs_cmd sent_commands[32][MAX_RPMH_PAYLOAD];
static bool irq_enabled[MAX_TCS_PER_TYPE];
static u32 readl_relaxed(void *p) { return *(u32 *)p; }
static void writel_relaxed(u32 value, void *p)
{ if (p == (char *)driver.tcs_base + driver.regs[RSC_DRV_IRQ_CLEAR]) mmio[RSC_DRV_IRQ_STATUS] &= ~value;
  else *(u32 *)p = value; }
static void set_bit(unsigned i, unsigned long *bits) { *bits |= BIT(i); }
static void clear_bit(unsigned i, unsigned long *bits) { *bits &= ~BIT(i); }
#define for_each_set_bit(i, bits, n) for (i = 0; i < (int)(n); i++) if (*(bits) & BIT(i))
static struct tcs_group *get_tcs_for_msg(struct rsc_drv *d, enum rpmh_state state, int ch)
{ if (ch < 0 || ch >= MAX_CHANNEL) return ERR_PTR(-EINVAL);
  return &d->ch[ch].tcs[state == RPMH_ACTIVE_ONLY_STATE ? ACTIVE_TCS : state]; }
static void write_tcs_reg(struct rsc_drv *d, int reg, int id, u32 value)
{ (void)reg; (void)id; (void)value; assert(d->lock.depth); writes++; }
#define write_tcs_reg_sync write_tcs_reg
static void __tcs_set_trigger(struct rsc_drv *d, int id, bool trigger)
{ (void)id; assert(d->lock.depth); if (trigger) triggers++; }
static void enable_tcs_irq(struct rsc_drv *d, int id, bool enable)
{ assert(d->lock.depth); irq_enabled[id] = enable; }
static void wake_up(int *q) { (void)q; }
static void trace_rpmh_tx_done(struct rsc_drv *d, int id, const struct tcs_request *r)
{ (void)id; assert(d->lock.depth); assert(r->num_cmds && r->cmds[0].addr); }
static int claim_tcs_for_req(struct rsc_drv *d, struct tcs_group *t, const struct tcs_request *msg)
{ (void)msg; assert(d->lock.depth); if (fail_send && send_calls + 1 == fail_send) return -EBUSY;
  for (int i = 0; i < t->num_tcs; i++) if (!(*d->tcs_in_use & BIT(i))) return i;
  return -EBUSY; }
#define wait_event_lock_irq_timeout(q, condition, l, timeout) \
 ({ (void)(q); (void)(timeout); assert((l).depth); (condition) ? 1L : 0L; })
static void __tcs_buffer_write(struct rsc_drv *d, int id, int first, const struct tcs_request *msg)
{ (void)id; assert(d->lock.depth); assert(!first); assert(send_calls < 32);
  sent_counts[send_calls] = msg->num_cmds;
  memcpy(sent_commands[send_calls], msg->cmds, msg->num_cmds * sizeof(msg->cmds[0])); send_calls++; }
static int rpmh_rsc_get_channel(struct rsc_drv *d) { (void)d; return 0; }
static void rpmh_rsc_debug(struct rsc_drv *d, struct completion *c)
{ assert(!d->lock.depth); (void)completion_done(c); debug_calls++; }
static int rpmh_rsc_write_ctrl_data(struct rsc_drv *d, const struct tcs_request *msg, int ch)
{ assert(ch == 0 && d->client.cache_lock.depth); assert(msg->num_cmds);
  sent_counts[flush_calls] = msg->num_cmds;
  memcpy(sent_commands[flush_calls], msg->cmds, msg->num_cmds * sizeof(msg->cmds[0])); flush_calls++; return 0; }
static irqreturn_t tcs_tx_done(int irq, void *data);
static void deliver_irqs(void)
{ mmio[RSC_DRV_IRQ_STATUS] |= *driver.tcs_in_use; tcs_tx_done(0, &driver); }
static unsigned long wait_for_completion_timeout(struct completion *c, unsigned long timeout)
{ waits++; if (wait_mode) { deliver_irqs(); if (wait_mode == 2) return 0; if (completion_done(c)) return timeout; }
  jiffies += timeout; return 0; }
"""

MAIN = r"""
static void reset(void)
{
 assert(!allocations); memset(&driver, 0, sizeof(driver)); memset(mmio, 0, sizeof(mmio));
 memset(irq_enabled, 0, sizeof(irq_enabled));
 for (unsigned i = 0; i < 4; i++) offsets[i] = 4 * i;
 driver.regs = offsets; driver.tcs_base = mmio; driver.name = "fake-rsc";
 driver.ch[0].initialized = true;
 driver.ch[0].tcs[ACTIVE_TCS] = (struct tcs_group){ .mask = 7, .offset = 0, .type = ACTIVE_TCS, .num_tcs = 3, .ncpt = 16 };
 driver.client.non_batch_cache = calloc(CMD_DB_MAX_RESOURCES, sizeof(struct cache_req));
 assert(driver.client.non_batch_cache); INIT_LIST_HEAD(&driver.client.batch_cache);
 parent = (struct device){ .data = &driver }; child = (struct device){ .parent = &parent };
 allocation_calls = fail_allocation = callbacks = writes = triggers = waits = debug_calls = flush_calls = send_calls = fail_send = 0;
 jiffies = 0; wait_mode = 1; rpmh_standalone = false;
}
static void finish(void)
{ assert(!allocations); assert(!driver.lock.depth && !driver.client.cache_lock.depth);
  assert(!*driver.tcs_in_use); free(driver.client.non_batch_cache); puts("ok"); }
int main(int argc, char **argv)
{
 assert(argc == 2); reset();
 struct tcs_cmd cmds[48]; for (unsigned i = 0; i < 48; i++) cmds[i] = (struct tcs_cmd){ i + 1, 100 + i, 0 };
 u32 batches[] = { 2, 3, 1, 0 };
 const char *test = argv[1];
 if (!strcmp(test, "async")) {
   assert(!rpmh_write_async(&child, RPMH_ACTIVE_ONLY_STATE, cmds, 2));
   assert(allocations == 1 && *driver.tcs_in_use == 1 && irq_enabled[0]);
   memset(cmds, 0, sizeof(cmds)); assert(driver.ch[0].tcs[2].req[0]->cmds[0].addr == 1);
   deliver_irqs(); assert(!driver.ch[0].tcs[2].req[0] && !allocations);
 } else if (!strcmp(test, "sync")) {
   assert(!rpmh_write(&child, RPMH_ACTIVE_ONLY_STATE, cmds, 2)); assert(callbacks == 1);
 } else if (!strcmp(test, "timeout")) {
   wait_mode = 0; assert(rpmh_write(&child, RPMH_ACTIVE_ONLY_STATE, cmds, 2) == -ETIMEDOUT);
   assert(*driver.tcs_in_use == 1 && !driver.ch[0].tcs[2].req[0] && !callbacks && debug_calls);
   deliver_irqs(); assert(!callbacks);
 } else if (!strcmp(test, "late")) {
   wait_mode = 2; assert(!rpmh_write(&child, RPMH_ACTIVE_ONLY_STATE, cmds, 2)); assert(callbacks == 1 && !debug_calls);
 } else if (!strcmp(test, "batch")) {
   assert(!rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, batches));
   assert(send_calls == 3 && callbacks == 3); assert(sent_counts[0] == 2 && sent_counts[1] == 3 && sent_counts[2] == 1);
   assert(sent_commands[0][0].addr == 1 && sent_commands[1][0].addr == 3 && sent_commands[2][0].addr == 6);
 } else if (!strcmp(test, "batch-timeout")) {
   wait_mode = 0; assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, batches) == -ETIMEDOUT);
   assert(!allocations && *driver.tcs_in_use == 7 && !callbacks);
   for (int i = 0; i < 3; i++) assert(!driver.ch[0].tcs[2].req[i]); deliver_irqs(); assert(!callbacks);
 } else if (!strcmp(test, "batch-late")) {
   wait_mode = 2; assert(!rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, batches)); assert(callbacks == 3);
 } else if (!strcmp(test, "partial")) {
   fail_send = 2; assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, batches) == -ETIMEDOUT);
   assert(send_calls == 1 && callbacks == 1 && !allocations);
 } else if (!strcmp(test, "partial-timeout")) {
   wait_mode = 0; fail_send = 2; assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, batches) == -ETIMEDOUT);
   assert(send_calls == 1 && !callbacks && !allocations && *driver.tcs_in_use == 1); deliver_irqs();
 } else if (!strcmp(test, "cache")) {
   assert(!rpmh_write_batch(&child, RPMH_SLEEP_STATE, cmds, batches));
   assert(!rpmh_write_batch(&child, RPMH_WAKE_ONLY_STATE, cmds + 6, batches)); assert(allocations == 2);
   spin_lock(&driver.client.cache_lock); assert(!flush_batch(&driver.client, 0)); spin_unlock(&driver.client.cache_lock);
   assert(flush_calls == 6); assert(sent_commands[0][0].addr == 1 && sent_commands[3][0].addr == 7);
   rpmh_invalidate(&child); assert(!allocations);
 } else if (!strcmp(test, "invalid")) {
   u32 empty[] = {0}, big[] = {17,0}, unterminated[MAX_RPMH_BATCHES];
   for (unsigned i = 0; i < MAX_RPMH_BATCHES; i++) unterminated[i] = 1;
   assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, NULL, batches) == -EINVAL);
   assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, NULL) == -EINVAL);
   assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, empty) == -EINVAL);
   assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, big) == -EINVAL);
   assert(rpmh_write_batch(&child, (enum rpmh_state)-1, cmds, batches) == -EINVAL);
   assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, unterminated) == -EINVAL);
   assert(!allocation_calls && !triggers);
 } else if (!strcmp(test, "allocation")) {
   fail_allocation = 1; assert(rpmh_write_async(&child, RPMH_ACTIVE_ONLY_STATE, cmds, 2) == -ENOMEM);
   assert(!allocations); allocation_calls = 0; fail_allocation = 2;
   assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, batches) == -ENOMEM); assert(!allocations && !triggers);
 } else if (!strcmp(test, "full")) {
   for (int i = 0; i < 3; i++) assert(!rpmh_write_async(&child, RPMH_ACTIVE_ONLY_STATE, cmds, 1));
   assert(rpmh_write_async(&child, RPMH_ACTIVE_ONLY_STATE, cmds, 1) == -ETIMEDOUT);
   assert(allocations == 3 && *driver.tcs_in_use == 7); deliver_irqs();
 } else if (!strcmp(test, "spurious")) {
   mmio[RSC_DRV_IRQ_STATUS] = BIT(7); tcs_tx_done(0, &driver); assert(!mmio[RSC_DRV_IRQ_STATUS] && !callbacks && !writes);
 } else if (!strcmp(test, "solver")) {
   driver.client.flags = SOLVER_PRESENT; driver.client.in_solver_mode = true;
   assert(rpmh_write_async(&child, RPMH_ACTIVE_ONLY_STATE, cmds, 2) == -EBUSY);
   assert(rpmh_write_batch(&child, RPMH_ACTIVE_ONLY_STATE, cmds, batches) == -EBUSY); assert(!allocation_calls);
 } else if (!strcmp(test, "cache-async")) {
   assert(!rpmh_write_async(&child, RPMH_SLEEP_STATE, cmds, 2)); assert(!allocations && !callbacks && !triggers);
 } else { assert(!"unknown test"); }
 finish(); return 0;
}
"""


class RpmhRequestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc"):
            raise unittest.SkipTest("native C compiler unavailable")
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-rpmh-requests-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        rpmh = (KERNEL / "drivers/soc/qcom/rpmh.c").read_text()
        rsc = (KERNEL / "drivers/soc/qcom/rpmh-rsc.c").read_text()
        pieces = [SHIM]
        pieces.extend(function(rpmh, name) for name in (
            "static struct rpmh_ctrlr *get_rpmh_ctrlr(", "static int check_ctrlr_state(",
            "void rpmh_tx_done(", "static struct cache_req *get_non_batch_cache_req(",
            "static struct cache_req *cache_rpm_request("))
        pieces.append(function(rsc, "static const struct tcs_request *get_req_from_tcs("))
        pieces.append(function(rsc, "static irqreturn_t tcs_tx_done("))
        pieces.append(function(rsc, "void rpmh_rsc_cancel_request("))
        pieces.append(function(rsc, "int rpmh_rsc_send_data("))
        pieces.extend(function(rpmh, name) for name in ("static int __rpmh_write(", "static int __fill_rpmh_msg(",
                          "int rpmh_write_async(", "int rpmh_write(", "static int flush_batch(",
                          "int rpmh_write_batch(", "void rpmh_invalidate("))
        path = Path(cls.tmp.name) / "requests.c"
        path.write_text("\n".join(pieces) + MAIN)
        cls.binary = Path(cls.tmp.name) / "requests"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) +
                     ["-std=gnu11", "-g", "-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                      str(path), "-o", str(cls.binary)], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError("real RPMh routines failed host compilation:\n" + result.stderr)

    def scenario(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_async_request_and_commands_survive_until_real_irq(self): self.scenario("async")
    def test_sync_completed_by_actual_irq(self): self.scenario("sync")
    def test_timeout_detaches_stack_but_keeps_hardware_owned(self): self.scenario("timeout")
    def test_real_irq_racing_timeout_is_not_a_false_failure(self): self.scenario("late")
    def test_all_batch_counts_and_command_offsets_preserved(self): self.scenario("batch")
    def test_batch_timeout_then_late_irq_has_no_freed_reference(self): self.scenario("batch-timeout")
    def test_batch_racing_real_irq_is_recognized(self): self.scenario("batch-late")
    def test_partial_submit_failure_drains_previous_request(self): self.scenario("partial")
    def test_partial_submit_and_timeout_detach_all_refs(self): self.scenario("partial-timeout")
    def test_sleep_wake_cache_retains_all_batches_and_invalidation_frees(self): self.scenario("cache")
    def test_invalid_null_oversized_or_unterminated_batches_refused(self): self.scenario("invalid")
    def test_allocation_failures_cleanup_without_hardware_write(self): self.scenario("allocation")
    def test_full_hardware_slots_timeout_without_reusing_live_tcs(self): self.scenario("full")
    def test_unmapped_irq_does_not_index_invalid_channel(self): self.scenario("spurious")
    def test_solver_busy_preserves_original_error(self): self.scenario("solver")
    def test_async_sleep_cache_cleanup_is_not_a_hardware_ack(self): self.scenario("cache-async")

    def test_real_source_timeout_diagnostic_has_no_worker_killing_bug(self):
        rsc = (KERNEL / "drivers/soc/qcom/rpmh-rsc.c").read_text()
        rpmh = (KERNEL / "drivers/soc/qcom/rpmh.c").read_text()
        self.assertNotIn("BUG_ON(", function(rsc, "void rpmh_rsc_debug("))
        self.assertNotIn("BUG_ON(", function(rpmh, "int rpmh_write_batch("))
        cancel = function(rsc, "void rpmh_rsc_cancel_request(")
        self.assertNotIn("clear_bit(", cancel)
        self.assertNotIn("complete(", cancel)
        self.assertIn("spin_lock_irqsave", cancel)
        self.assertIn("tcs->req[i] = NULL", cancel)


if __name__ == "__main__":
    unittest.main()
