#include "view.h"
#include "atlas.h"

namespace desk::lcd {
namespace {
using label::Word;
using Color=uint16_t;
constexpr Color rgb(unsigned hex) {
    return ((hex>>8)&0xf800) | ((hex>>5)&0x07e0) | ((hex>>3)&31);
}
constexpr Color ink=rgb(0x173b40), muted=rgb(0x466b69), sea=rgb(0x006d65), mint=rgb(0xc3efe0),
    sky=rgb(0xdbf4ed), paper=rgb(0xfffcf3), white=rgb(0xffffff), cloud=rgb(0xeaf2ee),
    peach=rgb(0xffe3bb), mango=rgb(0xffb645), rust=rgb(0x9c4416), coral=rgb(0xf97039);

Color blend(Color a,Color b,unsigned t) {
    auto channel=[=](unsigned mask) {
        return (((a&mask)*(3-t)+(b&mask)*t)/3)&mask;
    };
    return channel(0xf800)|channel(0x07e0)|channel(0x001f);
}
struct Painter {
    Color *p;
    void dot(int x,int y,Color c) {
        if (unsigned(x)<W && unsigned(y)<H) p[y*W+x]=c;
    }
    void box(int x,int y,int w,int h, Color c,int r=0) {
        for(int j=0;j<h;++j) {
            int dy=j<r ? r-1-j : j>=h-r ? j-h+r : 0, inset=0;
            while ((r-inset)*(r-inset)+dy*dy>r*r) ++inset;
            for (int i=inset;i<w-inset;++i) dot(x+i,y+j,c);
        }
    }
    void oval(int x,int y,int rx,int ry,Color c) {
        for (int j=-ry;j<=ry;++j) for (int i=-rx;i<=rx;++i)
            if (i*i*ry*ry+j*j*rx*rx<=rx*rx*ry*ry) dot(x+i,y+j,c);
    }
    void text(int x,int y,const Word &s,Color c=ink,bool center=true) {
        if (center) x-=s.width/2;
        y-=s.height/2;
        int k=0;
        for(int j=0;j<s.height;++j) for(int i=0;i<s.width;++i,++k) {
            int a=(s.pixels[k/4]>>(2*(k%4)))&3;
            if (!a || unsigned(x+i)>=W || unsigned(y+j)>=H) continue;
            auto &px=p[(y+j)*W+x+i];
            px=a==3 ? c : blend(px,c,a);
        }
    }
    void star(int x,int y,int r,Color c) {
        for(int j=-r;j<=r;++j) {
            int d=j<0?-j:j;
            int half=(r-d)*(r-d)/r;
            box(x-half,y+j,half*2+1,1,c);
        }
    }
    void banner(const Word &title, const Model &m) {
        box(15,14,5,18,sea,2); box(23,19,5,13,coral,2);
        text(36,22,title,ink,false);
        box(229,8,80,29,peach,14);
        // Five-point reward star.
        constexpr int widths[]={0,1,1,2,2,3,9,8,7,6,5,5,5,6,6,6,7};
        for (int j=0;j<17;++j) {
            int u=widths[j];
            for (int i=-u;i<=u;++i)
                if (j<13 || (i<0?-i:i) >= (j-12)*2-1) dot(247+i,14+j,rust);
        }
        text(282,22,m.balance()==6?label::six:label::two,rust);
    }
    void bar(const Word &a,const Word &b,const Word &c,const Word &d,bool enabled=true) {
        const Word *labels[]={&a,&b,&c,&d};
        for(int i=0;i<4;++i) {
            if (!labels[i]->width) continue;
            bool primary=i==3 && enabled;
            box(i*80+4,199,72,36,primary?sea:cloud,11);
            text(i*80+40,217,*labels[i],primary?white:(i==3?muted:ink));
        }
    }
    void tag(int x,int y,const Word &word,Color bg,Color color) {
        box(x,y-11,word.width+18,23,bg,11);
        text(x+9,y,word,color,false);
    }
    void fish(int y,unsigned pose,bool happy,bool sleepy) {
        // Small tangerine goldfish. Only this region changes between animation frames.
        constexpr int lift[]={0,-2,0,2,0};
        y+=lift[pose%5];
        const int x=77;
        const Color orange=rgb(0xff923b), cream=rgb(0xffe9ae), red=rgb(0xe65328);
        const Color aqua=rgb(0x64cbbb);
        for (int i=0;i<3;++i) {
            int bx=i==0?117:i==1?125:113, by=y-(i==0?24:i==1?36:9);
            int r=i==0?4:i==1?2:2;
            oval(bx,by,r,r,aqua); oval(bx,by,r-1,r-1,white);
        }
        star(38,y-31,6,white); star(25,y-20,3,aqua); star(113,y+23,5,white);
        // Lobed tail, dorsal fin, two bands and a shaded belly.
        int tail=lift[(pose+1)%4];
        for(int i=0;i<23;++i) {
            int dy=(22-i)*(12+tail)/22;
            oval(x-48+i,y-dy,5,8,coral); oval(x-48+i,y+dy,5,8,coral);
        }
        oval(x-3,y-25,17,10,coral); oval(x-9,y+26,12,8,red);
        oval(x,y+2,37,29,red); oval(x,y-2,37,28,orange);
        for(int v=-26;v<27;++v) for(int u=-36;u<=35;++u) {
            if(u*u*28*28+(v+2)*(v+2)*37*37>37*37*28*28) continue;
            int bend=u-(v*v)/75;
            if ((bend>=-25 && bend<=-18) || v>=16+(u-9)*(u-9)/121)
                dot(x+u,y+v,cream);
        }
        oval(x-9,y-19,8,3,peach);
        oval(x-17,y+9+tail,10,6,coral);
        oval(x-20,y+8+tail,5,2,mango);
        for(int i=0;i<2;++i) {
            int ex=x+3+21*i;
            if (happy || sleepy || pose==4) {
                for(int j=-4;j<=4;++j)
                    box(ex+j,y-4+(happy?j*j/6:2-j*j/8),1,3,ink);
            } else {
                oval(ex,y-3,4,6,ink); oval(ex+1,y-5,1,2,white);
            }
            oval(ex+(i?3:-4),y+6,5,3,rgb(0xfc6749));
        }
        if (happy) {
            oval(x+14,y+6,5,4,ink); oval(x+14,y+8,3,1,coral);
        } else for (int i=-4;i<=4;++i) box(x+14+i,y+6-i*i/6,1,2,ink);
    }
    void lagoon() {
        box(10,45,300,110,sky,19);
        box(22,139,13,5,mint,2); box(38,139,6,5,mint,2);
        box(273,55,19,5,mint,2); box(263,55,6,5,mint,2);
    }
    void clock(int x,int y,unsigned sec) {
        const Word* digit[]={&label::n0,&label::n1,&label::n2,&label::n3,&label::n4,
            &label::n5,&label::n6,&label::n7,&label::n8,&label::n9};
        text(x-49,y,*digit[sec/600],ink);
        text(x-21,y,*digit[sec/60%10],ink);
        text(x,y,label::colon,sea);
        text(x+21,y,*digit[sec%60/10],ink);
        text(x+49,y,*digit[sec%10],ink);
    }
};
constexpr Word empty{0,0,nullptr};
const Word *const titles[]={&label::math,&label::book,&label::bag};
const Word *const tasks[]={&label::task0,&label::task1,&label::task2};
const Word *const states[]={&label::todoTag,&label::doingTag,&label::doneTag};
const Word *const hints[]={&label::hint0,&label::hint1,&label::hint2};
const Word *const notes[]={&label::note0,&label::note1,&label::note2};
const Word *const eta[]={&label::eta0,&label::eta1,&label::eta2};
const Word *const counts[]={&label::p0,&label::p1,&label::p2,&label::p3};
const Word *const terms[]={&label::shortTerm,&label::middleTerm,&label::longTerm};
const Word *const wishes[]={&label::wish0,&label::wish1,&label::wish2};
const Word *const costs[]={&label::cost0,&label::cost1,&label::cost2};
} // namespace

void Frame::render(const Study &s,unsigned pose) {
    Painter g{pixels};
    g.box(0,0,W,H,paper);
    const auto &m=s.session.m;
    const int j=m.pos,n=m.count();
    if (s.storageError) {
        g.text(160,95,label::error,rust); g.text(160,139,label::fail);
        return;
    }
    if (s.focused) {
        unsigned sec=s.seconds();
        g.banner(!sec?label::timeUp:s.running?label::focus:label::paused,m);
        g.lagoon();
        g.fish(100,pose,!sec,!s.running);
        g.text(211,68,*tasks[j],sea);
        g.clock(211,106,sec);
        g.box(145,137,132,5,rgb(0xb4dfd8),2);
        int w=(duration[j]-sec*1000)*132/duration[j];
        if(w>0) g.box(145,137,w,5,sea,w<4?0:2);
        g.text(160,176,!sec?label::prompt:s.running?label::workMsg:label::pauseMsg,muted);
        g.bar(label::back,!sec?empty:s.running?label::pause:label::play,label::change,label::confirm);
        return;
    }
    switch(m.page) {
    case HOME: {
        int i=s.next();
        bool paid=m.phase==PAID, wait=m.phase==WAIT;
        bool timed=i>=0 && i<2;
        bool continuing=timed && s.left[i]<duration[i];
        g.banner(label::today,m);
        g.lagoon();
        g.fish(101,pose,n==3,false);
        g.tag(145,68,paid?label::won:wait?label::wait:n==3?label::ready:
              m.note==i+1?label::redo:m.task[i]==DOING?label::active:label::upNext,white,sea);
        g.text(145,101,paid?label::success:wait?label::reviewing:n==3?
               (m.note?label::newRound:label::allDone):*titles[i],ink,false);
        g.text(145,131,paid?label::rewardMsg:wait?label::waitMsg:n==3?label::submitMsg:
               continuing && !s.left[i]?label::timeUp:*eta[i],muted,false);
        g.text(17,177,label::progress,ink,false);
        for(int q=0;q<3;++q) g.box(88+55*q,173,49,9,q<n?sea:rgb(0xd9e7e1),4);
        g.text(281,177,*counts[n],sea);
        g.bar(label::items,label::profile,label::wish,paid?label::paid:wait?label::sent:
              n==3?label::submit:i==2?label::open:!s.left[i]?label::check:
              continuing?label::resume:label::start,!m.phase);
        break;
    }
    case LIST:
        g.banner(label::tasks,m);
        for(int i=0;i<3;++i) {
            int y=69+i*50,st=m.task[i];
            bool sel=i==j;
            g.box(10,y-22,300,44,sel?sea:cloud,13);
            g.oval(32,y,10,10,sel?white:sea);
            g.oval(32,y,8,8,sel?sea:cloud);
            if(st==DOING) g.oval(32,y,5,5,sel?mango:sea);
            if(st==DONE) {
                for(int k=0;k<=4;++k) g.box(26+k,y-1+k,2,2,sel?white:sea);
                for(int k=0;k<=7;++k) g.box(30+k,y+3-k,2,2,sel?white:sea);
            }
            g.text(52,y,*tasks[i],sel?white:ink,false);
            bool redo=m.note==i+1 && st!=DONE;
            g.tag(240,y,redo?label::redo:*states[st],redo?peach:st==DONE?mint:white,redo?rust:sea);
        }
        g.bar(label::back,label::prev,label::next,m.phase?label::readonly:label::change,!m.phase);
        break;
    case EDIT:
        g.banner(label::edit,m);
        g.box(10,47,300,141,sky,17);
        g.text(160,78,*titles[j]);
        g.text(160,112,m.note==j+1?*notes[j]:*hints[j],muted);
        g.text(123,154,label::current,muted);
        g.tag(162,154,*states[m.task[j]],white,sea);
        g.bar(label::back,label::todo,j==2?label::doing:!s.left[j]?label::check:
              s.left[j]<duration[j]?label::again:label::timer,label::done);
        break;
    case PROFILE:
        g.banner(label::me,m); g.lagoon();
        g.fish(101,pose,m.phase==PAID,false);
        g.text(205,79,label::name); g.text(205,119,m.phase==PAID?label::many:label::few,rust);
        g.text(160,176,m.phase==PAID?label::got:m.phase==WAIT?label::hold:label::tip,muted);
        g.bar(label::back,label::items,label::wish,empty);
        break;
    case WISH:
        g.banner(label::wishes,m);
        for(int i=0;i<3;++i) {
            int y=65+i*43;
            g.box(10,y-19,300,38,cloud,12);
            g.tag(19,y,*terms[i],white,sea);
            g.text(76,y,*wishes[i],ink,false);
            g.text(273,y,*costs[i],rust);
        }
        g.text(160,184,label::redeem,muted);
        g.bar(label::back,label::profile,empty,empty);
        break;
    }
}
} // namespace desk::lcd
