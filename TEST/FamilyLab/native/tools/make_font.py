"""Generate LVGL 9 plain 2-bpp fonts from OFL Noto Sans CJK SC.
Default: all UI/seed characters + printable ASCII; --gb2312 expands dynamic CJK coverage.
Requires Pillow; checked-in output allows building without Python/Pillow/TTF.
"""
import argparse
from pathlib import Path
from PIL import Image, ImageFont, ImageDraw
ROOT=Path(__file__).resolve().parents[1]

def font_data(path,index,name,size,chars,fallback=None):
    f=ImageFont.truetype(str(path),size,index=index)
    chars=sorted(set(chars))
    bitmap=bytearray();glyphs=[(0,0,0,0,0,0)]
    upper=lower=0
    for ch in chars:
        l,t,r,b=f.getbbox(ch,anchor='ls')
        w,h=max(0,r-l),max(0,b-t)
        advance=round(f.getlength(ch)*16)
        if w and h:
            im=Image.new('L',(w,h))
            ImageDraw.Draw(im).text((-l,-t),ch,font=f,fill=255,anchor='ls')
            pix=[(v*3+127)//255 for v in im.getdata()]
            data=bytes(sum((pix[i+k] if i+k<len(pix) else 0)<<(6-2*k) for k in range(4)) for i in range(0,len(pix),4))
        else:
            w=h=0;data=b'';l=b=0
        glyphs.append((len(bitmap),advance,w,h,l,-b));bitmap.extend(data)
        if h:upper=max(upper,-t);lower=max(lower,b)
    if len(bitmap)>=1048576:raise ValueError('bitmap exceeds LV_FONT_FMT_TXT_LARGE=0')
    start=ord(chars[0]);length=ord(chars[-1])-start+1
    assert length<=65535
    lines=['static const uint8_t '+name+'_bitmap[] = {']
    lines+=['    '+','.join('0x%02x'%v for v in bitmap[i:i+24])+',' for i in range(0,len(bitmap),24)]
    lines+=['};','static const lv_font_fmt_txt_glyph_dsc_t '+name+'_dsc[] = {']
    lines+=['    {.bitmap_index=%d,.adv_w=%d,.box_w=%d,.box_h=%d,.ofs_x=%d,.ofs_y=%d},'%g for g in glyphs]
    lines+=['};','static const uint16_t '+name+'_unicode[] = {']
    lines+=['    '+','.join(str(ord(c)-start) for c in chars[i:i+24])+',' for i in range(0,len(chars),24)]
    lines+=['};',f"static const lv_font_fmt_txt_cmap_t {name}_cmap[] = {{{{.range_start={start},.range_length={length},.glyph_id_start=1,.unicode_list={name}_unicode,.list_length={len(chars)},.type=LV_FONT_FMT_TXT_CMAP_SPARSE_TINY}}}};",
         f"static const lv_font_fmt_txt_dsc_t {name}_fmt = {{.glyph_bitmap={name}_bitmap,.glyph_dsc={name}_dsc,.cmaps={name}_cmap,.cmap_num=1,.bpp=2,.bitmap_format=LV_FONT_FMT_TXT_PLAIN}};",
         f"const lv_font_t {name} = {{.get_glyph_dsc=lv_font_get_glyph_dsc_fmt_txt,.get_glyph_bitmap=lv_font_get_bitmap_fmt_txt,.line_height={upper+lower+4},.base_line={lower+2},.dsc=&{name}_fmt"+(f",.fallback=&{fallback}" if fallback else "")+"};"]
    print(name,len(chars),'glyphs',len(bitmap),'bitmap bytes')
    return '\n'.join(lines)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('font',type=Path);p.add_argument('--index',type=int,default=0);p.add_argument('--gb2312',action='store_true')
    a=p.parse_args()
    coverage=set(chr(i) for i in range(32,127))
    coverage.update(c for c in (ROOT/'main/ui.c').read_text('utf-8') if ord(c)>=160 and ord(c)<65536)
    coverage.update('小禾数学练习完成练习册第页快乐阅读分钟整理书包准备明天的学习用品周末亲子游戏选一本喜欢的书全家去海洋馆小林请检查计算主动阅读双方确认调整')
    if a.gb2312:
        for hi in range(0xb0,0xd8):
            for lo in range(0xa1,0xff):
                try:coverage.add(bytes([hi,lo]).decode('gb2312'))
                except UnicodeDecodeError:pass
    data=['/* Generated from Noto Sans CJK SC, SIL OFL 1.1; see FONT_LICENSE.txt. */','#include "lvgl.h"']
    data.append(font_data(a.font,a.index,'desk_font_20',20,coverage,'lv_font_source_han_sans_sc_16_cjk'))
    data.append(font_data(a.font,a.index,'desk_mascot_112',112,'★●☾'))
    (ROOT/'main/desk_font.c').write_text('\n\n'.join(data)+'\n',encoding='utf-8')
if __name__=='__main__':main()
