#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production native/compat request boundaries with synthetic addresses only."""
from pathlib import Path
import re
import unittest

from test_geni_binding import function_source
from qseecom_test_support import DRIVER, KERNEL, NativeTest, wire_headers, without_includes

SHIM = r"""
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
struct file { int unused; };
static struct file file;
static int read_fault, write_fault, read_calls, write_calls, dispatches;
static unsigned int last_command;
static size_t last_size;
static void *last_user, *compat_argument;
static int dispatched_error;
static unsigned char last_payload[256];
static void *compat_ptr(unsigned long value)
{
    uint32_t pointer = (uint32_t)value;
    return pointer == 0x12340000 && compat_argument ? compat_argument : (void *)(uintptr_t)pointer;
}
static size_t copy_from_user(void *dst, const void *src, size_t size)
{
    read_calls++;
    if (read_fault || !src) return size;
    memcpy(dst, src, size); return 0;
}
static size_t copy_to_user(void *dst, const void *src, size_t size)
{
    write_calls++;
    if (write_fault || !dst) return size;
    memcpy(dst, src, size); return 0;
}
"""

DISPATCH = r"""
long qseecom_ioctl_kernel_request(struct file *input, unsigned int command,
                                  void *buffer, size_t size, bool *written)
{
    assert(input == &file && buffer && written && size == _IOC_SIZE(command));
    assert(size <= sizeof(last_payload));
    dispatches++; last_command = command; last_size = size;
    memcpy(last_payload, buffer, size); *written = false;
    return dispatched_error;
}
long qseecom_ioctl_user_request(struct file *input, unsigned int command,
                                unsigned long argument)
{
    assert(input == &file);
    dispatches++; last_command = command; last_user = (void *)argument;
    return dispatched_error;
}
static void reset_case(void)
{
    read_calls = write_calls = dispatches = 0;
    last_command = 0; last_size = 0; last_user = NULL;
    memset(last_payload, 0xff, sizeof(last_payload));
}
"""

