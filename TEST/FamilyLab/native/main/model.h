#ifndef FAMILY_MODEL_H
#define FAMILY_MODEL_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

#define DESK_MAX_TASKS 30
#define DESK_MAX_WISHES 24
#define DESK_MAX_LEDGER 12
#define DESK_RESPONSE_MAX 65536
typedef enum { DESK_TODO, DESK_DOING, DESK_DONE } desk_task_status_t;
typedef enum { DESK_OPEN, DESK_PENDING, DESK_RETURNED, DESK_APPROVED } desk_phase_t;
typedef enum { DESK_STAR, DESK_LEAF, DESK_MOON } desk_avatar_t;
typedef enum { DESK_SHORT, DESK_MIDDLE, DESK_LONG } desk_tier_t;
typedef struct {
    char id[41], title[121], detail[401];
    int32_t stars;
    desk_task_status_t status;
} desk_task_t;
typedef struct {
    char id[41], title[129];
    desk_tier_t tier;
    int32_t cost;
    bool redeemed;
} desk_wish_t;
typedef struct { char reason[481], created[40]; int32_t amount; } desk_entry_t;
typedef struct {
    char child_id[41], name[65], day[11], note[641];
    desk_avatar_t avatar;
    desk_phase_t phase;
    int32_t balance, revision, version, wish_total;
    int32_t task_count, wish_count, ledger_count;
    desk_task_t tasks[DESK_MAX_TASKS];
    desk_wish_t wishes[DESK_MAX_WISHES];
    desk_entry_t ledger[DESK_MAX_LEDGER];
} desk_model_t;
typedef enum { DESK_SET_STATUS, DESK_SUBMIT } desk_op_t;
typedef struct {
    desk_op_t op;
    char day[11], id[41], key[33];
    int32_t revision, version;
    desk_task_status_t status;
} desk_action_t;
typedef struct {
    uint32_t total_ms, left_ms;
    uint64_t deadline_ms;
    bool running;
    char task_id[41];
} desk_focus_t;
bool desk_decode(const char *json, desk_model_t *out);
bool desk_make_action(const desk_model_t *m, desk_op_t op, const char *id,
                      desk_task_status_t status, const char *key, desk_action_t *out);
bool desk_encode_action(const desk_action_t *a, char *out, size_t cap);
int desk_done(const desk_model_t *m);
int desk_reward(const desk_model_t *m);
bool desk_editable(const desk_model_t *m);
bool desk_celebrate(const desk_model_t *before, const desk_model_t *after);
void desk_focus_init(desk_focus_t *f, unsigned minutes);
void desk_focus_toggle(desk_focus_t *f, uint64_t now);
bool desk_focus_tick(desk_focus_t *f, uint64_t now);
#endif
