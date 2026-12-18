#pragma once
#include <stdint.h>

namespace desk {
enum Page { HOME, LIST, EDIT, PROFILE, WISH };
enum Phase { LOCAL, WAIT, PAID };
enum State { TODO, DOING, DONE };
struct Model {
    int task[3] = {};
    int phase = LOCAL;
    int note = 0;    // 0 none, 1..3 returned item
    int page = HOME;
    int pos = 0;
    int count() const { return (task[0]==DONE)+(task[1]==DONE)+(task[2]==DONE); }
    int balance() const { return phase==PAID ? 6 : 2; }
    int saved() const { return task[0]+3*task[1]+9*task[2]+27*phase+81*note; }
    int code() const { return saved()*16+page*3+pos; }
    bool restore(int x) {
        if (x<0 || x>=324) return false;
        for (int i=0;i<3;i++) { task[i]=x%3; x/=3; }
        phase=x%3; note=x/3; page=HOME; pos=0;
        return !phase || (!note && count()==3);
    }
    void go(int p,int i=0){page=p;pos=i;}
    void press(int k){
        if (k<1||k>4) return;
        switch(page) {
        case HOME:
            if(k==1) go(LIST,note?note-1:0);
            else if(k==2) go(PROFILE);
            else if(k==3) go(WISH);
            else if(!phase && count()==3){ phase=WAIT; note=0; }
            break;
        case LIST:
            if(k==1) go(HOME);
            else if(k==2) pos=(pos+2)%3;
            else if(k==3) pos=(pos+1)%3;
            else if(!phase) go(EDIT,pos);
            break;
        case EDIT:
            if(k>1 && !phase) task[pos]=k-2;
            go(LIST,pos);
            break;
        case PROFILE:
            if(k==1) go(HOME);
            else if(k==2) go(LIST,note?note-1:0);
            else if(k==3) go(WISH);
            break;
        case WISH:
            if(k==1) go(HOME);
            else if(k==2) go(PROFILE);
            break;
        }
    }
};
struct Session {
    Model m{};
    uint32_t rev=0; // retained even across demo reset, so delayed receipts do not match
    bool apply(int action,uint32_t expected){
        if(action>=1 && action<=4){
            int before=m.phase;
            if(action==4 && m.page==HOME && rev==UINT32_MAX) return false;
            m.press(action);
            if(!before && m.phase==WAIT) ++rev;
            return true;
        }
        if(action==9){m=Model{};return true;}
        if(action<5 || action>8 || m.phase!=WAIT || !rev || rev!=expected) return false;
        if(action==5) m.phase=PAID;
        else {m.phase=LOCAL; m.note=action-5; m.task[m.note-1]=TODO;}
        m.go(HOME); return true;
    }
    uint64_t record() const {
        return (uint64_t{0xD601}<<48) | (uint64_t{rev}<<16) | (unsigned)m.saved();
    }
    bool load(uint64_t x){
        if((x>>48)!=0xD601) return false;
        Session t; t.rev=(uint32_t)(x>>16);
        if(!t.m.restore(int(x&65535)) || ((t.m.phase||t.m.note)&&!t.rev)) return false;
        *this=t;return true;
    }
};
// Require a clean release on activation, ignore chords, and never repeat a hold.
struct Buttons {
    int raw=-1; int64_t changed=0; bool armed=false;
    int sample(int mask,int64_t ms){
        if(mask!=raw){raw=mask;changed=ms;}
        if(mask & (mask-1)) armed=false;
        if(ms-changed<35) return 0;
        if(!mask) {armed=true;return 0;}
        if(!armed) return 0;
        armed=false;
        return mask==1 ? 1 : mask==2 ? 2 : mask==4 ? 3 : 4;
    }
};
}
