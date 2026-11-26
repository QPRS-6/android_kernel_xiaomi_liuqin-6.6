// SPDX-License-Identifier: GPL-2.0-only
/*
 * Real compat translation without removed compat_alloc_user_space/set_fs.
 * Pointer-bearing payloads are copied once from userspace into zeroed native
 * requests. Embedded addresses remain user addresses; only the private tagged
 * request object is kernel memory. Bitness alone never bypasses uaccess.
 */
#include <linux/compat.h>
#include <linux/errno.h>
#include <linux/qseecom.h>
#include <linux/uaccess.h>
#include "qseecom_compat.h"
#include "qseecom_request.h"

static long qseecom_compat_translate(struct file *file, unsigned int command,
				     void __user *argument)
{
	bool written;

	switch (command) {
	case COMPAT_QSEECOM_IOCTL_REGISTER_LISTENER_REQ: {
		struct compat_qseecom_register_listener_req compat;
		struct qseecom_register_listener_req native = { 0 };

		if (copy_from_user(&compat, argument, sizeof(compat)))
			return -EFAULT;
		native.listener_id = compat.listener_id;
		native.ifd_data_fd = compat.ifd_data_fd;
		native.virt_sb_base = compat_ptr(compat.virt_sb_base);
		native.sb_size = compat.sb_size;
		return qseecom_ioctl_kernel_request(file,
			QSEECOM_IOCTL_REGISTER_LISTENER_REQ, &native,
			sizeof(native), &written);
	}
	case COMPAT_QSEECOM_IOCTL_SET_MEM_PARAM_REQ: {
		struct compat_qseecom_set_sb_mem_param_req compat;
		struct qseecom_set_sb_mem_param_req native = { 0 };

		if (copy_from_user(&compat, argument, sizeof(compat)))
			return -EFAULT;
		native.ifd_data_fd = compat.ifd_data_fd;
		native.virt_sb_base = compat_ptr(compat.virt_sb_base);
		native.sb_len = compat.sb_len;
		return qseecom_ioctl_kernel_request(file,
			QSEECOM_IOCTL_SET_MEM_PARAM_REQ, &native,
			sizeof(native), &written);
	}
	case COMPAT_QSEECOM_IOCTL_SEND_CMD_REQ: {
		struct compat_qseecom_send_cmd_req compat;
		struct qseecom_send_cmd_req native = { 0 };

		if (copy_from_user(&compat, argument, sizeof(compat)))
			return -EFAULT;
		native.cmd_req_buf = compat_ptr(compat.cmd_req_buf);
		native.cmd_req_len = compat.cmd_req_len;
		native.resp_buf = compat_ptr(compat.resp_buf);
		native.resp_len = compat.resp_len;
		return qseecom_ioctl_kernel_request(file,
			QSEECOM_IOCTL_SEND_CMD_REQ, &native,
			sizeof(native), &written);
	}
	case COMPAT_QSEECOM_IOCTL_SEND_MODFD_CMD_REQ:
	case COMPAT_QSEECOM_IOCTL_SEND_MODFD_CMD_64_REQ: {
		struct compat_qseecom_send_modfd_cmd_req compat;
		struct qseecom_send_modfd_cmd_req native = { 0 };
		unsigned int native_command, i;

		if (copy_from_user(&compat, argument, sizeof(compat)))
			return -EFAULT;
		native.cmd_req_buf = compat_ptr(compat.cmd_req_buf);
		native.cmd_req_len = compat.cmd_req_len;
		native.resp_buf = compat_ptr(compat.resp_buf);
		native.resp_len = compat.resp_len;
		for (i = 0; i < MAX_ION_FD; i++) {
			native.ifd_data[i].fd = compat.ifd_data[i].fd;
			native.ifd_data[i].cmd_buf_offset = compat.ifd_data[i].cmd_buf_offset;
		}
		native_command = command == COMPAT_QSEECOM_IOCTL_SEND_MODFD_CMD_REQ ?
			QSEECOM_IOCTL_SEND_MODFD_CMD_REQ : QSEECOM_IOCTL_SEND_MODFD_CMD_64_REQ;
		return qseecom_ioctl_kernel_request(file, native_command, &native,
			sizeof(native), &written);
	}
	case COMPAT_QSEECOM_IOCTL_SEND_CMD_SERVICE_REQ: {
		struct compat_qseecom_send_svc_cmd_req compat;
		struct qseecom_send_svc_cmd_req native = { 0 };

		if (copy_from_user(&compat, argument, sizeof(compat)))
			return -EFAULT;
		native.cmd_id = compat.cmd_id;
		native.cmd_req_buf = compat_ptr(compat.cmd_req_buf);
		native.cmd_req_len = compat.cmd_req_len;
		native.resp_buf = compat_ptr(compat.resp_buf);
		native.resp_len = compat.resp_len;
		return qseecom_ioctl_kernel_request(file,
			QSEECOM_IOCTL_SEND_CMD_SERVICE_REQ, &native,
			sizeof(native), &written);
	}
	case COMPAT_QSEECOM_IOCTL_SEND_MODFD_RESP:
	case COMPAT_QSEECOM_IOCTL_SEND_MODFD_RESP_64: {
		struct compat_qseecom_send_modfd_listener_resp compat;
		struct qseecom_send_modfd_listener_resp native = { 0 };
		unsigned int native_command, i;

		if (copy_from_user(&compat, argument, sizeof(compat)))
			return -EFAULT;
		native.resp_buf_ptr = compat_ptr(compat.resp_buf_ptr);
		native.resp_len = compat.resp_len;
		for (i = 0; i < MAX_ION_FD; i++) {
			native.ifd_data[i].fd = compat.ifd_data[i].fd;
			native.ifd_data[i].cmd_buf_offset = compat.ifd_data[i].cmd_buf_offset;
		}
		native_command = command == COMPAT_QSEECOM_IOCTL_SEND_MODFD_RESP ?
			QSEECOM_IOCTL_SEND_MODFD_RESP : QSEECOM_IOCTL_SEND_MODFD_RESP_64;
		return qseecom_ioctl_kernel_request(file, native_command, &native,
			sizeof(native), &written);
	}
	case COMPAT_QSEECOM_QTEEC_IOCTL_CLOSE_SESSION_REQ: {
		struct compat_qseecom_qteec_req compat;
		struct qseecom_qteec_req native = { 0 };

		if (copy_from_user(&compat, argument, sizeof(compat)))
			return -EFAULT;
		native.req_ptr = compat_ptr(compat.req_ptr);
		native.req_len = compat.req_len;
		native.resp_ptr = compat_ptr(compat.resp_ptr);
		native.resp_len = compat.resp_len;
		return qseecom_ioctl_kernel_request(file,
			QSEECOM_QTEEC_IOCTL_CLOSE_SESSION_REQ, &native,
			sizeof(native), &written);
	}
	case COMPAT_QSEECOM_QTEEC_IOCTL_OPEN_SESSION_REQ:
	case COMPAT_QSEECOM_QTEEC_IOCTL_INVOKE_MODFD_CMD_REQ:
	case COMPAT_QSEECOM_QTEEC_IOCTL_REQUEST_CANCELLATION_REQ: {
		struct compat_qseecom_qteec_modfd_req compat;
		struct qseecom_qteec_modfd_req native = { 0 };
		unsigned int native_command, i;

		if (copy_from_user(&compat, argument, sizeof(compat)))
			return -EFAULT;
		native.req_ptr = compat_ptr(compat.req_ptr);
		native.req_len = compat.req_len;
		native.resp_ptr = compat_ptr(compat.resp_ptr);
		native.resp_len = compat.resp_len;
		for (i = 0; i < MAX_ION_FD; i++) {
			native.ifd_data[i].fd = compat.ifd_data[i].fd;
			native.ifd_data[i].cmd_buf_offset = compat.ifd_data[i].cmd_buf_offset;
		}
		if (command == COMPAT_QSEECOM_QTEEC_IOCTL_OPEN_SESSION_REQ)
			native_command = QSEECOM_QTEEC_IOCTL_OPEN_SESSION_REQ;
		else if (command == COMPAT_QSEECOM_QTEEC_IOCTL_INVOKE_MODFD_CMD_REQ)
			native_command = QSEECOM_QTEEC_IOCTL_INVOKE_MODFD_CMD_REQ;
		else
			native_command = QSEECOM_QTEEC_IOCTL_REQUEST_CANCELLATION_REQ;
		return qseecom_ioctl_kernel_request(file, native_command, &native,
			sizeof(native), &written);
	}
	case COMPAT_QSEECOM_IOCTL_MDTP_CIPHER_DIP_REQ: {
		struct compat_qseecom_mdtp_cipher_dip_req compat;
		struct qseecom_mdtp_cipher_dip_req native = { 0 };

		if (copy_from_user(&compat, argument, sizeof(compat)))
			return -EFAULT;
		native.in_buf = compat_ptr(compat.in_buf);
		native.in_buf_size = compat.in_buf_size;
		native.out_buf = compat_ptr(compat.out_buf);
		native.out_buf_size = compat.out_buf_size;
		native.direction = compat.direction;
		return qseecom_ioctl_kernel_request(file,
			QSEECOM_IOCTL_MDTP_CIPHER_DIP_REQ, &native,
			sizeof(native), &written);
	}
	default:
		return -ENOIOCTLCMD;
	}
}

