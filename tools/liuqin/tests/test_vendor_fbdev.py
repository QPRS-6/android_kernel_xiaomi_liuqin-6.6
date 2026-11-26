#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Check real vendor DRM client ownership and 6.6 fbdev setup lifecycle."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]
DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm"

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#define DRM_ERROR(...) ((void)0)
struct drm_device { int unused; };
struct drm_client_dev;
struct drm_client_funcs { void (*unregister)(struct drm_client_dev *); };
struct drm_client_dev { struct drm_device *dev; const struct drm_client_funcs *funcs; };
struct msm_kms { struct drm_client_dev client; };
static bool fbdev;
static unsigned setup_calls, init_calls, register_calls, release_calls, hotplug_calls;
static int init_error;
static void drm_fbdev_generic_setup(struct drm_device *dev, unsigned bpp)
{ assert(dev && bpp == 32); setup_calls++; }
static int drm_client_init(struct drm_device *dev, struct drm_client_dev *client,
                            const char *name, const struct drm_client_funcs *funcs)
{
    assert(dev && !strcmp(name, "kms_client") && funcs && funcs->unregister);
    init_calls++; client->dev = dev; client->funcs = funcs; return init_error;
}
static void drm_client_register(struct drm_client_dev *client)
{ assert(client->dev); register_calls++; }
static void drm_client_release(struct drm_client_dev *client)
{ assert(client->dev); release_calls++; }
static void drm_client_dev_hotplug(struct drm_device *dev)
{ assert(dev); hotplug_calls++; }
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct drm_device dev = { 0 };
    struct msm_kms kms = { 0 };
    const char *test = argv[1];
    if (!strcmp(test, "generic_fbdev")) {
        fbdev = true;
        assert(!msm_drm_init_client(&dev, &kms));
        assert(setup_calls == 1 && !init_calls && !register_calls);
    } else if (!strcmp(test, "fallback_client")) {
        assert(!msm_drm_init_client(&dev, &kms));
        assert(!setup_calls && init_calls == 1 && register_calls == 1);
        kms.client.funcs->unregister(&kms.client);
        assert(release_calls == 1 && !kms.client.dev);
    } else if (!strcmp(test, "init_error")) {
        init_error = -ENOMEM;
        assert(msm_drm_init_client(&dev, &kms) == -ENOMEM);
        assert(!kms.client.dev && !register_calls);
    } else if (!strcmp(test, "no_kms")) {
        assert(msm_drm_init_client(&dev, NULL) == -ENODEV && !init_calls);
    } else if (!strcmp(test, "hotplug")) {
        msm_fb_output_poll_changed(&dev);
        assert(hotplug_calls == 1);
        msm_fb_output_poll_changed(NULL);
        assert(hotplug_calls == 1);
    } else { assert(!"unknown case"); }
    return 0;
}
"""


@unittest.skipUnless((DISPLAY / "msm_drv.c").is_file(), "vendor display sources absent")
class VendorFbdevTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (DISPLAY / "msm_drv.c").read_text()
        cls.header = (DISPLAY / "msm_drv.h").read_text()
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-vendor-fbdev-")
        cls.addClassCleanup(cls.tmp.cleanup)
        body = function_source(cls.source, "static void msm_kms_client_unregister(")
        body += "static const struct drm_client_funcs msm_kms_client_funcs = { .unregister = msm_kms_client_unregister };\n"
        body += function_source(cls.source, "static int msm_drm_init_client(")
        body += function_source(cls.source, "static void msm_fb_output_poll_changed(")
        path = Path(cls.tmp.name) / "fbdev.c"
        cls.binary = Path(cls.tmp.name) / "fbdev-test"
        path.write_text(SHIM + body + CASES)
        result = subprocess.run(
            shlex.split(os.environ.get("HOSTCC", "cc")) +
            ["-std=gnu11", "-O1", "-g", "-fsanitize=address,undefined", str(path), "-o", str(cls.binary)],
            capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check_case(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_legacy_missing_functions_and_private_pointer_removed(self):
        for name in ("msm_fbdev_init", "msm_fbdev_free", "priv->fbdev"):
            self.assertNotIn(name, self.source + self.header)

    def test_teardown_order_keeps_kms_alive_for_clients(self):
        body = function_source(self.source, "static int msm_drm_uninit(")
        ordered = ["drm_kms_helper_poll_fini(", "priv->registered = false",
                   "drm_dev_unregister(", "drm_atomic_helper_shutdown(", "kthread_stop(",
                   "msm_irq_uninstall(", "drm_mode_config_cleanup(", "kms->funcs->destroy("]
        offsets = [body.index(item) for item in ordered]
        self.assertEqual(offsets, sorted(offsets))

    def test_lastclose_uses_current_core_fb_helper(self):
        body = function_source(self.source, "static void msm_lastclose(")
        self.assertIn("!priv->registered", body)
        self.assertIn("drm_fb_helper_restore_fbdev_mode_unlocked(dev->fb_helper)", body)
        self.assertIn("drm_client_modeset_commit_locked(&kms->client)", body)


def case_test(case):
    def test(self):
        self.check_case(case)
    return test


for _case in ("generic_fbdev", "fallback_client", "init_error", "no_kms", "hotplug"):
    setattr(VendorFbdevTests, "test_" + _case, case_test(_case))
