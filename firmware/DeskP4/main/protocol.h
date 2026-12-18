#pragma once
#include "flow.h"
#include <cstring>

namespace desk {
// One command per line. Reject a whole malformed / overlong line.
struct Input {
    char text[64]={};
    unsigned n=0;
    bool discard=false;
    const char* feed(uint8_t byte){
        if(byte=='\n'||byte=='\r'){
            text[n]=0;
            const char *line=discard?"INVALID":n?text:nullptr;
            n=0;discard=false;
            return line;
        }
        if(byte<32 || byte>126 || n>=sizeof(text)-1) discard=true;
        if(!discard)text[n++]=(char)byte;
        return nullptr;
    }
};
struct Command {int code=0; uint32_t version=0;};
enum Extra { HELLO=10,KEYS,PAPER };
inline Command parse(const char *s){
    if(*s>='1' && *s<='4' && !s[1]) return {*s-'0',0};
    if(!std::strcmp(s,"HELLO"))return {HELLO,0};
    if(!std::strcmp(s,"KEYS"))return {KEYS,0};
    if(!std::strcmp(s,"PAPER V2"))return {PAPER,0};
    if(!std::strcmp(s,"RESET DEMO"))return {9,0};
    if(std::strncmp(s,"CHECK ",6))return {};
    s+=6;uint32_t v=0;
    while(*s>='0' && *s<='9'){
        unsigned d=unsigned(*s++-'0');
        if(v>(UINT32_MAX-d)/10)return {};
        v=v*10+d;
    }
    if(!v || *s!=' ' || s[1]<'0'||s[1]>'3'||s[2])return {};
    return {s[1]-'0'+5,v};
}
}