long compat_qseecom_ioctl(struct file *file, unsigned int command,
			 unsigned long argument)
{
	/* These payload layouts and encodings are identical on AArch32/AArch64. */
	switch (command) {
	case QSEECOM_IOCTL_UNREGISTER_LISTENER_REQ:
	case QSEECOM_IOCTL_RECEIVE_REQ:
	case QSEECOM_IOCTL_SEND_RESP_REQ:
	case QSEECOM_IOCTL_UNLOAD_APP_REQ:
	case QSEECOM_IOCTL_PERF_ENABLE_REQ:
	case QSEECOM_IOCTL_PERF_DISABLE_REQ:
	case QSEECOM_IOCTL_UNLOAD_EXTERNAL_ELF_REQ:
	case QSEECOM_IOCTL_LOAD_APP_REQ:
	case QSEECOM_IOCTL_GET_QSEOS_VERSION_REQ:
	case QSEECOM_IOCTL_LOAD_EXTERNAL_ELF_REQ:
	case QSEECOM_IOCTL_APP_LOADED_QUERY_REQ:
	case QSEECOM_IOCTL_SET_BUS_SCALING_REQ:
	case QSEECOM_IOCTL_CREATE_KEY_REQ:
	case QSEECOM_IOCTL_WIPE_KEY_REQ:
	case QSEECOM_IOCTL_UPDATE_KEY_USER_INFO_REQ:
	case QSEECOM_IOCTL_SAVE_PARTITION_HASH_REQ:
	case QSEECOM_IOCTL_IS_ES_ACTIVATED_REQ:
	case QSEECOM_IOCTL_GET_CE_PIPE_INFO:
	case QSEECOM_IOCTL_FREE_CE_PIPE_INFO:
	case QSEECOM_IOCTL_QUERY_CE_PIPE_INFO:
	case QSEECOM_IOCTL_SET_ICE_INFO:
	case QSEECOM_IOCTL_FBE_CLEAR_KEY:
		return qseecom_ioctl_user_request(file, command,
			(unsigned long)compat_ptr(argument));
	default:
		return qseecom_compat_translate(file, command, compat_ptr(argument));
	}
}
