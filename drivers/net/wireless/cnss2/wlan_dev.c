// SPDX-License-Identifier: GPL-2.0-only
/*
 * /dev/wlan state node for the Qualcomm wifi HAL.
 *
 * The stock 5.10 qcacld registered a misc device named "wlan" and the AOSP
 * wifi HAL writes "ON"/"OFF" into it (wifi_change_driver_state() in
 * libwifi-hal.so polls access(/dev/wlan, W_OK), then writes the state string
 * including its NUL). qcacld on 6.6 no longer provides the node, which makes
 * the HAL refuse to start the vendor HAL at all.
 *
 * Registering a real misc device (instead of creating a plain file) lets
 * devtmpfs/ueventd create /dev/wlan with the labels and ownership the vendor
 * policy and ueventd.rc expect (u:object_r:vendor_wlan_device, 0660 wifi wifi).
 * The node only records the requested state: the actual power sequencing is
 * handled by cnss2 in this port, so "OFF" is intentionally a no-op.
 */

#include <linux/fs.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/uaccess.h>

#define WLAN_DEV_NAME	"wlan"
#define WLAN_DEV_STATE_LEN 16

static char wlan_dev_state[WLAN_DEV_STATE_LEN] = "ok";
static DEFINE_MUTEX(wlan_dev_lock);

static ssize_t wlan_dev_read(struct file *file, char __user *buf,
			     size_t count, loff_t *ppos)
{
	ssize_t ret;

	mutex_lock(&wlan_dev_lock);
	ret = simple_read_from_buffer(buf, count, ppos, wlan_dev_state,
				      strnlen(wlan_dev_state,
					      WLAN_DEV_STATE_LEN) + 1);
	mutex_unlock(&wlan_dev_lock);

	return ret;
}

static ssize_t wlan_dev_write(struct file *file, const char __user *buf,
			      size_t count, loff_t *ppos)
{
	char tmp[WLAN_DEV_STATE_LEN] = {0};

	if (count >= sizeof(tmp))
		count = sizeof(tmp) - 1;
	if (copy_from_user(tmp, buf, count))
		return -EFAULT;

	mutex_lock(&wlan_dev_lock);
	strscpy(wlan_dev_state, tmp, sizeof(wlan_dev_state));
	mutex_unlock(&wlan_dev_lock);

	pr_info("cnss2: /dev/wlan state request: %s\n", wlan_dev_state);
	return count;
}

static const struct file_operations wlan_dev_fops = {
	.owner = THIS_MODULE,
	.read = wlan_dev_read,
	.write = wlan_dev_write,
	.llseek = noop_llseek,
};

static struct miscdevice wlan_dev = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = WLAN_DEV_NAME,
	.fops = &wlan_dev_fops,
	.mode = 0660,
};

int cnss_wlan_dev_register(void)
{
	int ret;

	ret = misc_register(&wlan_dev);
	if (ret)
		pr_err("cnss2: failed to register /dev/wlan: %d\n", ret);

	return ret;
}

void cnss_wlan_dev_unregister(void)
{
	misc_deregister(&wlan_dev);
}
