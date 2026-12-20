#include "lcd/view.h"
using namespace desk::lcd;
namespace {
Study model{};
Frame screen{};
uint32_t timeMs;
}
#define EXPORT(name) extern "C" __attribute__((export_name(#name)))
EXPORT(frame) unsigned short *frame() {
    screen.render(model,poseAt(timeMs));
    return screen.pixels;
}
EXPORT(advance) void advance(uint32_t ms) {
    timeMs+=ms;
    model.tick(ms);
}
EXPORT(press) bool press(int key,uint32_t revision) {return model.apply(key,revision);}
EXPORT(hit) int hit(int x,int y,int width,int height) {
    return Viewport::fit(width,height).key(x,y);
}
EXPORT(value) unsigned value(int field) {
    switch(field) {
    case 0: return model.session.m.code();
    case 1: return model.session.rev;
    case 2: return model.session.m.phase;
    case 3: return model.session.m.balance();
    case 4: return model.focused;
    case 5: return model.running;
    case 6: return model.seconds();
    case 7: return model.session.m.count();
    case 8: return poseAt(timeMs);
    case 9: return model.session.m.page;
    case 10: return model.session.m.note;
    case 11: return model.session.m.pos;
    default: return 0;
    }
}
EXPORT(reboot) bool reboot() {
    const auto cp=model.checkpoint();
    model=Study{};
    return model.session.load(cp.owner) && model.restore(cp);
}
