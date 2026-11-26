# SPDX-License-Identifier: GPL-2.0-only
"""Fixed-core resource/PIO C plus RAM boundaries shared by PCIe host tests.

No hardware, real IRQ routing, iATU transaction or concurrency is simulated.
The PIO registry intentionally survives devres release, as the module API does.
"""
from qseecom_test_support import KERNEL, production_function


def declaration(text, signature):
    start = text.index(signature)
    return text[start:text.index('\n};', start) + 3] + '\n'


def window_boundaries():
    resource = (KERNEL / 'kernel/resource.c').read_text()
    pio = (KERNEL / 'lib/logic_pio.c').read_text()
    pci = (KERNEL / 'drivers/pci/pci.c').read_text()
    of = (KERNEL / 'drivers/of/address.c').read_text()
    ext = (KERNEL / 'include/linux/resource_ext.h').read_text()
    code = r'''
#define GFP_ATOMIC 0
#define PCI_IOBASE 0x10000000UL
#define MMIO_UPPER_LIMIT IO_SPACE_LIMIT
#define SZ_64K 0x10000UL
#define LOGIC_PIO_INDIRECT 0
#define LOGIC_PIO_CPU_MMIO 1
#define pr_warn(...) ((void)0)
#define rcu_read_lock() ((void)0)
#define rcu_read_unlock() ((void)0)
#define list_for_each_entry_rcu list_for_each_entry
#define list_add_tail_rcu list_add_tail
#define resource_list_for_each_entry(p,h) list_for_each_entry(p,h,node)
#define resource_list_add_tail(p,h) list_add_tail(&(p)->node,h)
typedef u64 phys_addr_t;
struct logic_pio_hwaddr { struct list_head list; struct fwnode_handle *fwnode;
    resource_size_t hw_start,io_start,size; unsigned long flags; void *ops; };
static struct list_head io_range_list={&io_range_list,&io_range_list};
static struct mutex io_range_mutex={.initialized=true};
static unsigned pio_registrations,request_calls,remap_calls,window_requests,window_maps;
static int pio_error,request_error,request_fail_index=-1,remap_error;
static struct resource ioport_resource={.name="PCI IO",.end=IO_SPACE_LIMIT,.flags=IORESOURCE_IO};
static struct resource iomem_resource={.name="PCI mem",.end=UINT64_MAX,.flags=IORESOURCE_MEM};
static bool in_range(u64 value,u64 start,u64 size) { return value>=start && value-start<size; }
static void resource_list_destroy_entry(struct resource_entry *entry) { list_del(&entry->node);kfree(entry); }
'''
    code += ''.join(production_function(ext, s) for s in (
        'static inline struct resource_entry *\nresource_list_first_type(',))
    code += ''.join(production_function(resource, s) for s in (
        'struct resource_entry *resource_list_create_entry(', 'void resource_list_free(',
        'static struct resource * __request_resource(', 'static int __release_resource('))
    # An injectable API boundary precedes the unchanged core registry body.
    code += production_function(pio, 'int logic_pio_register_range(').replace(
        'int logic_pio_register_range(', 'static int core_logic_pio_register_range(', 1)
    code += r'''
static int logic_pio_register_range(struct logic_pio_hwaddr *range)
{ if(pio_error)return pio_error;int ret=core_logic_pio_register_range(range);if(!ret)pio_registrations++;return ret; }
'''
    code += ''.join(production_function(pio, s) for s in (
        'static struct logic_pio_hwaddr *find_io_range(',
        'resource_size_t logic_pio_to_hwaddr(', 'unsigned long logic_pio_trans_cpuaddr('))
    code += ''.join(production_function(pci, s) for s in (
        'int pci_register_io_range(', 'phys_addr_t pci_pio_to_address(',
        'unsigned long __weak pci_address_to_pio(')).replace('__weak ', '')
    code += production_function(of, 'int of_pci_range_to_resource(')
    code += r'''
static void release_requested_window(void *ptr)
{ struct resource *res=ptr;assert(!window_maps&&res->parent&&window_requests);assert(!__release_resource(res,true));window_requests--;event('R'); }
static int devm_request_resource(struct device *dev,struct resource *root,struct resource *res)
{
    unsigned index=request_calls++;
    if(request_error && (request_fail_index<0 || index==(unsigned)request_fail_index))return request_error;
    if(__request_resource(root,res))return -EBUSY;
    window_requests++;own(dev,DR_ACTION,res,release_requested_window);return 0;
}
'''
    code += production_function((KERNEL / 'drivers/pci/bus.c').read_text(),
                                'int devm_request_pci_bus_resources(')
    code += r'''
static void unmap_io_window(void *ptr)
{ struct resource *res=ptr;assert(resource_type(res)==IORESOURCE_IO&&res->parent&&window_maps);window_maps--;event('I'); }
static int devm_pci_remap_iospace(struct device *dev,const struct resource *res,phys_addr_t address)
{
    remap_calls++;assert(resource_type(res)==IORESOURCE_IO&&res->parent&&IS_ALIGNED(res->start,PAGE_SIZE));
    assert(IS_ALIGNED(address,PAGE_SIZE)&&IS_ALIGNED(resource_size((struct resource *)res),PAGE_SIZE));
    assert(pci_pio_to_address(res->start)==address);
    if(remap_error)return remap_error;
    window_maps++;own(dev,DR_ACTION,(void *)res,unmap_io_window);return 0;
}
static u8 pci_common_swizzle(struct pci_dev *dev,u8 *pin) { assert(dev&&pin);return 0; }
static int of_irq_parse_and_map_pci(const struct pci_dev *dev,u8 slot,u8 pin)
{ assert(dev);return slot+pin; }
static void clear_test_pio_registry(void)
{
    /* Test-process teardown only. No module can unregister this global state. */
    struct logic_pio_hwaddr *p,*next;
    list_for_each_entry_safe(p,next,&io_range_list,list) { list_del(&p->list);kfree(p); }
}
'''
    return code


