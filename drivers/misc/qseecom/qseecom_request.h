/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef QSEECOM_REQUEST_H
#define QSEECOM_REQUEST_H

#include <linux/errno.h>
#include <linux/string.h>
#include <linux/types.h>
#include <linux/uaccess.h>

/* Private tagged ioctl request; never infer kernel memory from task bitness. */
struct qseecom_ioctl_request {
	void __user *user;
	void *kernel;
	size_t size;
	bool written;
};

static inline int qseecom_request_read(void *destination,
				    struct qseecom_ioctl_request *request,
				    size_t size)
{
	if (!request || request->size != size ||
	    (request->kernel && request->user))
		return -EINVAL;
	if (request->kernel) {
		memcpy(destination, request->kernel, size);
		return 0;
	}
	return copy_from_user(destination, request->user, size) ? -EFAULT : 0;
}

static inline int qseecom_request_write(struct qseecom_ioctl_request *request,
				     const void *source, size_t size)
{
	if (!request || request->size != size ||
	    (request->kernel && request->user))
		return -EINVAL;
	if (request->kernel)
		memcpy(request->kernel, source, size);
	else if (copy_to_user(request->user, source, size))
		return -EFAULT;
	request->written = true;
	return 0;
}

struct file;
long qseecom_ioctl_user_request(struct file *file, unsigned int command,
			       unsigned long argument);
long qseecom_ioctl_kernel_request(struct file *file, unsigned int command,
				 void *buffer, size_t size, bool *written);
long compat_qseecom_ioctl(struct file *file, unsigned int command,
			 unsigned long argument);

#endif
