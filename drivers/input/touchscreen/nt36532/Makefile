ccflags-y += -DNVT_NO_DISPLAY_NOTIFIER -Wno-undef
ccflags-y += -I$(srctree)/drivers/input/touchscreen/xiaomi

#
# Makefile for the Novatek NT36xxx touchscreen driver.
#

# Each configuration option enables a list of files.

obj-$(CONFIG_TOUCHSCREEN_NT36532_HOSTDL_SPI) += nt36532.o
nt36532-y := nt36xxx.o nt36xxx_fw_update.o nt36xxx_ext_proc.o nt36xxx_mp_ctrlram.o
