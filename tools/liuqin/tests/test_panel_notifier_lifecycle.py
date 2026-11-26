#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production panel notifier dispatch/register/synchronous removal on pthreads.

The tested provider C is not rewritten. A counted pthread read-side barrier
models sleeping SRCU lifetimes; tests do not prove the kernel SRCU engine.
"""
import hashlib
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from test_audio_api_semantics import declaration

PANEL = KERNEL / "drivers/soc/qcom/panel_event_notifier.c"
HEADER = KERNEL / "include/linux/soc/qcom/panel_event_notifier.h"
PROVENANCE = {}

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdatomic.h>
struct mutex { pthread_mutex_t lock; };
#define DEFINE_MUTEX(n) struct mutex n={PTHREAD_MUTEX_INITIALIZER}
static void mutex_lock(struct mutex *m){assert(!pthread_mutex_lock(&m->lock));}
static void mutex_unlock(struct mutex *m){assert(!pthread_mutex_unlock(&m->lock));}
struct srcu_struct { pthread_mutex_t lock; pthread_cond_t cond; unsigned readers; };
#define DEFINE_STATIC_SRCU(n) static struct srcu_struct n={PTHREAD_MUTEX_INITIALIZER,PTHREAD_COND_INITIALIZER,0}
static atomic_bool grace_waiting, grace_completed;
static int srcu_read_lock(struct srcu_struct *s){pthread_mutex_lock(&s->lock);s->readers++;pthread_mutex_unlock(&s->lock);return 0;}
static void srcu_read_unlock(struct srcu_struct *s,int i){assert(i==0);pthread_mutex_lock(&s->lock);assert(s->readers);s->readers--;pthread_cond_broadcast(&s->cond);pthread_mutex_unlock(&s->lock);}
static void synchronize_srcu(struct srcu_struct *s){pthread_mutex_lock(&s->lock);atomic_store(&grace_waiting,true);pthread_cond_broadcast(&s->cond);while(s->readers)pthread_cond_wait(&s->cond,&s->lock);atomic_store(&grace_completed,true);pthread_mutex_unlock(&s->lock);}
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
enum panel_event_notifier_tag { PANEL_EVENT_NOTIFICATION_NONE,PANEL_EVENT_NOTIFICATION_PRIMARY,PANEL_EVENT_NOTIFICATION_SECONDARY,PANEL_EVENT_NOTIFICATION_MAX };
enum panel_event_notifier_client { PANEL_EVENT_NOTIFIER_CLIENT_PRIMARY_TOUCH=0,PANEL_EVENT_NOTIFIER_CLIENT_FINGERPRINT=1,PANEL_EVENT_NOTIFIER_CLIENT_MAX=3 };
struct drm_panel { unsigned id; };
struct panel_event_notification { unsigned notif_type;struct drm_panel *panel; };
typedef void (*panel_event_notifier_handler)(enum panel_event_notifier_tag,struct panel_event_notification *,void *);
'''

CASES = r'''
static struct drm_panel panel_a={1},panel_b={2};
static unsigned handler_calls;
static pthread_mutex_t callback_lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t callback_cond=PTHREAD_COND_INITIALIZER;
static bool callback_entered,callback_release;
static void *selected_cookie;
static struct panel_event_notification note={7,&panel_a};
static void quick(enum panel_event_notifier_tag t,struct panel_event_notification *n,void *data){assert(t==1&&n==&note&&data==&panel_a);handler_calls++;}
static void sleeping(enum panel_event_notifier_tag t,struct panel_event_notification *n,void *data){assert(t==1&&n==&note&&data==&panel_a);pthread_mutex_lock(&callback_lock);callback_entered=true;pthread_cond_broadcast(&callback_cond);while(!callback_release)pthread_cond_wait(&callback_cond,&callback_lock);handler_calls++;pthread_mutex_unlock(&callback_lock);}
static void legacy_self_remove(enum panel_event_notifier_tag t,struct panel_event_notification *n,void *data){assert(t==1&&n==&note&&data==&panel_a);panel_event_notifier_unregister(selected_cookie);handler_calls++;}
static void *dispatch(void *unused){(void)unused;panel_event_notification_trigger(1,&note);return NULL;}
static void *remove_sync(void *unused){(void)unused;panel_event_notifier_unregister_sync(selected_cookie);return NULL;}
int main(int argc,char **argv){assert(argc==2);const char *test=argv[1];
 if(!strcmp(test,"sync-waits-real-inflight-callback")){
  selected_cookie=panel_event_notifier_register(1,1,&panel_a,sleeping,&panel_a);assert(!IS_ERR(selected_cookie));
  pthread_t dispatch_thread,remove_thread;assert(!pthread_create(&dispatch_thread,NULL,dispatch,NULL));
  pthread_mutex_lock(&callback_lock);while(!callback_entered)pthread_cond_wait(&callback_cond,&callback_lock);pthread_mutex_unlock(&callback_lock);
  assert(!pthread_create(&remove_thread,NULL,remove_sync,NULL));
  pthread_mutex_lock(&panel_event_notifier_srcu.lock);while(!atomic_load(&grace_waiting))pthread_cond_wait(&panel_event_notifier_srcu.cond,&panel_event_notifier_srcu.lock);pthread_mutex_unlock(&panel_event_notifier_srcu.lock);
  assert(!atomic_load(&grace_completed));assert(PTR_ERR(panel_event_notifier_register(1,1,&panel_a,quick,&panel_a))==-EEXIST);
  pthread_mutex_lock(&callback_lock);callback_release=true;pthread_cond_broadcast(&callback_cond);pthread_mutex_unlock(&callback_lock);
  assert(!pthread_join(dispatch_thread,NULL)&&!pthread_join(remove_thread,NULL));assert(handler_calls==1&&atomic_load(&grace_completed));
  panel_event_notification_trigger(1,&note);assert(handler_calls==1);
  void *replacement=panel_event_notifier_register(1,1,&panel_a,quick,&panel_a);assert(!IS_ERR(replacement));panel_event_notification_trigger(1,&note);assert(handler_calls==2);panel_event_notifier_unregister_sync(replacement);
 }else if(!strcmp(test,"legacy-self-unregister-no-deadlock")){
  selected_cookie=panel_event_notifier_register(1,1,&panel_a,legacy_self_remove,&panel_a);panel_event_notification_trigger(1,&note);assert(handler_calls==1);panel_event_notification_trigger(1,&note);assert(handler_calls==1);
 }else if(!strcmp(test,"invalid-registration-rejected")){
  assert(PTR_ERR(panel_event_notifier_register(0,1,&panel_a,quick,&panel_a))==-EINVAL);
  assert(PTR_ERR(panel_event_notifier_register(1,-1,&panel_a,quick,&panel_a))==-EINVAL);
  assert(PTR_ERR(panel_event_notifier_register(1,3,&panel_a,quick,&panel_a))==-EINVAL);
  assert(PTR_ERR(panel_event_notifier_register(1,1,&panel_a,NULL,&panel_a))==-EINVAL);
 }else{
  selected_cookie=panel_event_notifier_register(1,1,&panel_a,quick,&panel_a);assert(!IS_ERR(selected_cookie));
  if(!strcmp(test,"duplicate-registration-rejected"))assert(PTR_ERR(panel_event_notifier_register(1,1,&panel_a,quick,&panel_a))==-EEXIST);
  else if(!strcmp(test,"panel-tag-filter-retained")){note.panel=&panel_b;panel_event_notification_trigger(1,&note);assert(!handler_calls);note.panel=&panel_a;panel_event_notification_trigger(2,&note);assert(!handler_calls);}
  else if(!strcmp(test,"legacy-unregister-behavior-retained")){panel_event_notifier_unregister(selected_cookie);panel_event_notification_trigger(1,&note);assert(!handler_calls);assert(!IS_ERR(panel_event_notifier_register(1,1,&panel_a,quick,&panel_a)));}
  else assert(!strcmp(test,"sync-removal-idempotent")||!strcmp(test,"dispatch-callback-retained"));
  panel_event_notification_trigger(1,&note);assert(handler_calls==1);panel_event_notifier_unregister_sync(selected_cookie);panel_event_notifier_unregister_sync(selected_cookie);panel_event_notifier_unregister_sync(NULL);panel_event_notification_trigger(1,&note);assert(handler_calls==1);
 }
 assert(panel_event_notifier_srcu.readers==0);puts("ok");return 0;}
'''


class PanelNotifierLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = PANEL.read_text()
        code = SHIM + declaration(text, "struct panel_event_notifier_entry {")
        code += """static DEFINE_MUTEX(panel_event_notifier_entries_lock);
