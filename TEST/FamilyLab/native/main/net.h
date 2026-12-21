#pragma once
#include "model.h"
typedef enum {
    NET_UNCONFIGURED, NET_CONNECTING, NET_OFFLINE, NET_ONLINE, NET_AUTH_ERROR, NET_SCHEMA_ERROR, NET_START_ERROR
} desk_link_t;
typedef enum { NOTICE_NONE, NOTICE_SAVED, NOTICE_STALE, NOTICE_UNKNOWN, NOTICE_REJECTED } desk_notice_t;
typedef struct {
    desk_model_t model;
    bool valid, busy;
    desk_link_t link;
    desk_notice_t notice;
    uint32_t change;
} desk_snapshot_t;
bool desk_net_start(void);
bool desk_net_snapshot(desk_snapshot_t *dst,uint32_t known);
bool desk_net_enqueue(const desk_action_t *action);
