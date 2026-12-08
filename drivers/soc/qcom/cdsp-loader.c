// SPDX-License-Identifier: GPL-2.0-only
/*
 * Qualcomm CDSP userspace boot interface, ported from liuqin's 5.10 loader.
 * The existing vendor startup scripts use /sys/kernel/boot_cdsp/boot.
 * Firmware authentication, clocks, power and recovery remain remoteproc-owned.
 * Unlike the old loader, failed requests are returned and references balanced.
 */
#include <linux/err.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/kobject.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/remoteproc.h>
#include <linux/slab.h>
#include <linux/sysfs.h>

struct cdsp_loader {
	struct device *dev;
	struct rproc *rproc;
	struct kobject *boot_kobj;
	bool boot_owned;
};

/* The historical sysfs path is a singleton. Serialize ownership and removal;
 * sysfs_remove_file() must be outside this mutex while callbacks drain.
 */
static DEFINE_MUTEX(cdsp_loader_lock);
static struct cdsp_loader *cdsp_loader_owner;

static int cdsp_loader_set_boot(struct cdsp_loader *loader, u32 command)
{
	int ret;

	if (command == 1) {
		if (loader->boot_owned)
			return 0;
		ret = rproc_boot(loader->rproc);
		if (ret)
			return ret;
		loader->boot_owned = true;
		return 0;
	}
	if (command != 0)
		return -EINVAL;
	if (!loader->boot_owned)
		return 0;
	ret = rproc_shutdown(loader->rproc);
	if (ret)
		return ret;
	loader->boot_owned = false;
	return 0;
}

static ssize_t cdsp_boot_store(struct kobject *kobj,
			      struct kobj_attribute *attr,
			      const char *buf, size_t count)
{
	struct cdsp_loader *loader;
	u32 command;
	int ret;

	(void)attr;
	ret = kstrtou32(buf, 0, &command);
	if (ret)
		return ret;
	if (command > 1)
		return -EINVAL;
	mutex_lock(&cdsp_loader_lock);
	loader = cdsp_loader_owner;
	if (!loader || loader->boot_kobj != kobj) {
		ret = -ENODEV;
		goto out;
	}
	ret = cdsp_loader_set_boot(loader, command);
	if (ret)
		dev_err(loader->dev, "CDSP boot request %u failed: %d\n", command, ret);
out:
	mutex_unlock(&cdsp_loader_lock);
	if (ret)
		return ret;
	return count;
}

static bool boot_on_load = true;
module_param(boot_on_load, bool, 0444);
MODULE_PARM_DESC(boot_on_load, "Boot the CDSP as soon as the loader is probed");

static struct kobj_attribute cdsp_boot_attribute =
	__ATTR(boot, 0220, NULL, cdsp_boot_store);

static int cdsp_loader_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct cdsp_loader *loader;
	struct rproc *rproc;
	const char *image;
	u32 handle;
	int ret;

	if (!dev->of_node)
		return -EINVAL;
	ret = of_property_read_string(dev->of_node, "qcom,proc-img-to-load", &image);
	if (ret)
		return dev_err_probe(dev, ret, "missing CDSP image identity\n");
	if (strcmp(image, "cdsp"))
		return dev_err_probe(dev, -EINVAL, "unsupported processor image\n");
	ret = of_property_read_u32(dev->of_node, "qcom,rproc-handle", &handle);
	if (ret)
		return dev_err_probe(dev, ret, "missing remoteproc phandle\n");
	rproc = rproc_get_by_phandle(handle);
	if (IS_ERR(rproc))
		return dev_err_probe(dev, PTR_ERR(rproc), "CDSP remoteproc lookup failed\n");
	if (!rproc)
		return -EPROBE_DEFER;
	loader = devm_kzalloc(dev, sizeof(*loader), GFP_KERNEL);
	if (!loader) {
		ret = -ENOMEM;
		goto put_rproc;
	}
	loader->dev = dev;
	loader->rproc = rproc;
	mutex_lock(&cdsp_loader_lock);
	if (cdsp_loader_owner) {
		ret = -EBUSY;
		goto unlock;
	}
	loader->boot_kobj = kobject_create_and_add("boot_cdsp", kernel_kobj);
	if (!loader->boot_kobj) {
		ret = -ENOMEM;
		goto unlock;
	}
	ret = sysfs_create_file(loader->boot_kobj, &cdsp_boot_attribute.attr);
	if (ret) {
		kobject_put(loader->boot_kobj);
		loader->boot_kobj = NULL;
		goto unlock;
	}
	platform_set_drvdata(pdev, loader);
	cdsp_loader_owner = loader;
	mutex_unlock(&cdsp_loader_lock);
	dev_info(dev, "CDSP vendor boot interface registered\n");
	if (boot_on_load) {
		ret = cdsp_loader_set_boot(loader, 1);
		if (ret)
			dev_warn(dev, "automatic CDSP boot failed: %d\n", ret);
	}
	return 0;
unlock:
	mutex_unlock(&cdsp_loader_lock);
put_rproc:
	rproc_put(rproc);
	return ret;
}

static void cdsp_loader_remove(struct platform_device *pdev)
{
	struct cdsp_loader *loader = platform_get_drvdata(pdev);
	int ret;

	if (!loader)
		return;
	/* Keep the singleton reserved until in-flight callbacks have drained. */
	sysfs_remove_file(loader->boot_kobj, &cdsp_boot_attribute.attr);
	mutex_lock(&cdsp_loader_lock);
	ret = cdsp_loader_set_boot(loader, 0);
	if (ret)
		dev_err(loader->dev, "CDSP owned boot shutdown failed on removal: %d\n", ret);
	if (cdsp_loader_owner == loader)
		cdsp_loader_owner = NULL;
	mutex_unlock(&cdsp_loader_lock);
	kobject_put(loader->boot_kobj);
	rproc_put(loader->rproc);
	platform_set_drvdata(pdev, NULL);
}

static const struct of_device_id cdsp_loader_match[] = {
	{ .compatible = "qcom,cdsp-loader" },
	{ }
};
MODULE_DEVICE_TABLE(of, cdsp_loader_match);

static struct platform_driver cdsp_loader_driver = {
	.probe = cdsp_loader_probe,
	.remove_new = cdsp_loader_remove,
	.driver = {
		.name = "cdsp-loader",
		.of_match_table = cdsp_loader_match,
		.suppress_bind_attrs = true,
	},
};
module_platform_driver(cdsp_loader_driver);

MODULE_DESCRIPTION("Qualcomm CDSP vendor boot interface backed by remoteproc");
MODULE_LICENSE("GPL v2");