static DEFINE_MUTEX(panel_event_notifier_unregister_lock);
DEFINE_STATIC_SRCU(panel_event_notifier_srcu);
static struct panel_event_notifier_entry panel_event_notifier_entries[PANEL_EVENT_NOTIFIER_CLIENT_MAX];
"""
        for signature in ("static bool panel_event_notifier_tag_valid(", "void *panel_event_notifier_register(",
                          "void panel_event_notifier_unregister(", "void panel_event_notifier_unregister_sync(",
                          "void panel_event_notification_trigger("):
            code += production_function(text, signature)
        cls.compile(code + CASES, "panel-notifier-lifecycle-", extra_flags=("-pthread", "-fno-pie", "-no-pie"))
        PROVENANCE[cls.__name__] = {"source_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in (PANEL, HEADER)},
            "production_functions_executed": True, "threaded_inflight_callback_sync_removal_tested": True,
            "legacy_nonblocking_self_unregister_tested": True, "hardware_executed": False,
            "limitations": ["counted pthread barrier models sleeping SRCU; the kernel SRCU implementation is not tested",
                            "no actual panel or fingerprint event is dispatched on hardware"]}


for case in ("sync-waits-real-inflight-callback", "legacy-self-unregister-no-deadlock", "invalid-registration-rejected",
             "duplicate-registration-rejected", "panel-tag-filter-retained", "legacy-unregister-behavior-retained",
             "sync-removal-idempotent", "dispatch-callback-retained"):
    setattr(PanelNotifierLifecycleTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


if __name__ == "__main__":
    unittest.main()