def core_bar_allocator():
    """Unchanged core selection, allocator/reallocator and BAR assignment C."""
    resource = (KERNEL / 'kernel/resource.c').read_text()
    header = (KERNEL / 'include/linux/ioport.h').read_text()
    bus = (KERNEL / 'drivers/pci/bus.c').read_text()
    setup = (KERNEL / 'drivers/pci/setup-res.c').read_text()
    code = r'''
#define CONFIG_ARCH_DMA_ADDR_T_64BIT 1
#define PCIBIOS_MIN_IO 0x1000
#define PCIBIOS_MIN_MEM 0
#define PCI_BRIDGE_RESOURCES 7
#define PCI_CLASS_BRIDGE_CARDBUS 0x0607
#define pci_info(...) ((void)0)
#define BUG_ON(v) assert(!(v))
#define write_lock(p) ((void)(p))
#define write_unlock(p) ((void)(p))
#define pci_bus_for_each_resource(b,r) \
    for(unsigned ri=0;ri<ARRAY_SIZE((b)->resource) && (((r)=(b)->resource[ri]),true);ri++)
typedef u64 pci_bus_addr_t;
struct pci_bus_region {pci_bus_addr_t start,end;};
static int resource_lock,config_writes;
static struct pci_bus_region pci_32_bit={0,0xffffffffULL},pci_64_bit={0,UINT64_MAX},pci_high={0x100000000ULL,UINT64_MAX};
static void pcibios_resource_to_bus(struct pci_bus *bus,struct pci_bus_region *region,const struct resource *res)
{ (void)bus;region->start=res->start;region->end=res->end; }
static void pcibios_bus_to_resource(struct pci_bus *bus,struct resource *res,const struct pci_bus_region *region)
{ (void)bus;res->start=region->start;res->end=region->end; }
static void arch_remove_reservations(struct resource *res) { (void)res; }
static resource_size_t pcibios_align_resource(void *data,const struct resource *res,resource_size_t size,resource_size_t align)
{ (void)data;(void)size;(void)align;return res->start; }
static const char *pci_resource_name(struct pci_dev *dev,int resno) { (void)dev;(void)resno;return "BAR"; }
static resource_size_t pcibios_retrieve_fw_addr(struct pci_dev *dev,int resno) { (void)dev;(void)resno;return 0; }
static struct pci_dev *pci_upstream_bridge(struct pci_dev *dev) {return dev->bus->self;}
static struct resource *pci_find_parent_resource(struct pci_dev *dev,struct resource *res)
{struct resource *r;pci_bus_for_each_resource(dev->bus,r)if(r&&resource_type(r)==resource_type(res)&&r->start<=res->start&&r->end>=res->end)return r;return NULL;}
static struct resource *request_resource_conflict(struct resource *root,struct resource *res) {return __request_resource(root,res);}
static void pci_update_resource(struct pci_dev *dev,int resno) {assert(dev->resource[resno].parent);config_writes++;}
static unsigned long pci_cardbus_resource_alignment(struct resource *res) {(void)res;assert(0);return 0;}
'''
    code += production_function(header, 'static inline bool resource_contains(')
    code += declaration(resource, 'struct resource_constraint {')
    code += ''.join(production_function(resource, s) for s in (
        'static resource_size_t simple_align_resource(', 'static void resource_clip(',
        'static int __find_resource(', 'static int find_resource(', 'static int reallocate_resource(',
        'int allocate_resource(', 'resource_size_t resource_alignment('))
    code += production_function((KERNEL / 'drivers/pci/pci.h').read_text(),
                                'static inline resource_size_t pci_resource_alignment(')
    code += ''.join(production_function(bus, s) for s in (
        'static void pci_clip_resource_to_region(', 'static int pci_bus_alloc_from_region(',
        'int pci_bus_alloc_resource('))
    code += ''.join(production_function(setup, s) for s in (
        'static int pci_revert_fw_address(', 'static int __pci_assign_resource(',
        'static int _pci_assign_resource(', 'int pci_assign_resource('))
    return code
