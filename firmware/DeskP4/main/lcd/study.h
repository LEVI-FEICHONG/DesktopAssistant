#pragma once
#include "flow.h"

namespace desk::lcd {

constexpr int W = 320, H = 240;
constexpr uint32_t duration[] = {20 * 60000, 15 * 60000, 0};

// Logical landscape coordinates. Keep the 4:3 viewport centered on wider panels.
struct Viewport {
    int x, y, w, h;
    static Viewport fit(int width, int height) {
        int w = width, h = width * H / W;
        if (h > height) { h = height; w = h * W / H; }
        return {(width-w)/2, (height-h)/2, w, h};
    }
    int key(int px, int py) const {
        if (px < x || px >= x+w || py < y || py >= y+h) return 0;
        if ((py-y)*H/h < 198) return 0;
        return 1 + (px-x)*4/w;
    }
};

// The V0.1 snapshot stays readable by the original firmware. Timers are
// checkpointed separately and can only be restored alongside a matching snapshot.
struct Checkpoint {
    uint64_t owner;
    uint32_t left[2];
};

struct Study {
    Session session{};
    uint32_t left[2] = {duration[0], duration[1]};
    bool focused = false, running = false;
    bool storageError = false;

    Checkpoint checkpoint() const { return {session.record(), {left[0], left[1]}}; }
    bool restore(const Checkpoint &c) {
        if (c.owner != session.record() || c.left[0] > duration[0] ||
            c.left[1] > duration[1]) return false;
        for (int i=0; i<2; ++i) left[i]=c.left[i];
        focused=running=false;
        return true;
    }
    int next() const {
        const auto &m=session.m;
        if (m.note && m.task[m.note-1]!=DONE) return m.note-1;
        for (int i=0;i<3;++i) if (m.task[i]==DOING) return i;
        for (int i=0;i<3;++i) if (m.task[i]!=DONE) return i;
        return -1;
    }
    uint32_t seconds() const {
        return focused ? (left[session.m.pos]+999)/1000 : 0;
    }
    // The caller supplies elapsed monotonic milliseconds, never a frame count.
    bool tick(uint32_t elapsed) {
        if (!running) return false;
        uint32_t &ms=left[session.m.pos];
        if (elapsed<ms) { ms-=elapsed; return false; }
        ms=0;
        running=false;
        return true; // prompt only, no completion or credit
    }
    void begin(int i) {
        session.m.go(EDIT,i);
        session.apply(3,0); // mark DOING through the existing task model
        focused=true;
        running=left[i]!=0;
    }
    bool apply(int action, uint32_t version=0) {
        if (storageError || action<1 || action>9) return false;
        Model &m=session.m;
        if (action>=5) {
            if (!session.apply(action,version)) return false;
            if (action==9) {
                left[0]=duration[0]; left[1]=duration[1];
                focused=running=false;
            }
            if (action==6 || action==7) left[action-6]=duration[action-6];
            return true;
        }
        if (focused) {
            if (action==2) {
                if (left[m.pos]) running=!running;
            } else {
                focused=running=false;
                if (action==3) m.go(EDIT,m.pos);
                if (action==4) {
                    m.go(EDIT,m.pos);
                    session.apply(4,0);
                }
            }
            return true;
        }
        if (m.page==HOME && action==4 && m.phase==LOCAL && next()>=0) {
            int i=next();
            if (duration[i]) begin(i);
            else m.go(EDIT,i);
            return true;
        }
        if (m.page==EDIT && action==3 && duration[m.pos] && m.phase==LOCAL) {
            begin(m.pos);
            return true;
        }
        return session.apply(action,version);
    }
};

} // namespace desk::lcd
