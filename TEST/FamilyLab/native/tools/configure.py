"""Generate private LAN-demo credentials. Never print or commit this file."""
import getpass
import ipaddress
import re
from pathlib import Path

def cstr(s):
    return '"' + ''.join('\\x%02x' % b for b in s.encode('utf-8')) + '"'

def main():
    p = Path(__file__).resolve().parents[1] / 'main' / 'local_config.h'
    if p.exists() and input('本机配置已存在，覆盖？(y/N) ').strip().lower() != 'y':
        return
    ssid = input('测试 WiFi SSID: ')
    pw = getpass.getpass('测试 WiFi 密码: ')
    ip = ipaddress.IPv4Address(input('运行 FamilyLab 的电脑局域网 IPv4: ').strip())
    port = int(input('端口（默认8765）: ').strip() or '8765')
    code = getpass.getpass('该孩子的设备访问码（不是家长访问码）: ').strip()
    private = any(ip in ipaddress.IPv4Network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
    if not private or not 1 <= port <= 65535 or not 1 <= len(ssid.encode()) <= 32 or not 8 <= len(pw.encode()) <= 63 or not re.fullmatch(r'[0-9a-f]{32}',code):
        raise SystemExit('仅支持私有 IPv4、WPA2/WPA3 测试热点及32位十六进制设备码。')
    p.write_text('#pragma once\n#define DESK_WIFI_SSID '+cstr(ssid)+'\n#define DESK_WIFI_PASSWORD '+cstr(pw)+'\n#define DESK_SERVER '+cstr(f'http://{ip}:{port}')+'\n#define DESK_ACCESS_CODE '+cstr(code)+'\n',encoding='ascii')
    print('已生成本机私有配置。固件包含演示访问码，请勿分享 build 文件或提交 local_config.h。')
if __name__=='__main__': main()
