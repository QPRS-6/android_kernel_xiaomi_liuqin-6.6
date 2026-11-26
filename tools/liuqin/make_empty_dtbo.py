import struct

# A valid dt_table with zero entries: the bootloader finds no overlay for this
# board and (hopefully) boots with the base dtb alone.
hdr = b"\xd7\xb7\xab\x1e"          # magic, stored big endian
hdr += struct.pack(">I", 4096)     # total_size (page padded)
hdr += struct.pack(">I", 32)       # header_size
hdr += struct.pack(">I", 32)       # entry_size
hdr += struct.pack(">I", 0)        # entry_count
hdr += struct.pack(">I", 32)       # entries_offset
hdr += struct.pack(">I", 4096)     # page_size
hdr += struct.pack(">I", 0)        # version

data = hdr.ljust(4096, b"\x00")
with open("dtbo.empty.img", "wb") as f:
    f.write(data)
print("wrote dtbo.empty.img:", len(data), "bytes")