CASES = r"""
#define TRANSLATE(input, expected, compat_cmd, native_cmd) do { \
    reset_case(); \
    assert(qseecom_compat_translate(&file, compat_cmd, &(input)) == dispatched_error); \
    assert(read_calls == 1 && dispatches == 1 && !write_calls); \
    assert(last_command == native_cmd && last_size == sizeof(expected)); \
    assert(!memcmp(last_payload, &(expected), sizeof(expected))); \
} while (0)
int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "tagged-copy")) {
        unsigned char kernel[16] = {1}, user[16] = {2}, out[16] = {3};
        struct qseecom_ioctl_request request = {.kernel=kernel, .size=16};
        assert(qseecom_request_read(out, &request, 16) == 0 && out[0] == 1 && !read_calls);
        out[0] = 4;
        assert(qseecom_request_write(&request, out, 16) == 0 && kernel[0] == 4 && request.written && !write_calls);
        request = (struct qseecom_ioctl_request){.user=user, .size=16};
        assert(qseecom_request_read(out, &request, 16) == 0 && out[0] == 2 && read_calls == 1);
        out[0] = 5;
        assert(qseecom_request_write(&request, out, 16) == 0 && user[0] == 5 && write_calls == 1);
    } else if (!strcmp(argv[1], "tagged-errors")) {
        unsigned char buffer[8] = {0};
        struct qseecom_ioctl_request request = {.kernel=buffer, .user=buffer, .size=8};
        assert(qseecom_request_read(buffer, &request, 8) == -EINVAL);
        assert(qseecom_request_write(&request, buffer, 8) == -EINVAL && !request.written);
        request = (struct qseecom_ioctl_request){.user=buffer, .size=8};
        read_fault = write_fault = 1;
        assert(qseecom_request_read(buffer, &request, 8) == -EFAULT);
        assert(qseecom_request_write(&request, buffer, 8) == -EFAULT && !request.written);
        assert(qseecom_request_read(buffer, &request, 9) == -EINVAL);
        assert(qseecom_request_write(NULL, buffer, 8) == -EINVAL);
    } else if (!strcmp(argv[1], "listener-and-mem")) {
        struct compat_qseecom_register_listener_req input = {0x2000,-17,0xf1234500,4096};
        struct qseecom_register_listener_req expected; memset(&expected, 0, sizeof(expected));
        expected.listener_id=0x2000; expected.ifd_data_fd=-17;
        expected.virt_sb_base=(void *)(uintptr_t)0xf1234500; expected.sb_size=4096;
        TRANSLATE(input,expected,COMPAT_QSEECOM_IOCTL_REGISTER_LISTENER_REQ,QSEECOM_IOCTL_REGISTER_LISTENER_REQ);
        struct compat_qseecom_set_sb_mem_param_req mem = {-9,0x81234000,2048};
        struct qseecom_set_sb_mem_param_req native; memset(&native,0,sizeof(native));
        native.ifd_data_fd=-9; native.virt_sb_base=(void *)(uintptr_t)0x81234000; native.sb_len=2048;
        TRANSLATE(mem,native,COMPAT_QSEECOM_IOCTL_SET_MEM_PARAM_REQ,QSEECOM_IOCTL_SET_MEM_PARAM_REQ);
    } else if (!strcmp(argv[1], "send")) {
        struct compat_qseecom_send_cmd_req input = {0xf1110000,64,0xe2220000,32};
        struct qseecom_send_cmd_req expected; memset(&expected,0,sizeof(expected));
        expected.cmd_req_buf=(void *)(uintptr_t)input.cmd_req_buf; expected.cmd_req_len=64;
        expected.resp_buf=(void *)(uintptr_t)input.resp_buf; expected.resp_len=32;
        TRANSLATE(input,expected,COMPAT_QSEECOM_IOCTL_SEND_CMD_REQ,QSEECOM_IOCTL_SEND_CMD_REQ);
        struct compat_qseecom_send_svc_cmd_req service = {0x1b,0xf1110000,64,0xe2220000,32};
        struct qseecom_send_svc_cmd_req native; memset(&native,0,sizeof(native));
        native.cmd_id=0x1b; native.cmd_req_buf=expected.cmd_req_buf; native.cmd_req_len=64;
        native.resp_buf=expected.resp_buf; native.resp_len=32;
        TRANSLATE(service,native,COMPAT_QSEECOM_IOCTL_SEND_CMD_SERVICE_REQ,QSEECOM_IOCTL_SEND_CMD_SERVICE_REQ);
    } else if (!strcmp(argv[1], "modfd")) {
        struct compat_qseecom_send_modfd_cmd_req input = {.cmd_req_buf=0xf1110000,.cmd_req_len=64,.resp_buf=0xe2220000,.resp_len=32};
        struct qseecom_send_modfd_cmd_req expected; memset(&expected,0,sizeof(expected));
        expected.cmd_req_buf=(void *)(uintptr_t)input.cmd_req_buf; expected.cmd_req_len=64;
        expected.resp_buf=(void *)(uintptr_t)input.resp_buf; expected.resp_len=32;
        for (int i=0;i<4;i++) { input.ifd_data[i].fd=expected.ifd_data[i].fd=i-1;
            input.ifd_data[i].cmd_buf_offset=expected.ifd_data[i].cmd_buf_offset=0x80000000U+i; }
        TRANSLATE(input,expected,COMPAT_QSEECOM_IOCTL_SEND_MODFD_CMD_REQ,QSEECOM_IOCTL_SEND_MODFD_CMD_REQ);
        TRANSLATE(input,expected,COMPAT_QSEECOM_IOCTL_SEND_MODFD_CMD_64_REQ,QSEECOM_IOCTL_SEND_MODFD_CMD_64_REQ);
        struct compat_qseecom_send_modfd_listener_resp response = {.resp_buf_ptr=0xe2220000,.resp_len=32};
        struct qseecom_send_modfd_listener_resp native; memset(&native,0,sizeof(native));
        native.resp_buf_ptr=expected.resp_buf; native.resp_len=32;
        for (int i=0;i<4;i++) { response.ifd_data[i]=input.ifd_data[i]; native.ifd_data[i]=expected.ifd_data[i]; }
        TRANSLATE(response,native,COMPAT_QSEECOM_IOCTL_SEND_MODFD_RESP,QSEECOM_IOCTL_SEND_MODFD_RESP);
        TRANSLATE(response,native,COMPAT_QSEECOM_IOCTL_SEND_MODFD_RESP_64,QSEECOM_IOCTL_SEND_MODFD_RESP_64);
    } else if (!strcmp(argv[1], "qteec-and-mdtp")) {
        struct compat_qseecom_qteec_req input = {0xf1110000,64,0xe2220000,32};
        struct qseecom_qteec_req expected; memset(&expected,0,sizeof(expected));
        expected.req_ptr=(void *)(uintptr_t)input.req_ptr; expected.req_len=64;
        expected.resp_ptr=(void *)(uintptr_t)input.resp_ptr; expected.resp_len=32;
        TRANSLATE(input,expected,COMPAT_QSEECOM_QTEEC_IOCTL_CLOSE_SESSION_REQ,QSEECOM_QTEEC_IOCTL_CLOSE_SESSION_REQ);
        struct compat_qseecom_qteec_modfd_req modfd = {.req_ptr=0xf1110000,.req_len=64,.resp_ptr=0xe2220000,.resp_len=32};
        struct qseecom_qteec_modfd_req native; memset(&native,0,sizeof(native));
        native.req_ptr=expected.req_ptr; native.req_len=64; native.resp_ptr=expected.resp_ptr; native.resp_len=32;
        for (int i=0;i<4;i++) { modfd.ifd_data[i].fd=native.ifd_data[i].fd=i-1;
            modfd.ifd_data[i].cmd_buf_offset=native.ifd_data[i].cmd_buf_offset=12*i; }
        TRANSLATE(modfd,native,COMPAT_QSEECOM_QTEEC_IOCTL_OPEN_SESSION_REQ,QSEECOM_QTEEC_IOCTL_OPEN_SESSION_REQ);
        TRANSLATE(modfd,native,COMPAT_QSEECOM_QTEEC_IOCTL_INVOKE_MODFD_CMD_REQ,QSEECOM_QTEEC_IOCTL_INVOKE_MODFD_CMD_REQ);
        TRANSLATE(modfd,native,COMPAT_QSEECOM_QTEEC_IOCTL_REQUEST_CANCELLATION_REQ,QSEECOM_QTEEC_IOCTL_REQUEST_CANCELLATION_REQ);
        struct compat_qseecom_mdtp_cipher_dip_req cipher = {0xf1110000,128,0xe2220000,256,1};
        struct qseecom_mdtp_cipher_dip_req dip; memset(&dip,0,sizeof(dip));
        dip.in_buf=expected.req_ptr; dip.in_buf_size=128; dip.out_buf=expected.resp_ptr; dip.out_buf_size=256; dip.direction=1;
        TRANSLATE(cipher,dip,COMPAT_QSEECOM_IOCTL_MDTP_CIPHER_DIP_REQ,QSEECOM_IOCTL_MDTP_CIPHER_DIP_REQ);
    } else if (!strcmp(argv[1], "copy-faults-and-errors")) {
        const unsigned int cmds[] = {COMPAT_QSEECOM_IOCTL_REGISTER_LISTENER_REQ,COMPAT_QSEECOM_IOCTL_SET_MEM_PARAM_REQ,
          COMPAT_QSEECOM_IOCTL_SEND_CMD_REQ,COMPAT_QSEECOM_IOCTL_SEND_MODFD_CMD_REQ,COMPAT_QSEECOM_IOCTL_SEND_MODFD_CMD_64_REQ,
          COMPAT_QSEECOM_IOCTL_SEND_CMD_SERVICE_REQ,COMPAT_QSEECOM_IOCTL_SEND_MODFD_RESP,COMPAT_QSEECOM_IOCTL_SEND_MODFD_RESP_64,
          COMPAT_QSEECOM_QTEEC_IOCTL_CLOSE_SESSION_REQ,COMPAT_QSEECOM_QTEEC_IOCTL_OPEN_SESSION_REQ,
          COMPAT_QSEECOM_QTEEC_IOCTL_INVOKE_MODFD_CMD_REQ,COMPAT_QSEECOM_QTEEC_IOCTL_REQUEST_CANCELLATION_REQ,COMPAT_QSEECOM_IOCTL_MDTP_CIPHER_DIP_REQ};
        unsigned char input[256]={0}; read_fault=1;
        for(size_t i=0;i<sizeof(cmds)/sizeof(*cmds);i++) { reset_case();
            assert(qseecom_compat_translate(&file,cmds[i],input)==-EFAULT && !dispatches && read_calls==1); }
        read_fault=0; dispatched_error=-ENODEV;
        struct compat_qseecom_send_cmd_req cmd={0xf1110000,64,0xe2220000,32};
        assert(qseecom_compat_translate(&file,COMPAT_QSEECOM_IOCTL_SEND_CMD_REQ,&cmd)==-ENODEV);
    } else if (!strcmp(argv[1], "passthrough-and-unknown")) {
        const unsigned int cmds[]={QSEECOM_IOCTL_UNREGISTER_LISTENER_REQ,QSEECOM_IOCTL_RECEIVE_REQ,QSEECOM_IOCTL_SEND_RESP_REQ,
          QSEECOM_IOCTL_UNLOAD_APP_REQ,QSEECOM_IOCTL_PERF_ENABLE_REQ,QSEECOM_IOCTL_PERF_DISABLE_REQ,QSEECOM_IOCTL_UNLOAD_EXTERNAL_ELF_REQ,
          QSEECOM_IOCTL_LOAD_APP_REQ,QSEECOM_IOCTL_GET_QSEOS_VERSION_REQ,QSEECOM_IOCTL_LOAD_EXTERNAL_ELF_REQ,QSEECOM_IOCTL_APP_LOADED_QUERY_REQ,
          QSEECOM_IOCTL_SET_BUS_SCALING_REQ,QSEECOM_IOCTL_CREATE_KEY_REQ,QSEECOM_IOCTL_WIPE_KEY_REQ,QSEECOM_IOCTL_UPDATE_KEY_USER_INFO_REQ,
          QSEECOM_IOCTL_SAVE_PARTITION_HASH_REQ,QSEECOM_IOCTL_IS_ES_ACTIVATED_REQ,QSEECOM_IOCTL_GET_CE_PIPE_INFO,
          QSEECOM_IOCTL_FREE_CE_PIPE_INFO,QSEECOM_IOCTL_QUERY_CE_PIPE_INFO,QSEECOM_IOCTL_SET_ICE_INFO,QSEECOM_IOCTL_FBE_CLEAR_KEY};
        unsigned char user[256]={0}; compat_argument=user; dispatched_error=-EOPNOTSUPP;
        for(size_t i=0;i<sizeof(cmds)/sizeof(*cmds);i++) { reset_case();
            assert(compat_qseecom_ioctl(&file,cmds[i],0xdeadbeef12340000UL)==-EOPNOTSUPP);
            assert(dispatches==1 && !read_calls && last_user==user && last_command==cmds[i]); }
        reset_case();
        assert(compat_qseecom_ioctl(&file,QSEECOM_IOCTL_SEND_CMD_REQ,0x12340000)==-ENOIOCTLCMD);
        assert(compat_qseecom_ioctl(&file,COMPAT_QSEECOM_IOCTL_SEND_CMD_REQ^0x40000000,0x12340000)==-ENOIOCTLCMD);
        assert(!dispatches && !read_calls);
    } else assert(!"unknown case");
    puts("ok"); return 0;
}
"""


class QseecomRequestTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        request = without_includes((DRIVER / "qseecom_request.h").read_text())
        compat = without_includes((DRIVER / "qseecom_compat.c").read_text())
        cls.compile(wire_headers() + SHIM + request + DISPATCH + compat + CASES,
                    "liuqin-qsee-request-")

    def test_tagged_native_user_and_kernel_requests_keep_copy_boundaries(self): self.check("tagged-copy")
    def test_size_tag_uaccess_errors_and_output_flag_are_real(self): self.check("tagged-errors")
    def test_listener_and_shared_mem_preserve_high_pointers_signed_fds(self): self.check("listener-and-mem")
    def test_command_and_service_pointers_are_zero_extended_not_dereferenced(self): self.check("send")
    def test_all_modfd_entries_and_response_variants_are_translated(self): self.check("modfd")
    def test_qteec_and_mdtp_layouts_are_explicitly_converted(self): self.check("qteec-and-mdtp")
    def test_every_copy_fault_stops_before_dispatch_and_firmware_error_is_preserved(self): self.check("copy-faults-and-errors")
    def test_same_layout_passthrough_uses_uaccess_and_unknown_encodings_fail(self): self.check("passthrough-and-unknown")

    def test_no_task_bitness_copy_bypass_or_removed_compat_stack_allocation(self):
        body = (DRIVER / "qseecom_compat.c").read_text() + (DRIVER / "qseecom_request.h").read_text()
        for call in ("memmove(", "is_compat_task()", "set_fs(", "compat_alloc_user_space(", "copy_in_user("):
            self.assertNotIn(call, body)
        source = (DRIVER / "qseecom.c").read_text()
        self.assertNotRegex(source, r"copy_(?:from|to)_user\([^;]*\bargp\b")
        self.assertIn("copy_from_user(tzbufin", source)
        self.assertIn("copy_to_user((void __user *)req.out_buf", source)
        kernel_entry = function_source(source, "long qseecom_ioctl_kernel_request(")
        self.assertIn("size != _IOC_SIZE(command)", kernel_entry)
        self.assertNotIn("EXPORT_SYMBOL", kernel_entry)
        self.assertIn(".user = (void __user *)argument", function_source(source, "long qseecom_ioctl_user_request("))


if __name__ == "__main__":
    unittest.main()
