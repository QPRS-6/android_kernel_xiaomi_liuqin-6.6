#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only execution of the current camera ICC adapter's production C.

Allocation, device/refcount, OF/refcount and ICC operations are tracked OS
doubles. The public ICC name-dispatch body is tested separately; provider
discovery, real DT parsing, hardware votes and camera operation are not tested.
Update/unregister tests use valid registered handles, as their C requires.
"""
import hashlib
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from test_audio_api_semantics import declaration, macro

CAMERA = (KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6"
          / "qcom/opensource/camera-kernel/drivers/cam_utils")
ICC = CAMERA / "cam_soc_icc.c"
BUS_HEADER = CAMERA / "cam_soc_bus.h"
ICC_HEADER = KERNEL / "include/linux/interconnect.h"
ICC_CORE = KERNEL / "drivers/interconnect/core.c"
PROVENANCE = {}

FUNCTIONS = (
    "static void cam_soc_icc_device_release(",
    "int cam_soc_bus_client_update_request(",
    "int cam_soc_bus_client_update_bw(",
    "int cam_soc_bus_client_register(",
    "void cam_soc_bus_client_unregister(",
)

PRIMITIVES = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define GFP_KERNEL 0
#define EPROBE_DEFER 517
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define CAM_ERR(...) ((void)0)
#define CAM_DBG(...) ((void)0)
struct device_node {
    const char *name;
    unsigned refs, gets, releases, caller_puts;
};
struct device {
    struct device_node *of_node;
    struct device *parent;
    void (*release)(struct device *);
    char *name;
    unsigned refs;
    bool initialized;
};
struct platform_device { struct device dev; };
struct icc_path {
    struct device *consumer;
    struct device_node *node;
    const char *name;
    unsigned gets, puts, attempts;
    uint32_t avg, peak;
    bool live;
};
'''

BOUNDARIES = r'''
static void cam_soc_icc_device_release(struct device *dev);
static void parent_release(struct device *dev);
static struct device_node platform_node = {.name = "cpas-platform", .refs = 1};
static struct device_node child_nodes[2] = {
    {.name = "cpas-mnoc-hf-child", .refs = 1},
    {.name = "cpas-mnoc-sf-child", .refs = 1},
};
static struct platform_device platform = {.dev = {
    .of_node = &platform_node, .name = "ac30000.cpas", .refs = 1,
    .initialized = true, .release = parent_release,
}};
static struct cam_soc_bus_client_common_data common[2] = {
    {.name = "camera-mnoc-hf", .src_id = 0x12345678, .dst_id = 0x87654321,
     .num_usecases = 3, .bw_pair = {
        [0] = {.ab = 0, .ib = 0},
        [1] = {.ab = 9876543217ULL, .ib = 123456789012ULL},
        [2] = {.ab = 999, .ib = 1001},
        [7] = {.ab = 8765432999ULL, .ib = 2345678999ULL},
     }},
    {.name = "camera-mnoc-sf", .src_id = 0x0badcafe, .dst_id = 0x00abcdef,
     .num_usecases = 2, .bw_pair = {
        [0] = {.ab = 0, .ib = 0},
        [1] = {.ab = 7654321999ULL, .ib = 8765432999ULL},
     }},
};
struct allocation_record {
    uintptr_t address;
    size_t size;
    char kind;
    unsigned frees;
    bool live;
};
struct consumer_record {
    struct device *dev;
    struct device_node *node;
    struct device *parent;
    unsigned index, refs, gets, puts, releases, node_puts, parent_puts;
    unsigned data_frees, name_allocs, name_frees, lookup_calls;
    bool live;
};
struct vote_record {
    struct icc_path *path;
    uint32_t avg, peak;
    int result;
};
static struct allocation_record allocations[32];
static struct consumer_record consumers[16];
static struct icc_path paths[16];
static struct vote_record votes[64];
static unsigned allocation_count, consumer_count, path_count, vote_count;
static unsigned allocation_attempts, fail_allocation_at, name_calls;
static unsigned parent_gets, parent_puts, parent_caller_puts, parent_releases;
static unsigned lookup_calls, path_puts, name_allocations, name_frees;
static unsigned fail_vote_at;
static int name_error, lookup_error, vote_error;
static bool lookup_null, registering;
static unsigned registering_index;
static void **publish_slot;
static struct consumer_record *releasing;
static char events[512];
static unsigned event_count;
static int sentinel;

static void original_node_unchanged(void)
{
    assert(platform.dev.of_node == &platform_node);
    assert(platform_node.refs == 1 && !platform_node.gets);
    assert(!platform_node.releases && !platform_node.caller_puts);
    if (registering) {
        assert(publish_slot && !*publish_slot);
    }
}

static void event(char operation)
{
    original_node_unchanged();
    assert(event_count + 1 < sizeof(events));
    events[event_count++] = operation;
    events[event_count] = '\0';
}

static struct allocation_record *allocation_for(void *pointer)
{
    for (unsigned i = 0; i < allocation_count; ++i)
        if (allocations[i].live && allocations[i].address == (uintptr_t)pointer)
            return &allocations[i];
    assert(!"unknown or already freed allocation");
    return NULL;
}

static struct consumer_record *consumer_for(struct device *dev)
{
    for (unsigned i = 0; i < consumer_count; ++i)
        if (consumers[i].live && consumers[i].dev == dev)
            return &consumers[i];
    assert(!"unknown or released consumer device");
    return NULL;
}

static void *kzalloc(size_t size, int flags)
{
    assert(registering && flags == GFP_KERNEL);
    char kind = size == sizeof(struct cam_soc_bus_client) ? 'a' : 'b';
    assert(kind == 'a' || size == sizeof(struct cam_soc_bus_client_data));
    event(kind);
    if (++allocation_attempts == fail_allocation_at)
        return NULL;
    assert(allocation_count < ARRAY_SIZE(allocations));
    void *pointer = calloc(1, size);
    assert(pointer);
    allocations[allocation_count++] = (struct allocation_record) {
        .address = (uintptr_t)pointer, .size = size, .kind = kind, .live = true,
    };
    return pointer;
}

static void kfree(void *pointer)
{
    assert(pointer);
    struct allocation_record *allocation = allocation_for(pointer);
    if (allocation->kind == 'b') {
        struct cam_soc_bus_client_data *data = pointer;
        struct consumer_record *record = consumer_for(&data->icc_dev);
        assert(releasing == record && record->releases == 1 && !record->refs);
        assert(record->node_puts == 1 && record->parent_puts == 1);
        assert(data->icc_dev.refs == 0);
        for (unsigned i = 0; i < path_count; ++i)
            assert(!paths[i].live || paths[i].consumer != record->dev);
        record->data_frees++;
        record->live = false;
        event('B');
    } else {
        struct cam_soc_bus_client *client = pointer;
        assert(!client->client_data);
        event('A');
    }
    assert(!allocation->frees);
    allocation->frees++;
    allocation->live = false;
    free(pointer);
}

static void device_initialize(struct device *dev)
{
    struct cam_soc_bus_client_data *data =
        container_of(dev, struct cam_soc_bus_client_data, icc_dev);
    assert(registering && allocation_for(data)->kind == 'b');
    assert(!dev->initialized && !dev->refs && !dev->parent && !dev->of_node);
    assert(!dev->release && !dev->name && consumer_count < ARRAY_SIZE(consumers));
    event('i');
    dev->initialized = true;
    dev->refs = 1;
    consumers[consumer_count++] = (struct consumer_record) {
        .dev = dev, .node = &child_nodes[registering_index],
        .parent = &platform.dev, .index = registering_index, .refs = 1,
        .live = true,
    };
}

static struct device *get_device(struct device *dev)
{
    assert(dev && dev->initialized && dev->refs);
    if (dev == &platform.dev) {
        assert(registering);
        parent_gets++;
        event('g');
    } else {
        assert(!registering);
        struct consumer_record *record = consumer_for(dev);
        record->gets++;
        record->refs++;
        event('e');
    }
    dev->refs++;
    return dev;
}

static struct device_node *of_node_get(struct device_node *node)
{
    assert(registering && node == &child_nodes[registering_index] && node->refs);
    node->gets++;
    node->refs++;
    event('n');
    return node;
}

static void of_node_put(struct device_node *node)
{
    assert(node && node->refs && node != &platform_node);
    if (releasing) {
        assert(node == releasing->node && !releasing->node_puts);
        releasing->node_puts++;
        node->releases++;
        event('N');
    } else {
        assert(!registering && node->gets > node->releases && !node->caller_puts);
        node->caller_puts++;
        event('t');
    }
    node->refs--;
}

static const char *dev_name(const struct device *dev)
{
    original_node_unchanged();
    assert(dev == &platform.dev && dev->initialized && dev->refs && dev->name);
    return dev->name;
}

static int dev_set_name(struct device *dev, const char *format, ...)
{
    struct consumer_record *record = consumer_for(dev);
    assert(registering && dev->initialized && dev->refs == 1 && !dev->name);
    assert(dev->parent == record->parent && dev->of_node == record->node);
    assert(dev->release == cam_soc_icc_device_release);
    assert(!strcmp(format, "%s-%s"));
    char actual[128], expected[128];
    va_list arguments;
    va_start(arguments, format);
    int length = vsnprintf(actual, sizeof(actual), format, arguments);
    va_end(arguments);
    assert(length > 0 && (size_t)length < sizeof(actual));
    snprintf(expected, sizeof(expected), "%s-%s", platform.dev.name,
             common[record->index].name);
    assert(!strcmp(actual, expected));
    name_calls++;
    event('s');
    if (name_error)
        return name_error;
    dev->name = malloc((size_t)length + 1);
    assert(dev->name);
    memcpy(dev->name, actual, (size_t)length + 1);
    record->name_allocs++;
    name_allocations++;
    return 0;
}

static void parent_release(struct device *dev)
{
    assert(dev == &platform.dev && !dev->refs && parent_caller_puts == 1);
    parent_releases++;
    dev->initialized = false;
    event('q');
}

static void put_device(struct device *dev)
{
    assert(dev && dev->initialized && dev->refs);
    if (dev == &platform.dev) {
        if (releasing) {
            assert(dev == releasing->parent && releasing->node_puts == 1);
            assert(!releasing->parent_puts);
            releasing->parent_puts++;
            parent_puts++;
            event('G');
        } else {
            assert(!registering && !parent_caller_puts);
            parent_caller_puts++;
            event('u');
        }
        if (!--dev->refs)
            dev->release(dev);
        return;
    }
    struct consumer_record *record = consumer_for(dev);
    assert(!releasing && record->refs == dev->refs);
    record->puts++;
    record->refs--;
    event('d');
    if (--dev->refs)
        return;
    assert(dev->release == cam_soc_icc_device_release);
    assert(dev->of_node == record->node && dev->parent == record->parent);
    assert(!record->releases);
    char *saved_name = dev->name;
    record->releases++;
    releasing = record;
    event('r');
    dev->release(dev); /* The unchanged production callback frees containing data. */
    releasing = NULL;
    assert(!record->live && record->data_frees == 1);
    /* kobject cleanup owns the name separately; do not touch freed dev here. */
    if (saved_name) {
        assert(record->name_allocs == 1 && !record->name_frees);
        record->name_frees++;
        name_frees++;
        event('S');
        free(saved_name);
    }
}

static struct icc_path *of_icc_get(struct device *dev, const char *name)
{
    struct consumer_record *record = consumer_for(dev);
    assert(registering && dev != &platform.dev && dev->initialized);
    assert(dev->refs == 1 && dev->release == cam_soc_icc_device_release);
    assert(dev->of_node == record->node && dev->parent == &platform.dev);
    assert(record->node->refs >= 2 && platform.dev.refs >= 2);
    assert(dev->name && !strcmp(name, common[record->index].name));
    record->lookup_calls++;
    lookup_calls++;
    event('o');
    if (lookup_error)
        return ERR_PTR(lookup_error);
    if (lookup_null)
        return NULL;
    assert(path_count < ARRAY_SIZE(paths));
    struct icc_path *path = &paths[path_count++];
    *path = (struct icc_path) {
        .consumer = dev, .node = dev->of_node, .name = name, .gets = 1, .live = true,
    };
    return path;
}

static int icc_set_bw(struct icc_path *path, uint32_t avg, uint32_t peak)
{
    assert(path && !IS_ERR(path) && path->live);
    struct consumer_record *record = consumer_for(path->consumer);
    assert(record->refs && record->node->refs && record->parent->refs);
    assert(path->consumer->of_node == path->node && path->node == record->node);
    assert(path->consumer->parent == record->parent);
    if (!path->attempts)
        assert(registering && !avg && !peak);
    else
        assert(!registering);
    assert(vote_count < ARRAY_SIZE(votes));
    int result = vote_count + 1 == fail_vote_at ? vote_error : 0;
    votes[vote_count++] = (struct vote_record) {
        .path = path, .avg = avg, .peak = peak, .result = result,
    };
    path->attempts++;
    event('v');
    if (!result) {
        path->avg = avg;
        path->peak = peak;
    }
    return result;
}

static void icc_put(struct icc_path *path)
{
    assert(path && !IS_ERR(path) && path->live && path->gets == 1 && !path->puts);
    struct consumer_record *record = consumer_for(path->consumer);
    assert(record->refs && record->node->refs && record->parent->refs);
    path->puts++;
    path_puts++;
    path->live = false;
    event('p');
}
'''

CASES = r'''
static struct cam_soc_bus_client_data *data_for(void *handle, unsigned index)
{
    assert(handle && allocation_for(handle)->kind == 'a');
    struct cam_soc_bus_client *client = handle;
    assert(client->common_data == &common[index] && client->client_data);
    assert(allocation_for(client->client_data)->kind == 'b');
    struct cam_soc_bus_client_data *data = client->client_data;
    struct consumer_record *record = consumer_for(&data->icc_dev);
    assert(record->index == index && data->icc_data && data->icc_data->live);
    assert(data->icc_data->consumer == &data->icc_dev);
    assert(data->icc_data->node == &child_nodes[index]);
    assert(!strcmp(data->icc_data->name, common[index].name));
    return data;
}

static int register_client(unsigned index, void **handle)
{
    assert(index < ARRAY_SIZE(common) && handle && !registering);
    registering_index = index;
    publish_slot = handle;
    registering = true;
    int result = cam_soc_bus_client_register(&platform, &child_nodes[index],
                                            handle, &common[index]);
    registering = false;
    publish_slot = NULL;
    original_node_unchanged();
    if (result)
        assert(!*handle);
    else
        (void)data_for(*handle, index);
    return result;
}

static void unregister_client(void **handle)
{
    assert(handle && *handle && !registering);
    cam_soc_bus_client_unregister(handle);
    assert(!*handle);
    original_node_unchanged();
}

static void assert_vote(unsigned index, struct icc_path *path,
                        uint32_t avg, uint32_t peak, int result)
{
    assert(index < vote_count && votes[index].path == path);
    assert(votes[index].avg == avg && votes[index].peak == peak);
    assert(votes[index].result == result);
}

static void assert_balanced(void)
{
    original_node_unchanged();
    assert(!registering && !publish_slot && !releasing);
    assert(parent_gets == parent_puts);
    assert(platform.dev.refs == 1 - parent_caller_puts);
    assert(parent_releases == parent_caller_puts);
    assert(name_allocations == name_frees && path_count == path_puts);
    for (unsigned i = 0; i < ARRAY_SIZE(child_nodes); ++i) {
        struct device_node *node = &child_nodes[i];
        assert(node->gets == node->releases && node->refs == 1 - node->caller_puts);
    }
    for (unsigned i = 0; i < allocation_count; ++i)
        assert(!allocations[i].live && allocations[i].frees == 1);
    for (unsigned i = 0; i < consumer_count; ++i) {
        struct consumer_record *record = &consumers[i];
        assert(!record->live && !record->refs && record->releases == 1);
        assert(record->puts == record->gets + 1 && record->data_frees == 1);
        assert(record->node_puts == 1 && record->parent_puts == 1);
        assert(record->name_allocs == record->name_frees);
    }
    for (unsigned i = 0; i < path_count; ++i)
        assert(!paths[i].live && paths[i].gets == 1 && paths[i].puts == 1);
}

static void invalid_registration(const char *test)
{
    void *handle = &sentinel;
    struct platform_device *pdev = &platform;
    struct device_node *node = &child_nodes[0];
    struct cam_soc_bus_client_common_data *settings = &common[0];
    void **output = &handle;
    if (!strcmp(test, "invalid-platform")) pdev = NULL;
    else if (!strcmp(test, "invalid-child-node")) node = NULL;
    else if (!strcmp(test, "invalid-output")) output = NULL;
    else if (!strcmp(test, "invalid-common-data")) settings = NULL;
    else { assert(!strcmp(test, "invalid-path-name")); common[0].name = NULL; }
    assert(cam_soc_bus_client_register(pdev, node, output, settings) == -EINVAL);
    /* The public argument guard runs before writing the caller's output. */
    assert(handle == &sentinel && !allocation_attempts && !consumer_count);
    assert(!name_calls && !lookup_calls && !vote_count && !event_count);
}

static void registration_failure(const char *test)
{
    void *handle = &sentinel;
    int expected;
    const char *expected_events;
    unsigned expected_allocations, expected_consumers, expected_paths;
    if (!strcmp(test, "fail-client-allocation")) {
        fail_allocation_at = 1; expected = -ENOMEM; expected_events = "a";
        expected_allocations = expected_consumers = expected_paths = 0;
    } else if (!strcmp(test, "fail-data-allocation")) {
        fail_allocation_at = 2; expected = -ENOMEM; expected_events = "abA";
        expected_allocations = 1; expected_consumers = expected_paths = 0;
    } else if (!strcmp(test, "fail-name-allocation") || !strcmp(test, "fail-name-errno")) {
        name_error = !strcmp(test, "fail-name-allocation") ? -ENOMEM : -EACCES;
        expected = name_error; expected_events = "abignsdrNGBA";
        expected_allocations = 2; expected_consumers = 1; expected_paths = 0;
    } else if (!strcmp(test, "fail-initial-vote-io") || !strcmp(test, "fail-initial-vote-permission")) {
        fail_vote_at = 1;
        vote_error = !strcmp(test, "fail-initial-vote-io") ? -EIO : -EACCES;
        expected = vote_error; expected_events = "abignsovpdrNGBSA";
        expected_allocations = 2; expected_consumers = expected_paths = 1;
    } else {
        if (!strcmp(test, "fail-deferred-get")) lookup_error = -EPROBE_DEFER;
        else if (!strcmp(test, "fail-get-errno")) lookup_error = -EINVAL;
        else { assert(!strcmp(test, "fail-null-get")); lookup_null = true; }
        expected = lookup_null ? -ENODEV : lookup_error;
        expected_events = "abignsodrNGBSA";
        expected_allocations = 2; expected_consumers = 1; expected_paths = 0;
    }
    assert(register_client(0, &handle) == expected && !handle);
    assert(!strcmp(events, expected_events));
    assert(allocation_count == expected_allocations && consumer_count == expected_consumers);
    assert(path_count == expected_paths && path_puts == expected_paths);
    if (fail_vote_at) {
        assert(vote_count == 1);
        assert_vote(0, &paths[0], 0, 0, expected);
    } else {
        assert(!vote_count);
    }
    if (expected_consumers) {
        assert(parent_gets == 1 && parent_puts == 1);
        assert(child_nodes[0].gets == 1 && child_nodes[0].releases == 1);
        assert(consumers[0].releases == 1 && consumers[0].data_frees == 1);
    }
}

static void two_paths(const char *test)
{
    void *first = &sentinel, *second = &sentinel;
    assert(!register_client(0, &first));
    struct cam_soc_bus_client_data *first_data = data_for(first, 0);
    struct icc_path *first_path = first_data->icc_data;
    if (!strcmp(test, "second-defer-preserves-first")) lookup_error = -EPROBE_DEFER;
    else if (!strcmp(test, "second-vote-failure-preserves-first")) {
        fail_vote_at = vote_count + 1; vote_error = -ENOSPC;
    }
    int expected = lookup_error ? lookup_error : fail_vote_at ? vote_error : 0;
    assert(register_client(1, &second) == expected);
    if (expected) {
        assert(!second && first_path->live && first_data->icc_dev.refs == 1);
        assert(child_nodes[0].refs == 2 && child_nodes[1].refs == 1);
        assert(platform.dev.refs == 2 && consumers[1].releases == 1);
        assert(consumers[1].node_puts == 1 && consumers[1].parent_puts == 1);
        assert(consumers[1].data_frees == 1 && allocations[2].frees == 1);
        assert(name_allocations == 2 && name_frees == 1);
        if (lookup_error) assert(path_count == 1 && !path_puts && vote_count == 1);
        else {
            assert(path_count == 2 && path_puts == 1 && vote_count == 2);
            assert_vote(1, &paths[1], 0, 0, -ENOSPC);
        }
        lookup_error = 0; fail_vote_at = 0;
        unsigned next_vote = vote_count;
        assert(!cam_soc_bus_client_update_bw(first, 8000000999ULL, 40000001999ULL));
        assert_vote(next_vote, first_path, 8000000, 40000001, 0);
        unregister_client(&first);
        return;
    }
    struct cam_soc_bus_client_data *second_data = data_for(second, 1);
    struct icc_path *second_path = second_data->icc_data;
    assert(first != second && first_data != second_data && first_path != second_path);
    assert(&first_data->icc_dev != &second_data->icc_dev && platform.dev.refs == 3);
    assert(child_nodes[0].refs == 2 && child_nodes[1].refs == 2);
    assert_vote(0, first_path, 0, 0, 0);
    assert_vote(1, second_path, 0, 0, 0);
    assert(!cam_soc_bus_client_update_request(first, 1));
    assert_vote(2, first_path, 9876543, 123456789, 0);
    assert(!second_path->avg && !second_path->peak);
    assert(!cam_soc_bus_client_update_request(second, 1));
    assert_vote(3, second_path, 7654321, 8765432, 0);
    assert(first_path->avg == 9876543 && first_path->peak == 123456789);
    bool reverse = !strcmp(test, "two-paths-reverse-unregister");
    assert(reverse || !strcmp(test, "two-independent-paths"));
    unregister_client(reverse ? &second : &first);
    struct icc_path *survivor = reverse ? first_path : second_path;
    assert(survivor->live && platform.dev.refs == 2);
    assert(child_nodes[reverse ? 0 : 1].refs == 2);
    assert(child_nodes[reverse ? 1 : 0].refs == 1);
    assert(!cam_soc_bus_client_update_bw(reverse ? first : second, 3000999, 5001999));
    assert_vote(4, survivor, 3000, 5001, 0);
    unregister_client(reverse ? &first : &second);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *test = argv[1];
    if (!strncmp(test, "invalid-", 8)) {
        invalid_registration(test);
    } else if (!strncmp(test, "fail-", 5)) {
        registration_failure(test);
    } else if (!strncmp(test, "two-", 4) || !strncmp(test, "second-", 7)) {
        two_paths(test);
    } else if (!strcmp(test, "deferred-then-retry")) {
        void *handle = &sentinel;
        lookup_error = -EPROBE_DEFER;
        assert(register_client(0, &handle) == -EPROBE_DEFER && !handle);
        assert_balanced();
        assert(!strcmp(events, "abignsodrNGBSA"));
        lookup_error = 0;
        assert(!register_client(0, &handle));
        assert(consumer_count == 2 && !consumers[0].live && consumers[1].live);
        assert(platform.dev.refs == 2 && child_nodes[0].refs == 2);
        unregister_client(&handle);
    } else if (!strcmp(test, "repeat-balanced-lifecycle")) {
        for (unsigned round = 0; round < 4; ++round) {
            void *handle = &sentinel;
            assert(!register_client(round % 2, &handle));
            unregister_client(&handle);
            assert_balanced();
        }
        assert(allocation_attempts == 8 && consumer_count == 4 && path_count == 4);
    } else {
        void *handle = &sentinel;
        if (!strcmp(test, "highest-usecase")) common[0].num_usecases = CAM_SOC_BUS_MAX_NUM_USECASES;
        else if (!strcmp(test, "zero-usecases")) common[0].num_usecases = 0;
        assert(!register_client(0, &handle));
        struct cam_soc_bus_client_data *data = data_for(handle, 0);
        struct icc_path *path = data->icc_data;
        struct consumer_record *record = consumer_for(&data->icc_dev);
        assert(!strcmp(events, "abignsov"));
        assert_vote(0, path, 0, 0, 0);
        assert(allocation_count == 2 && consumer_count == 1 && name_allocations == 1);
        assert(platform.dev.refs == 2 && child_nodes[0].refs == 2);
        if (!strcmp(test, "registered-child-lifetime")) {
            assert(data->icc_dev.initialized && data->icc_dev.refs == 1);
            assert(data->icc_dev.parent == &platform.dev && data->icc_dev.of_node == &child_nodes[0]);
            assert(data->icc_dev.release == cam_soc_icc_device_release);
            assert(!strcmp(data->icc_dev.name, "ac30000.cpas-camera-mnoc-hf"));
            assert(!record->releases && !path_puts);
        } else if (!strcmp(test, "update-usecase-values")) {
            assert(!cam_soc_bus_client_update_request(handle, 1));
            assert_vote(1, path, 9876543, 123456789, 0);
            assert(!cam_soc_bus_client_update_request(handle, 2));
            assert_vote(2, path, 0, 1, 0);
            assert(!cam_soc_bus_client_update_request(handle, 0));
            assert_vote(3, path, 0, 0, 0);
        } else if (!strcmp(test, "update-direct-values")) {
            assert(!cam_soc_bus_client_update_bw(handle, 8000000999ULL, 40000001999ULL));
            assert_vote(1, path, 8000000, 40000001, 0);
        } else if (!strcmp(test, "update-subunit-and-zero")) {
            assert(!cam_soc_bus_client_update_bw(handle, 999, 0));
            assert_vote(1, path, 0, 0, 0);
            assert(!cam_soc_bus_client_update_bw(handle, 1000, 1999));
            assert_vote(2, path, 1, 1, 0);
            assert(!cam_soc_bus_client_update_bw(handle, 0, 0));
            assert_vote(3, path, 0, 0, 0);
        } else if (!strcmp(test, "update-request-error") || !strcmp(test, "update-bw-error")) {
            bool request = !strcmp(test, "update-request-error");
            fail_vote_at = 2; vote_error = request ? -EBUSY : -EIO;
            int result = request ? cam_soc_bus_client_update_request(handle, 1) :
                cam_soc_bus_client_update_bw(handle, 8000000999ULL, 40000001999ULL);
            assert(result == vote_error);
            assert_vote(1, path, request ? 9876543 : 8000000,
                        request ? 123456789 : 40000001, vote_error);
            assert(path->live && !path->avg && !path->peak && !path_puts);
            assert(record->refs == 1 && !record->releases && platform.dev.refs == 2);
            fail_vote_at = 0;
            result = request ? cam_soc_bus_client_update_request(handle, 1) :
                cam_soc_bus_client_update_bw(handle, 8000000999ULL, 40000001999ULL);
            assert(!result);
            assert_vote(2, path, request ? 9876543 : 8000000,
                        request ? 123456789 : 40000001, 0);
        } else if (!strcmp(test, "out-of-range-usecase")) {
            assert(cam_soc_bus_client_update_request(handle, 3) == -EINVAL);
            assert(cam_soc_bus_client_update_request(handle, UINT_MAX) == -EINVAL);
            assert(vote_count == 1 && path->attempts == 1);
        } else if (!strcmp(test, "zero-usecases")) {
            assert(cam_soc_bus_client_update_request(handle, 0) == -EINVAL && vote_count == 1);
        } else if (!strcmp(test, "highest-usecase")) {
            assert(!cam_soc_bus_client_update_request(handle, 7));
            assert_vote(1, path, 8765432, 2345678, 0);
            assert(cam_soc_bus_client_update_request(handle, 8) == -EINVAL && vote_count == 2);
        } else if (!strcmp(test, "caller-node-reference-dropped")) {
            of_node_put(&child_nodes[0]);
            assert(child_nodes[0].refs == 1 && record->live && !record->releases);
            assert(!cam_soc_bus_client_update_request(handle, 1));
            assert_vote(1, path, 9876543, 123456789, 0);
        } else if (!strcmp(test, "caller-parent-reference-dropped")) {
            put_device(&platform.dev);
            assert(platform.dev.refs == 1 && !parent_releases && record->live);
            assert(!cam_soc_bus_client_update_bw(handle, 1000, 2000));
            assert_vote(1, path, 1, 2, 0);
        } else {
            assert(!strcmp(test, "consumer-extra-reference"));
            struct device *retained = get_device(&data->icc_dev);
            assert(retained == &data->icc_dev && retained->refs == 2);
            unregister_client(&handle);
            assert(!handle && !path->live && path_puts == 1);
            assert(record->live && record->refs == 1 && record->puts == 1);
            assert(!record->releases && !record->data_frees && !name_frees);
            assert(platform.dev.refs == 2 && child_nodes[0].refs == 2);
            assert(!allocations[0].live && allocations[1].live);
            put_device(retained);
        }
        if (handle) unregister_client(&handle);
        if (!strcmp(test, "registered-child-lifetime"))
            assert(!strcmp(events, "abignsovpdrNGBSA"));
    }
    assert_balanced();
    puts("ok");
    return 0;
}
'''

CAMERA_CASES = (
    "registered-child-lifetime", "two-independent-paths", "two-paths-reverse-unregister",
    "repeat-balanced-lifecycle", "caller-node-reference-dropped", "caller-parent-reference-dropped",
    "consumer-extra-reference", "fail-client-allocation", "fail-data-allocation",
    "fail-name-allocation", "fail-name-errno", "fail-deferred-get", "fail-get-errno",
    "fail-null-get", "fail-initial-vote-io", "fail-initial-vote-permission",
    "deferred-then-retry", "second-defer-preserves-first", "second-vote-failure-preserves-first",
    "update-usecase-values", "update-direct-values", "update-subunit-and-zero",
    "update-request-error", "update-bw-error", "out-of-range-usecase", "zero-usecases",
    "highest-usecase", "invalid-platform", "invalid-child-node", "invalid-output",
    "invalid-common-data", "invalid-path-name",
)


class CameraICCProductionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = {path: path.read_bytes() for path in (ICC, BUS_HEADER, ICC_HEADER)}
        current, header = raw[ICC].decode(), raw[BUS_HEADER].decode()
        constants = next(line + "\n" for line in header.splitlines()
                         if line.startswith("#define CAM_SOC_BUS_MAX_NUM_USECASES "))
        code = PRIMITIVES + constants + macro(raw[ICC_HEADER].decode(), "Bps_to_icc")
        for signature in ("struct cam_soc_bus_client_ab_ib {",
                          "struct cam_soc_bus_client_common_data {",
                          "struct cam_soc_bus_client {"):
            code += declaration(header, signature)
        code += declaration(current, "struct cam_soc_bus_client_data {") + BOUNDARIES
        code += "".join(production_function(current, signature) for signature in FUNCTIONS)
        code += CASES
        cls.compile(code, "camera-icc-production-",
                    extra_flags=("-fno-pie", "-no-pie", "-fno-sanitize-recover=all"))
        PROVENANCE[cls.__name__] = {
            "source_sha256": {str(path): hashlib.sha256(data).hexdigest()
                              for path, data in raw.items()},
            "compiled_source_sha256": hashlib.sha256(code.encode()).hexdigest(),
            "production_functions_executed": True,
            "production_function_signatures": list(FUNCTIONS),
            "production_bodies_rewritten": False,
            "test_count": len(CAMERA_CASES),
            "sanitizers": ["address", "undefined"],
            "hardware_executed": False,
            "limitations": [
                "allocation/device/OF/ICC OS operations are tracked host doubles",
                "DT names/nodes are fixtures, not live CPAS or provider discovery",
                "updates and unregister require a valid handle; their production C has no null-handle guards",
                "malformed common-data usecase counts and votes beyond the ICC u32 range are not tested",
                "no kernel kobject engine, actual hardware votes, camera HAL, imaging or device access",
            ],
        }


CORE_BOUNDARIES = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define EPROBE_DEFER 517
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
struct device_node { bool interconnects; const char *names[2]; };
struct device { struct device_node *of_node; struct device *parent; };
struct icc_path { unsigned token; };
static struct device_node original = {0};
static struct device_node child = {.interconnects = true, .names = {"other-path", "camera-mnoc-hf"}};
static struct device parent = {.of_node = &original};
static struct device consumer = {.of_node = &child, .parent = &parent};
static struct icc_path path = {42};
static unsigned present_calls, match_calls, index_calls;
static int seen_index = -1, index_error, match_error;
static bool null_path;
static bool of_property_present(const struct device_node *node, const char *property)
{
    assert(node == &child && !strcmp(property, "interconnects"));
    assert(parent.of_node == &original && consumer.of_node == &child);
    present_calls++;
    return node->interconnects;
}
static int of_property_match_string(const struct device_node *node,
                                     const char *property, const char *name)
{
    assert(node == &child && !strcmp(property, "interconnect-names") && name);
    match_calls++;
    if (match_error) return match_error;
    for (int i = 0; i < 2; ++i)
        if (!strcmp(node->names[i], name)) return i;
    return -ENODATA;
}
static struct icc_path *of_icc_get_by_index(struct device *dev, int index)
{
    assert(dev == &consumer && dev->of_node == &child && dev->parent == &parent);
    assert(parent.of_node == &original);
    index_calls++;
    seen_index = index;
    if (index_error) return ERR_PTR(index_error);
    return null_path ? NULL : &path;
}
'''

CORE_CASES = r'''
int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *test = argv[1];
    if (!strcmp(test, "core-invalid-device")) {
        assert(PTR_ERR(of_icc_get(NULL, "camera-mnoc-hf")) == -ENODEV);
        struct device missing = {.of_node = NULL};
        assert(PTR_ERR(of_icc_get(&missing, "camera-mnoc-hf")) == -ENODEV);
        assert(!present_calls && !match_calls && !index_calls);
    } else {
        const char *name = "camera-mnoc-hf";
        if (!strcmp(test, "core-null-name")) name = NULL;
        else if (!strcmp(test, "core-missing-interconnects")) child.interconnects = false;
        else if (!strcmp(test, "core-unmatched-name")) name = "not-a-path";
        else if (!strcmp(test, "core-malformed-names-errno")) match_error = -EILSEQ;
        else if (!strcmp(test, "core-deferred-index")) index_error = -EPROBE_DEFER;
        else if (!strcmp(test, "core-null-index-path")) null_path = true;
        else assert(!strcmp(test, "core-named-child"));
        struct icc_path *result = of_icc_get(&consumer, name);
        assert(present_calls == 1);
        if (!child.interconnects) {
            assert(!result && !match_calls && !index_calls);
        } else if (match_error || !strcmp(test, "core-unmatched-name")) {
            assert(PTR_ERR(result) == (match_error ? match_error : -ENODATA));
            assert(match_calls == 1 && !index_calls);
        } else {
            assert(match_calls == (name ? 1U : 0U));
            assert(index_calls == 1 && seen_index == (name ? 1 : 0));
            if (index_error) assert(PTR_ERR(result) == index_error);
            else assert(result == (null_path ? NULL : &path));
        }
    }
    assert(parent.of_node == &original && consumer.of_node == &child);
    puts("ok");
    return 0;
}
'''

PUBLIC_CORE_CASES = (
    "core-named-child", "core-null-name", "core-missing-interconnects",
    "core-unmatched-name", "core-malformed-names-errno", "core-deferred-index",
    "core-null-index-path", "core-invalid-device",
)


class PublicICCNameDispatchTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = ICC_CORE.read_bytes()
        code = (CORE_BOUNDARIES
                + production_function(raw.decode(), "struct icc_path *of_icc_get(")
                + CORE_CASES)
        cls.compile(code, "camera-public-icc-name-",
                    extra_flags=("-fno-pie", "-no-pie", "-fno-sanitize-recover=all"))
        PROVENANCE[cls.__name__] = {
            "source_sha256": {str(ICC_CORE): hashlib.sha256(raw).hexdigest()},
            "compiled_source_sha256": hashlib.sha256(code.encode()).hexdigest(),
            "production_functions_executed": True,
            "production_function_signatures": ["struct icc_path *of_icc_get("],
            "production_bodies_rewritten": False,
            "test_count": len(PUBLIC_CORE_CASES),
            "sanitizers": ["address", "undefined"],
            "hardware_executed": False,
            "limitations": [
                "only the public of_icc_get name-dispatch body is executed",
                "OF property lookup and of_icc_get_by_index are tracked doubles",
                "no provider resolution, graph/path discovery, real DT parsing or hardware",
            ],
        }


def attach_cases(test_class, names):
    for case in names:
        setattr(test_class, "test_" + case.replace("-", "_"),
                lambda self, name=case: self.check(name))


attach_cases(CameraICCProductionTests, CAMERA_CASES)
attach_cases(PublicICCNameDispatchTests, PUBLIC_CORE_CASES)


if __name__ == "__main__":
    unittest.main()
