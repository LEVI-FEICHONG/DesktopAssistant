#pragma once
#include "study.h"

namespace desk::lcd {
struct Frame {
    uint16_t pixels[H*W]; // row-major RGB565, native byte order
    void render(const Study &state, unsigned pose);
};
struct Region { int x,y,w,h; };
inline unsigned poseAt(uint32_t ms) {
    // A brief blink every 3.6 s, with gentle slower motion between blinks.
    return ms%3600 < 150 ? 4 : (ms/450)%4;
}
inline bool animated(const Study &s) {
    return !s.storageError && (s.focused || s.session.m.page==HOME || s.session.m.page==PROFILE);
}
inline Region damage(const Study &a, const Study &b) {
    if (a.session.m.code()!=b.session.m.code() || a.focused!=b.focused ||
        a.running!=b.running || a.storageError!=b.storageError)
        return {0,0,W,H};
    if (a.seconds()!=b.seconds()) return {10,44,300,145};
    return {14,51,124,101};
}
} // namespace desk::lcd
