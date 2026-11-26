#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production legacy parser/allocator + fixed PCI-core BAR/PIO regression.

RAM-only OF translation, config write, MSI and request/remap boundaries. These
tests do not establish BAR MMIO, interrupt delivery, CNSS firmware or suspend.
"""
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from test_liuqin_pcie_probe import CASES as PROBE_CASES, SOURCE, production_source
from liuqin_pci_window_host_support import core_bar_allocator

LIVE_DT = KERNEL / 'dist/host-radio-qca6490-review-20261123-01/live-radio-tree.dts'

WINDOW_CASES = r'''
static struct fwnode_handle consuming_host;
static void stock_windows(struct device_node *node)
{
    node->name="qcom,pcie";node->full_name="/soc/qcom,pcie@1c00000";node->pna=1;
    const char *compat[]={"qcom,pci-msm"};strings(node,"compatible",compat,1);
    number(node,"#address-cells",3);number(node,"#size-cells",2);
    u32 ranges[]={0x01000000,0,0x60200000,0x60200000,0,0x100000,
                  0x02000000,0,0x60300000,0x60300000,0,0x3d00000};
    words(node,"ranges",ranges,ARRAY_SIZE(ranges));
}
static void consume_pio(unsigned size)
{assert(!pci_register_io_range(&consuming_host,0x10000000,size));}
static void windows_clean(struct msm_pcie_dev_t *dev,unsigned before)
{enum_clean(dev,before);assert(!window_requests&&!window_maps&&!ioport_resource.child&&!iomem_resource.child);}
static void failed_window_enum(struct platform_device *pdev,int error,bool pio_persists)
{
    struct msm_pcie_dev_t *dev=pdev->dev.drvdata;unsigned before=active_devres(&pdev->dev);
    for(unsigned attempt=0;attempt<3;attempt++) {
        unsigned old_frees=bridge_frees;assert(msm_pcie_enumerate(0)==error);
        windows_clean(dev,before);assert(bridge_frees==old_frees+1&&!host_calls);
    }
    assert(pio_persists ? !list_empty(&io_range_list) : list_empty(&io_range_list));
    clear_test_pio_registry();finish(pdev);
}
static void publish_bus_windows(struct pci_host_bridge *bridge,struct pci_bus *bus)
{struct resource_entry *entry;unsigned index=0;resource_list_for_each_entry(entry,&bridge->windows)
    if(resource_type(entry->res)!=IORESOURCE_BUS)bus->resource[index++]=entry->res;}
static void verify_bar(struct pci_host_bridge *bridge,bool bad_flags,bool prefetch)
{
    struct pci_bus bus={0};publish_bus_windows(bridge,&bus);
    struct pci_dev ep={.bus=&bus};struct resource *bar=&ep.resource[0];
    *bar=(struct resource){.name="QCA6490 BAR0",.end=0x1fffff,
        .flags=IORESOURCE_MEM|IORESOURCE_MEM_64|IORESOURCE_SIZEALIGN|(prefetch?IORESOURCE_PREFETCH:0)};
    if(bad_flags)for(unsigned i=0;i<2;i++) {u32 cell=htonl(i?0x02000000:0x01000000);bus.resource[i]->flags=of_bus_default_flags_get_flags(&cell);}
    int ret=pci_assign_resource(&ep,0);
    if(bad_flags) {
        assert(ret==-ENOMEM&&!bar->parent&&(bar->flags&IORESOURCE_UNSET));
        /* Fixed core failed-list reset explains v42 CNSS's second assignment. */
        bar->start=bar->end=bar->flags=0;
        assert(pci_assign_resource(&ep,0)==-EINVAL&&bar->flags==IORESOURCE_UNSET);
        for(unsigned i=0;i<2;i++)bus.resource[i]->flags=i?IORESOURCE_MEM:IORESOURCE_IO;
    } else {
        assert(!ret&&bar->parent&&resource_type(bar)==IORESOURCE_MEM&&(bar->flags&IORESOURCE_MEM_64));
        assert(!(bar->flags&IORESOURCE_UNSET)&&resource_size(bar)==0x200000&&IS_ALIGNED(bar->start,0x200000));
        assert(bar->start>=0x60300000&&bar->end<=0x63ffffff&&bar->start!=0x60300000);
        unsigned writes=config_writes;u64 start=bar->start;
        assert(!pci_assign_resource(&ep,0)&&bar->start==start&&config_writes==writes+1);
        assert(!__release_resource(bar,true));
    }
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *test=argv[1];int n;
    initialize();static struct device_node node;struct platform_device p;fixture(&node,&p,0);stock_windows(&node);
    struct property *ranges=property(&node,"ranges");struct msm_pcie_dev_t *dev=&msm_pcie_dev[0];
    if(!strcmp(test,"core-of-negative-classification")) {
        assert(!of_bus_pci_match(&node)&&of_bus_default_flags_match(&node));
        assert(of_bus_default_flags_get_flags(ranges->value)==0x01000000);
        assert(of_bus_default_flags_get_flags(ranges->value+6)==0x02000000);
        assert(of_bus_pci_get_flags(ranges->value)==IORESOURCE_IO&&of_bus_pci_get_flags(ranges->value+6)==IORESOURCE_MEM);
        node.name="pcie";assert(of_bus_pci_match(&node));
        node.name="qcom,pcie";const char *value[]={"pci"};strings(&node,"device_type",value,1);assert(of_bus_pci_match(&node));
    } else if(!strcmp(test,"stock-12-cell-windows")||!strcmp(test,"stock-nonzero-pio-offset")||
       !strcmp(test,"standard-mem64-bar-assignment")||!strcmp(test,"prefetch-mem64-fallback")||
       !strcmp(test,"negative-raw-flags-no-parent")||!strcmp(test,"parent-two-cells")||
       !strcmp(test,"memory64-window-clears-only-host-mem64")||!strcmp(test,"explicit-zero-root-bus")||
       !strcmp(test,"contiguous-mem-tuples-merged-before-request")||!strcmp(test,"reverse-mem-tuples-merged-before-request")) {
        if(!strcmp(test,"stock-nonzero-pio-offset"))consume_pio(0x200000);
        if(!strcmp(test,"parent-two-cells")){node.pna=2;u32 v[]={0x01000000,0,0x60200000,0,0x60200000,0,0x100000,
            0x02000000,0,0x60300000,0,0x60300000,0,0x3d00000};words(&node,"ranges",v,14);}
        if(!strcmp(test,"memory64-window-clears-only-host-mem64"))ranges->value[node.pna==2?7:6]=htonl(0x03000000);
        if(!strcmp(test,"explicit-zero-root-bus")){u32 v[]={0,127};words(&node,"bus-range",v,2);}
        if(strstr(test,"tuples-merged-before-request")) {
            u32 v[]={0x01000000,0,0x60200000,0x60200000,0,0x100000,
                0x02000000,0,0x60300000,0x60300000,0,0x1d00000,
                0x03000000,0,0x62000000,0x62000000,0,0x2000000};
            if(!strcmp(test,"reverse-mem-tuples-merged-before-request"))for(int i=0;i<6;i++){u32 tmp=v[6+i];v[6+i]=v[12+i];v[12+i]=tmp;}
            words(&node,"ranges",v,18);
        }
        successful_probe(&p);assert(!msm_pcie_enumerate(0)&&dev->enumerated&&!generic_alloc_calls&&legacy_alloc_calls==1);
        struct pci_host_bridge *b=dev->bridge;assert(b->dev.parent==&p.dev&&b->dev.parent->of_node==&node);
        assert(b->swizzle_irq==pci_common_swizzle&&b->map_irq==of_irq_parse_and_map_pci&&list_empty(&b->dma_ranges));
        assert(!of_property_present(&node,"device_type")&&of_property_present(&node,"msi-map")&&dev->lpi_enable&&!msi_calls);
        struct resource_entry *io=resource_list_first_type(&b->windows,IORESOURCE_IO),*mem=resource_list_first_type(&b->windows,IORESOURCE_MEM),
            *bus=resource_list_first_type(&b->windows,IORESOURCE_BUS);
        assert(io&&mem&&bus&&bus->res->start==0&&bus->res->end==(!strcmp(test,"explicit-zero-root-bus")?127:255));
        assert(resource_size(io->res)==0x100000&&pci_pio_to_address(io->res->start)==0x60200000&&pci_pio_to_address(io->res->end)==0x602fffff);
        assert(io->offset==io->res->start-0x60200000&&io->res->start==(!strcmp(test,"stock-nonzero-pio-offset")?0x200000:0));
        assert(mem->res->start==0x60300000&&mem->res->end==0x63ffffff&&mem->res->flags==IORESOURCE_MEM&&!mem->offset);
        if(strstr(test,"tuples-merged-before-request")){assert(entry_alloc_calls==3&&request_calls==2);verify_bar(b,false,false);}
        if(!strcmp(test,"standard-mem64-bar-assignment")||!strcmp(test,"prefetch-mem64-fallback")||!strcmp(test,"negative-raw-flags-no-parent"))
            verify_bar(b,!strcmp(test,"negative-raw-flags-no-parent"),!strcmp(test,"prefetch-mem64-fallback"));
        unsigned calls=host_calls;assert(!msm_pcie_enumerate(0)&&host_calls==calls);
        assert(!msm_pcie_remove(&p));assert(window_maps==0&&window_requests==0&&!ioport_resource.child&&!iomem_resource.child);
        assert(strchr(events,'r')<strchr(events,'I')&&strchr(events,'I')<strchr(events,'R')&&strchr(events,'R')<strchr(events,'F'));
        assert(!list_empty(&io_range_list));clear_test_pio_registry();devres_release_all(&p.dev);no_refs();
    } else if(!strncmp(test,"generic-",8)) {
        if(!strcmp(test,"generic-device-type")){const char *v[]={"pci"};strings(&node,"device_type",v,1);}
        else if(!strcmp(test,"generic-standard-node-name"))node.name="pcie";
        else if(!strcmp(test,"generic-modern-clock-binding"))absent(&node,"max-clock-frequency-hz");
        else if(!strcmp(test,"generic-other-compatible")){const char *v[]={"qcom,new-pcie"};strings(&node,"compatible",v,1);}
        else assert(0);
        /* Allocator entry, not full probe: modern resources belong to their existing parser. */
        dev->pdev=&p;struct pci_host_bridge *b=msm_pcie_alloc_host_bridge(dev);
        assert(!IS_ERR(b)&&generic_alloc_calls==1&&!legacy_alloc_calls&&!request_calls&&!remap_calls&&!pio_registrations);
        devres_release_all(&p.dev);dev->pdev=NULL;no_refs();
    } else if(!strncmp(test,"decode-",7)) {
        struct of_pci_range range;u32 values[]={0x02000000,0,0x60300000,0x60300000,0,0x200000};
        if(!strcmp(test,"decode-prefetch-32"))values[0]=0x42000000;
        else if(!strcmp(test,"decode-prefetch-64"))values[0]=0x43000000;
        else if(!strcmp(test,"decode-config-space-invalid"))values[0]=0;
        else if(!strcmp(test,"decode-prefetch-io-invalid"))values[0]=0x41000000;
        else if(!strcmp(test,"decode-nonidentity-invalid"))values[3]++;
        else if(!strcmp(test,"decode-above-4g-invalid")){node.pna=2;u32 high[]={0x03000000,1,0,1,0,0,0x200000};words(&node,"ranges",high,7);}
        else if(!strcmp(test,"decode-size-overflow-invalid")){values[4]=0xffffffff;values[5]=0xffffffff;}
        else if(!strcmp(test,"decode-zero-size-invalid"))values[5]=0;
        else if(!strcmp(test,"decode-bad-parent-translation")){fault="translate";fault_errno=-EINVAL;}
        else if(!strcmp(test,"decode-end-above-4g-invalid")){values[2]=values[3]=0xfff00000;values[5]=0x200000;}
        else assert(0);
        if(node.pna==1)words(&node,"ranges",values,6);
        int ret=msm_pcie_decode_legacy_range(&node,property(&node,"ranges")->value,node.pna,&range);
        if(!strcmp(test,"decode-prefetch-32"))assert(!ret&&range.flags==(IORESOURCE_MEM|IORESOURCE_PREFETCH));
        else if(!strcmp(test,"decode-prefetch-64"))assert(!ret&&range.flags==(IORESOURCE_MEM|IORESOURCE_MEM_64|IORESOURCE_PREFETCH));
        else if(strstr(test,"nonidentity")||strstr(test,"above-4g"))assert(ret==-ERANGE);
        else assert(ret==-EINVAL);
    } else if(!strcmp(test,"failed-host-stable-pio-retry")||!strcmp(test,"failed-host-orphaned-stack-windows")) {
        successful_probe(&p);unsigned before=active_devres(&p.dev);host_error=-EIO;host_failure_dangling=true;
        host_failure_orphan_windows=!strcmp(test,"failed-host-orphaned-stack-windows");
        for(unsigned i=0;i<3;i++){assert(msm_pcie_enumerate(0)==-EIO);windows_clean(dev,before);assert(pio_registrations==1);}
        host_error=0;assert(!msm_pcie_enumerate(0)&&pio_registrations==1);assert(!msm_pcie_remove(&p));
        clear_test_pio_registry();devres_release_all(&p.dev);no_refs();
    } else if(!strcmp(test,"legacy-bridge-allocation-failure")) {
        successful_probe(&p);unsigned before=active_devres(&p.dev);fail_bridge=true;
        assert(msm_pcie_enumerate(0)==-ENOMEM);windows_clean(dev,before);assert(!bridge_frees&&!host_calls);finish(&p);
    } else if(!strcmp(test,"merge-chain-out-of-order-and-io-index")) {
        u32 v[]={0x02000000,0,0x62000000,0x62000000,0,0x1000000,
                 0x03000000,0,0x60300000,0x60300000,0,0x1d00000,
                 0x02000000,0,0x63000000,0x63000000,0,0x1000000,
                 0x01000000,0,0x60200000,0x60200000,0,0x100000};
        words(&node,"ranges",v,24);successful_probe(&p);assert(!msm_pcie_enumerate(0));
        struct resource_entry *mem=resource_list_first_type(&dev->bridge->windows,IORESOURCE_MEM);
        assert(mem&&mem->res->start==0x60300000&&mem->res->end==0x63ffffff&&request_calls==2&&entry_alloc_calls==3);
        verify_bar(dev->bridge,false,false);assert(!msm_pcie_remove(&p));clear_test_pio_registry();devres_release_all(&p.dev);no_refs();
    } else if(!strcmp(test,"disjoint-memory-windows-not-coalesced")) {
        u32 v[]={0x01000000,0,0x60200000,0x60200000,0,0x100000,
                 0x02000000,0,0x60300000,0x60300000,0,0x1000000,
                 0x02000000,0,0x63000000,0x63000000,0,0x1000000};
        words(&node,"ranges",v,18);successful_probe(&p);assert(!msm_pcie_enumerate(0));
        assert(request_calls==3&&entry_alloc_calls==4);assert(!msm_pcie_remove(&p));clear_test_pio_registry();devres_release_all(&p.dev);no_refs();
    } else {
        bool persistent=false;int expected=-EINVAL;
        if(!strcmp(test,"missing-ranges"))absent(&node,"ranges");
        else if(!strcmp(test,"empty-ranges"))ranges->length=0;
        else if(!strcmp(test,"partial-range-cell"))ranges->length--;
        else if(!strcmp(test,"wrong-child-address-cells"))number(&node,"#address-cells",2);
        else if(!strcmp(test,"wrong-size-cells"))number(&node,"#size-cells",1);
        else if(!strcmp(test,"missing-address-cells"))absent(&node,"#address-cells");
        else if(!strcmp(test,"malformed-address-cells")){property(&node,"#address-cells")->length=1;expected=-EOVERFLOW;}
        else if(!strcmp(test,"unsupported-parent-cells"))node.pna=3;
        else if(!strcmp(test,"too-many-ranges")){ranges->length=17*6*sizeof(u32);expected=-E2BIG;}
        else if(!strcmp(test,"unsupported-dma-ranges")){property(&node,"dma-ranges");expected=-EOPNOTSUPP;}
        else if(!strcmp(test,"overlapping-windows"))ranges->value[8]=ranges->value[9]=htonl(0x60200000);
        else if(!strcmp(test,"second-io-window")){u32 v[]={0x01000000,0,0x50000000,0x50000000,0,0x100000};for(int i=0;i<6;i++)ranges->value[12+i]=htonl(v[i]);ranges->length+=24;}
        else if(!strcmp(test,"no-memory-window")){ranges->length=24;expected=-ENODEV;}
        else if(!strcmp(test,"no-nonprefetch-memory")){ranges->value[6]=htonl(0x42000000);expected=-ENODEV;}
        else if(!strcmp(test,"unaligned-io-base"))ranges->value[2]=ranges->value[3]=htonl(0x60200001);
        else if(!strcmp(test,"unaligned-io-size"))ranges->value[5]=htonl(0x100001);
        else if(!strcmp(test,"invalid-later-tuple-before-pio"))ranges->value[6]=0;
        else if(!strcmp(test,"bus-range-nonzero-root")){u32 v[]={1,255};words(&node,"bus-range",v,2);}
        else if(!strcmp(test,"bus-range-no-endpoint-bus")){u32 v[]={0,0};words(&node,"bus-range",v,2);}
        else if(!strcmp(test,"bus-range-above-255")){u32 v[]={0,256};words(&node,"bus-range",v,2);}
        else if(!strcmp(test,"bus-range-malformed")){u32 v=0;words(&node,"bus-range",&v,1);}
        else if(!strcmp(test,"pio-truncated-full-capacity-rejected")){consume_pio(0xf80000);persistent=true;expected=-ENOSPC;}
        else if(!strcmp(test,"pio-exhaustion-error")){consume_pio(0xff8000);persistent=true;expected=-E2BIG;}
        else if(!strcmp(test,"pio-unaligned-logical-token")){consume_pio(0x100001);persistent=true;}
        else if(!strcmp(test,"pio-registration-error")){pio_error=-EFAULT;expected=-EFAULT;}
        else if(!strcmp(test,"window-io-request-error")){request_error=-EBUSY;request_fail_index=0;expected=-EBUSY;persistent=true;}
        else if(!strcmp(test,"window-mem-request-error")){request_error=-EACCES;expected=-EACCES;persistent=true;}
        else if(!strcmp(test,"io-remap-error")){remap_error=-EIO;expected=-EIO;persistent=true;}
        else if(!strcmp(test,"io-remap-allocation-error")){remap_error=-ENOMEM;expected=-ENOMEM;persistent=true;}
        else if(sscanf(test,"managed-allocation-%d",&n)==1) {
            successful_probe(&p);unsigned before=active_devres(&p.dev);fail_managed_alloc=managed_alloc_calls+n;
            assert(msm_pcie_enumerate(0)==-ENOMEM);windows_clean(dev,before);assert(bridge_frees==1&&!host_calls);
            assert(n==3 ? pio_registrations==1 : !pio_registrations);clear_test_pio_registry();finish(&p);goto done;
        } else if(sscanf(test,"window-entry-allocation-%d",&n)==1) {
            successful_probe(&p);fault="window-entry";fault_errno=-ENOMEM;fault_index=n;
            unsigned before=active_devres(&p.dev);assert(msm_pcie_enumerate(0)==-ENOMEM);windows_clean(dev,before);
            assert(bridge_frees==1&&!host_calls&&(n==0?!pio_registrations:pio_registrations==1));
            clear_test_pio_registry();fault=NULL;finish(&p);goto done;
        } else if(!strcmp(test,"legacy-free-action-failure")) {
            successful_probe(&p);fault="cleanup-action";fault_errno=-ENOMEM;
            unsigned before=active_devres(&p.dev);assert(msm_pcie_enumerate(0)==-ENOMEM);windows_clean(dev,before);
            assert(bridge_frees==1&&!pio_registrations);fault=NULL;finish(&p);goto done;
        } else assert(0);
        successful_probe(&p);
        if(!strcmp(test,"window-mem-request-error")){request_fail_index=request_calls+1;unsigned before=active_devres(&p.dev);
            assert(msm_pcie_enumerate(0)==expected);windows_clean(dev,before);assert(pio_registrations==1);clear_test_pio_registry();finish(&p);}
        else if(!strcmp(test,"window-io-request-error")){request_fail_index=-1;failed_window_enum(&p,expected,persistent);}
        else failed_window_enum(&p,expected,persistent);
    }
done:
    assert(!window_requests&&!window_maps&&!ioport_resource.child&&!iomem_resource.child);no_refs();puts("ok");return 0;
}
'''


class PcieWindowsNativeTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = SOURCE.read_text()
        mainless = production_source(text).removesuffix(PROBE_CASES)
        fixture = PROBE_CASES[:PROBE_CASES.index('int main(')]
        of_text = (KERNEL / 'drivers/of/address.c').read_text()
        of_code = '#define CONFIG_PCI 1\n' + ''.join(production_function(of_text, s) for s in (
            'static unsigned int of_bus_default_flags_get_flags(', 'static unsigned int of_bus_pci_get_flags(',
            'static bool of_node_is_pcie(', 'static int of_bus_pci_match(', 'static int of_bus_default_flags_match('))
        cls.compile(mainless + core_bar_allocator() + of_code + fixture + WINDOW_CASES,
                    'liuqin-pci-windows-', extra_flags=('-fno-pie', '-no-pie'))


class PcieWindowsSourceGuards(unittest.TestCase):
    def test_exact_original_rc0_ranges_no_device_type(self):
        text = LIVE_DT.read_text()
        rc0 = text[text.index('pcie0: qcom,pcie@1c00000 {'):text.index('\n\t\tpcie0_msi:')]
        cells = re.search(r'\branges = <([^>]+)>;', rc0).group(1).split()
        self.assertEqual([int(v, 0) for v in cells], [0x1000000, 0, 0x60200000, 0x60200000, 0, 0x100000,
                                                   0x2000000, 0, 0x60300000, 0x60300000, 0, 0x3d00000])
        self.assertNotIn('device_type', rc0)
        self.assertNotIn('dma-ranges', rc0)

    def test_generic_allocator_not_used_after_private_parser(self):
        body = production_function(SOURCE.read_text(), 'static struct pci_host_bridge *msm_pcie_alloc_host_bridge(')
        self.assertEqual(body.count('devm_pci_alloc_host_bridge('), 1)
        self.assertLess(body.index('bridge->dev.parent = pdev'), body.index('msm_pcie_parse_legacy_windows('))
        self.assertLess(body.index('devm_add_action_or_reset('), body.index('msm_pcie_parse_legacy_windows('))
        self.assertNotIn('devm_of_pci_bridge_init(', body)

    def test_no_core_or_dt_patch_and_no_hand_assigned_bar(self):
        text = SOURCE.read_text()
        private = text[text.index('static bool msm_pcie_needs_legacy_windows('):text.index('int msm_pcie_enumerate(')]
        for bad in ('0x60300000', '0x60200000', 'device_type =', 'of_update_property', 'pci=realloc',
                    'logic_pio_unregister_range', 'pci_register_io_range('):
            self.assertNotIn(bad, private)

    def test_host_registration_error_precedes_window_coalescing(self):
        text = (KERNEL / 'drivers/pci/probe.c').read_text()
        register = production_function(text, 'static int pci_register_host_bridge(')
        coalesce = register.index('/* Coalesce contiguous windows */')
        for call in ('device_add(&bridge->dev)', 'device_register(&bus->dev)'):
            self.assertLess(register.index(call), coalesce)
        self.assertIn('if (err)\n\t\tgoto free;', register[:coalesce])
        host = production_function(text, 'int pci_host_probe(')
        self.assertEqual(host.count('return ret;'), 1)
        self.assertLess(host.index('return ret;'), host.index('pci_assign_unassigned_root_bus_resources'))
        wrapper = production_function(SOURCE.read_text(), 'static int msm_pcie_probe_host_bridge(')
        self.assertLess(wrapper.index('windows[count++] = entry'), wrapper.index('ret = pci_host_probe('))
        self.assertNotIn('list_del', wrapper)

    def test_memory_tuple_coalescing_precedes_managed_resource_requests(self):
        text = SOURCE.read_text()
        parser = production_function(text, 'static int msm_pcie_parse_legacy_windows(')
        self.assertLess(parser.index('msm_pcie_merge_legacy_windows('), parser.index('msm_pcie_add_window('))
        self.assertLess(parser.index('msm_pcie_add_window('), parser.index('devm_request_pci_bus_resources('))


NAMES = ('core-of-negative-classification', 'stock-12-cell-windows', 'stock-nonzero-pio-offset', 'standard-mem64-bar-assignment',
         'prefetch-mem64-fallback', 'negative-raw-flags-no-parent', 'parent-two-cells',
         'memory64-window-clears-only-host-mem64', 'explicit-zero-root-bus',
         'contiguous-mem-tuples-merged-before-request', 'reverse-mem-tuples-merged-before-request',
         'merge-chain-out-of-order-and-io-index', 'disjoint-memory-windows-not-coalesced',
         'generic-device-type', 'generic-standard-node-name', 'generic-modern-clock-binding',
         'generic-other-compatible', 'decode-prefetch-32', 'decode-prefetch-64',
         'decode-config-space-invalid', 'decode-prefetch-io-invalid', 'decode-nonidentity-invalid',
         'decode-above-4g-invalid', 'decode-size-overflow-invalid', 'decode-zero-size-invalid',
         'decode-bad-parent-translation', 'decode-end-above-4g-invalid', 'failed-host-stable-pio-retry',
         'failed-host-orphaned-stack-windows',
         'legacy-bridge-allocation-failure', 'missing-ranges', 'empty-ranges', 'partial-range-cell',
         'wrong-child-address-cells', 'wrong-size-cells', 'missing-address-cells',
         'malformed-address-cells', 'unsupported-parent-cells', 'too-many-ranges',
         'unsupported-dma-ranges', 'overlapping-windows', 'second-io-window',
         'no-memory-window', 'no-nonprefetch-memory', 'unaligned-io-base', 'unaligned-io-size',
         'invalid-later-tuple-before-pio', 'bus-range-nonzero-root', 'bus-range-no-endpoint-bus',
         'bus-range-above-255', 'bus-range-malformed', 'pio-truncated-full-capacity-rejected',
         'pio-exhaustion-error', 'pio-unaligned-logical-token', 'pio-registration-error', 'window-io-request-error',
         'window-mem-request-error', 'io-remap-error', 'io-remap-allocation-error', 'legacy-free-action-failure')
NAMES += tuple(f'managed-allocation-{i}' for i in range(4))
NAMES += tuple(f'window-entry-allocation-{i}' for i in range(3))
for _case in NAMES:
    setattr(PcieWindowsNativeTests, 'test_' + _case.replace('-', '_'), lambda self, case=_case: self.check(case))

if __name__ == '__main__':
    unittest.main()
