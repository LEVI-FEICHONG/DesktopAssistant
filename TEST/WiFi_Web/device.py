"""DeskP4 H02 • USB TO UART. Only the verified factory partition is writable."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time

BASE = Path(__file__).resolve().parent.parent / "WiFi_Data"
LEGACY = Path.home() / "DeskP4_WiFi"
PENDING = BASE / "restore.json"
START, SIZE = 0x10000, 0x100000
TRACK = []
SERIAL = None
TOOL = 0

class Stop(Exception):
    pass

def note(line):
    TRACK.append(line)
    print(line, flush=True)

def require(ok, msg):
    if not ok:
        raise Stop(msg)

def pending_file():
    # 旧版中断时只在原位置恢复，所有新备份均保存在 TEST。
    legacy=LEGACY/"restore.json"
    return legacy if not PENDING.exists() and legacy.is_file() else PENDING

def digest(data):
    return hashlib.sha256(data).hexdigest()

def run(args, cwd=None, timeout=180, build=False):
    env = os.environ.copy()
    env.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1", NO_COLOR="1",
               TEMP=str(BASE), TMP=str(BASE), TMPDIR=str(BASE))
    if build:
        env.update(IDF_TARGET="esp32p4", IDF_COMPONENT_MANAGER="1")
        for name in ("SDKCONFIG", "SDKCONFIG_DEFAULTS", "IDF_EXTRA_ACTIONS_PATH"):
            env.pop(name, None)
    try:
        p = subprocess.run(args, cwd=cwd or BASE, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise Stop("操作超时。请检查网络、数据线和串口。") from None
    out = p.stdout.decode("utf-8", errors="replace").replace("\r", "\n")
    if build:
        (BASE / "build-local.log").write_text(out, encoding="utf-8")
        if p.returncode:
            print("本机编译日志", BASE / "build-local.log")
            if re.search(r"Failed to establish|ConnectionError|Connection timed out|SSL:|CERTIFICATE_VERIFY_FAILED|Cannot download|Network is unreachable|Max retries exceeded",out,re.I):
                raise Stop("电脑下载依赖或证书校验失败。尚未写入主板，请检查电脑网络。")
            if re.search("version solving failed|doesn.t match any versions|because project depends",out,re.I):
                raise Stop("ESP-IDF 组件版本解析失败。尚未写入主板，请检查版本和组件源。")
            match=re.search(r"main[.]c:(\d+):(?:\d+:)?\s*(?:fatal )?error:",out)
            where="（main.c 第 "+match[1]+" 行）" if match else ""
            raise Stop("ESP-IDF 编译失败"+where+"，未写入。详细错误保存在本机 build-local.log。")
    if p.returncode:
        if "could not open" in out.lower() or "access is denied" in out.lower():
            raise Stop("串口无法打开。请关闭串口监视器、网页联调页和其他占用软件。")
        if "failed to connect" in out.lower() or "no serial data" in out.lower():
            raise Stop("未进入下载模式。确认 USB TO UART、数据线和自动复位可用。")
        if "secure" in out.lower() or "encrypt" in out.lower():
            raise Stop("检测到安全限制。已停止，禁止强制写入。")
        action=next((x for x in args if x in {"read-flash","write-flash","verify-flash","read_flash","write_flash","verify_flash"}),"IDF")
        raise Stop("%s 未成功（返回码 %d）。请确认使用 ESP-IDF 5.5.7 PowerShell 和稳定的数据线。" % (action,p.returncode))
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", out)

def esptool(port, action, *args):
    require(action in ("read_flash", "write_flash", "verify_flash"), "不支持的操作。")
    cmd = action.replace("_","-") if TOOL >= 5 else action
    return run([sys.executable,"-m","esptool","--chip","esp32p4","--port",port,
                "--baud","460800",cmd,*map(str,args)])

def identify(out):
    rev = re.search(r"ESP32-P4[^\n]*?revision\s+v(\d+)\.(\d+)",out,re.I)
    mac = re.search(r"(?im)^\s*MAC:\s*([0-9a-f]{2}(?::[0-9a-f]{2}){5})\s*$",out)
    require(rev and mac, "无法确认 P4 版本或设备标识，停止写入。")
    require(int(rev[1])==3 and int(rev[2])>=1, "本工具仅用于 ESP32-P4 v3.1 及以上的 v3.x。")
    return digest(mac[1].lower().encode()), "v%s.%s"%rev.groups()

def layout(buf):
    require(len(buf)==4096, "分区表读取不完整。")
    entries = []
    for i in range(0,0xc00,32):
        record = buf[i:i+32]
        if record[:2]==b"\xeb\xeb":
            require(record[16:]==hashlib.md5(buf[:i]).digest(), "分区表校验失败。")
            require(buf[i+32:0xc00]==b"\xff"*(0xc00-i-32), "分区表包含未知数据。")
            break
        magic,kind,sub,addr,size,label,flags = struct.unpack("<HBBII16sI",record)
        require(magic==0x50aa and not flags,"未知或受保护的分区表，已停止。")
        entries.append((kind,sub,addr,size,label.rstrip(b"\0")))
    else:
        raise Stop("未找到分区校验信息。")
    expected = [(1,2,0x9000,0x6000,b"nvs"),(1,1,0xf000,0x1000,b"phy_init"),
                (0,0,START,SIZE,b"factory")]
    require(entries==expected,"分区布局与 DeskP4 标准单应用布局不同，已停止。")
    return digest(buf)

def validate_image(data, name):
    require(112<len(data)<=SIZE and data[0]==0xe9 and data[12:14]==b"\x12\x00"
            and data[32:36]==b"\x32\x54\xcd\xab" and data[80:112].split(b"\0")[0]==name,
            "应用名称、大小或芯片标识不匹配，已停止。")
    # Verify the actual image SHA as well as the later whole-partition readback.
    require(1<=data[1]<=16 and data[23]==1,"固件缺少标准镜像校验。")
    off=24
    for _ in range(data[1]):
        require(off+8<=len(data), "固件段头不完整。")
        off += 8 + struct.unpack_from("<I",data,off+4)[0]
    off = (off+16)&~15
    require(off+32<=len(data) and data[off:off+32]==hashlib.sha256(data[:off]).digest(),
            "固件镜像校验未通过。")

@contextlib.contextmanager
def serial_link(port):
    s=SERIAL.Serial(port=None,baudrate=115200,timeout=0.25,write_timeout=3)
    try:
        s.dtr=False
        s.rts=False
        s.port=port
        s.open()
        s.reset_input_buffer()
        yield s
    finally:
        s.close()

def hello(port):
    with serial_link(port) as s:
        end=time.monotonic()+12
        again=0
        while time.monotonic()<end:
            if time.monotonic()>=again:
                s.write(b"\nHELLO\n")
                again=time.monotonic()+1
            line=s.read_until(b"\n",256).strip()
            if line.startswith(b"#D6 ") and line.endswith(b"NVS_ERROR"):
                raise Stop("原程序报告 NVS_ERROR，停止测试，保留数据。")
            match=re.fullmatch(rb"#D6 (\d+) (\d+) [01] -?\d+ HELLO",line)
            if match:
                return [int(match[1])//16,int(match[2])]
    raise Stop("未收到 #D6 HELLO。请核对端口和 USB TO UART 接口。板上需有支持 #D6 的 DeskP4 打卡程序。")

def inspect(port):
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        pt = Path(tmp)/"partition.bin"
        out=esptool(port,"read_flash","0x8000","0x1000",pt)
        chip,rev=identify(out)
        ptid=layout(pt.read_bytes())
    return chip,rev,ptid

def build():
    idf = Path(os.environ.get("IDF_PATH","")) / "tools" / "idf.py"
    require(idf.is_file(),"未加载 ESP-IDF。请在桌面 ESP-IDF 5.5.7 PowerShell 中运行。")
    version=run([sys.executable,str(idf),"--version"])
    v=re.search(r"ESP-IDF v?(5\.5\.(\d+))",version)
    require(v and int(v[2])>=4, "请选择 ESP-IDF 5.5.7 PowerShell。")
    note("ESP-IDF "+v[1]+" · 正在本机准备联网程序")
    source=Path(__file__).resolve().parent/"firmware"
    files=["CMakeLists.txt","sdkconfig.defaults","dependencies.lock","main/CMakeLists.txt",
           "main/idf_component.yml","main/main.c","main/h02.h","main/captions.h","main/soak.h"]
    key=digest(b"".join((source/f).read_bytes() for f in files)+version.encode()+str(idf).encode())
    folder=BASE/"wifi-build"
    cached=folder/"DeskWiFi.bin"
    stamp=folder/"stamp"
    if cached.is_file() and stamp.is_file():
        data=cached.read_bytes()
        if stamp.read_text(encoding="ascii")==key+digest(data):
            validate_image(data,b"DeskWiFi")
            note("复用本机相同版本已编译的测试程序")
            return cached,digest(data)
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dsc_",dir=BASE,**({"ignore_cleanup_errors":True} if sys.version_info>=(3,10) else {})) as tmp:
        root=Path(tmp)
        for name in files:
            f=root/name
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes((source/name).read_bytes())
        run([sys.executable,str(idf),"build"],cwd=root,timeout=2400,build=True)
        require((root/"dependencies.lock").read_text(encoding="utf-8") ==
                (source/"dependencies.lock").read_text(encoding="utf-8"),
                "构建时依赖锁发生变化。请核对 ESP-IDF 5.5.7 和组件版本，未写入。")
        sdk=(root/"sdkconfig").read_text(encoding="utf-8")
        for option in ("ESP32P4_REV_MIN_301","ESP_CONSOLE_UART_DEFAULT","ESP_HOSTED_CP_TARGET_ESP32C6",
                       "ESP_HOSTED_SDIO_HOST_INTERFACE","PARTITION_TABLE_SINGLE_APP"):
            require("CONFIG_"+option+"=y" in sdk,"编译配置缺少 "+option+"，未写入。")
        table=(root/"build"/"partition_table"/"partition-table.bin").read_bytes()
        layout(table.ljust(4096,b"\xff"))
        data=(root/"build"/"DeskWiFi.bin").read_bytes()
        validate_image(data,b"DeskWiFi")
    cached.write_bytes(data)
    stamp.write_text(key+digest(data),encoding="ascii")
    note("测试镜像校验通过，共 %d 字节。"%len(data))
    return cached,digest(data)

def guard(port, info):
    chip,rev,pt=inspect(port)
    require(chip==info["chip"] and pt==info["ptable"],
            "当前主板或分区表已变化，禁止写入。请接回原板。")

def backup(port,chip,pt,state):
    folder=Path(tempfile.mkdtemp(prefix="backup_",dir=BASE))
    original=folder/"DeskP4.bin"
    note("备份并校验 1 MiB 原应用，期间请保持连接。")
    out=esptool(port,"read_flash",hex(START),hex(SIZE),original)
    require(identify(out)[0]==chip,"备份时主板发生变化。")
    data=original.read_bytes()
    require(len(data)==SIZE,"原应用备份长度不符。")
    validate_image(data,b"DeskP4")
    out=esptool(port,"verify_flash",hex(START),original)
    require(identify(out)[0]==chip,"校验时设备发生变化。")
    info=dict(chip=chip,ptable=pt,state=state,folder=folder.name,sha256=digest(data))
    (folder/"backup.json").write_text(json.dumps(info),encoding="ascii")
    note("备份位置  "+str(original))
    note("原程序备份已与板上内容核对一致。")
    return info

def saved_image(info,folder=None):
    require(re.fullmatch(r"backup_[a-z0-9_]+",info["folder"]), "备份路径异常。")
    original=(folder or BASE)/info["folder"]/"DeskP4.bin"
    data=original.read_bytes()
    require(len(data)==SIZE and digest(data)==info["sha256"],"备份已损坏，停止恢复。")
    validate_image(data,b"DeskP4")
    return original

def write_app(port,fw,expected):
    data=fw.read_bytes()
    require(0<len(data)<=SIZE and digest(data)==expected,"写入前发现文件变化，已停止。")
    esptool(port,"write_flash",hex(START),fw)

def restore(port):
    pending=pending_file()
    info=json.loads(pending.read_text(encoding="ascii"))
    original=saved_image(info,pending.parent)
    note("正在核对主板并恢复原打卡程序，请保持供电。")
    guard(port,info)
    write_app(port,original,info["sha256"])
    out=esptool(port,"verify_flash",hex(START),original)
    require(identify(out)[0]==info["chip"],"恢复后的设备核验失败。")
    # A verified original application must not be overwritten again merely
    # because its UART is busy or its saved user state changed.
    pending.unlink()
    note("原应用已恢复，整段 Flash 校验通过。")
    require(hello(port)==info["state"], "原应用已恢复，但打卡状态或审核版本与测试前不同，请保留备份。")
    note("打卡状态和审核版本与测试前一致。")


@contextlib.contextmanager
def temporary_app(port, record, image, *, before_write=None):
    """Hold exclusive() throughout. The caller supplies a verified diagnostic and digest."""
    require(not pending_file().exists(), "存在待恢复记录，请先恢复原应用。")
    firmware, sha = image
    state = hello(port)
    chip, revision, table = inspect(port)
    require(revision == "v3.2", "首台样机应为 ESP32-P4 v3.2，停止写入。")
    info = backup(port, chip, table, state)
    original = saved_image(info)
    guard(port, info)
    require(hello(port) == state, "原程序状态有变化，停止写入。")
    out = esptool(port, "verify_flash", hex(START), original)
    require(identify(out)[0] == chip, "设备发生变化，停止写入。")
    require(digest(firmware.read_bytes()) == sha, "诊断镜像发生变化。")
    require(not pending_file().exists(), "有未完成的恢复记录。")
    if before_write is not None:
        before_write()
    # Reuse C2's recovery format and lock. Keep this marker across power loss.
    with PENDING.open("x", encoding="ascii") as marker:
        json.dump(info, marker)
        marker.flush()
        os.fsync(marker.fileno())
    record["restore"] = "UNCONFIRMED"
    try:
        write_app(port, firmware, sha)
        yield
    finally:
        restore(port)
        record["restore"] = "VERIFIED"


@contextlib.contextmanager
def exclusive():
    import msvcrt
    BASE.mkdir(parents=True, exist_ok=True)
    with contextlib.ExitStack() as stack:
        for folder in (BASE, LEGACY):
            lock = folder / "control.lock"
            if folder == LEGACY and not lock.is_file():
                continue
            f = stack.enter_context(lock.open("a+b"))
            f.seek(0)
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise Stop("已有调试工具运行，请先等待恢复完成并关闭工具。") from None
        yield


def pack(body):
    name=body.pop("ssid","")
    password=body.pop("password","")
    require(isinstance(name,str) and isinstance(password,str),"无效的热点配置。")
    n=name.encode("utf-8")
    require(1<=len(n)<=32 and not any(x<32 or x==127 for x in n),"热点名称需为 1 至 32 个 UTF-8 字节，不能含控制字符。")
    require(8<=len(password)<=63 and all(32<=ord(x)<=126 for x in password),"建议使用临时 WPA2 热点，密码须为 8 至 63 位可打印 ASCII 字符。")
    return bytearray(b"JOIN "+n.hex().encode()+b" "+password.encode().hex().encode()+b"\n")


def clear(buf):
    buf[:]=b"\0"*len(buf)

FAIL={"NVS_ERR":"存储初始化失败，未擦除数据","MEM_ERR":"内存不足",
      "NETIF_ERR":"网络接口初始化失败","LOOP_ERR":"事件循环失败",
      "RADIO_ERR":"P4 与 C6 无线初始化失败","STORAGE_ERR":"C6 未确认内存模式，未发送密码",
      "EVENT_ERR":"事件注册失败","MODE_ERR":"STA 模式失败","START_ERR":"C6 无线启动失败",
      "INPUT_ERR":"串口配置无效","CONFIG_ERR":"热点设置失败","CONNECT_ERR":"发起连接失败",
      "IP_TIMEOUT":"未在时限内获得 IP","NO_LINK":"三次连接均失败",
      "DROP_ERR":"主动断开未完成","UNSTABLE":"连接在测试中丢失"}

def probe(port,params,mark):
    initialized=False
    sent=False
    steps=[]
    end=time.monotonic()+68
    again=0
    last="等待临时程序启动"
    with serial_link(port) as s:
        while time.monotonic()<end:
            if not sent and time.monotonic()>=again:
                s.write(b"\nWIFI?\n")
                again=time.monotonic()+2
            m=re.fullmatch(rb"#WF ([A-Z_]{2,16}) (-?\d{1,10})",s.read_until(b"\n",240).strip())
            if not m:
                continue
            code=m[1].decode()
            val=int(m[2])
            if code in FAIL:
                raise Stop("%s（%s %d）。"%(FAIL[code],code,val))
            if code=="LCD":
                note("已发送五色色条，显示效果请目视确认。" if val==1 else "SPI 初始化或传输失败，继续通过串口测试网络。")
            elif code=="INIT":
                require(not sent,"主板在联网过程中重启，已停止。")
                initialized=True
                last="P4 与 C6 的 SDIO 通信或扫描"
                note("测试程序已启动，正在初始化板载 C6。")
            elif code=="APS":
                mark(0,"发现 %d 个"%val if val>=0 else "未读到数量")
                note("附近热点数量 %d。"%val if val>=0 else "未读到扫描数量，继续尝试连接。")
                last="等待无线模块就绪"
            elif code=="READY" and val==1 and not sent:
                require(initialized,"初始化回执不完整，未发送密码。")
                sent=True
                s.write(params)
                s.flush()
                clear(params)
                end=time.monotonic()+225
                last="首次连接或 DHCP"
                note("已向设备发送本次临时配置，正在等待获取 IP。")
            elif sent and code=="REASON":
                hint={201:"未找到热点，请检查名称与 2.4 GHz 频段",202:"认证失败，请检查密码和加密设置",
                      15:"握手超时，请检查信号和密码",204:"握手超时，请检查信号和密码",
                      200:"信标超时，请靠近热点"}.get(val,"请检查信号和热点配置")
                note("断开原因码 %d，%s。"%(val,hint))
            elif sent and code in ("IP","DROP","DNS","TCP","DONE"):
                if (code,val)==("IP",1) and not steps:
                    steps.append("IP1")
                    mark(1,"已获取 IP")
                    note("首次连接已获得 IP。")
                    last="等待设备主动断开"
                elif (code,val)==("DROP",1) and steps==["IP1"]:
                    steps.append("DROP")
                    mark(2,"已断开")
                    note("已收到主动断开事件。")
                    last="自动重新连接"
                elif (code,val)==("IP",2) and steps==["IP1","DROP"]:
                    steps.append("IP2")
                    mark(3,"已再次获取 IP")
                    note("自动重连已再次获得 IP。")
                    last="DNS 解析"
                elif code=="DNS" and steps==["IP1","DROP","IP2"] and val in (0,1):
                    steps.append("DNS"+str(val))
                    mark(4,"通过" if val else "失败")
                    if not val:mark(5,"已跳过")
                    note("DNS 解析"+("成功。" if val else "失败，未测试 TCP。"))
                    last="外网 TCP 检测" if val else "等待结束"
                elif code=="TCP" and steps[-1:]==["DNS1"] and val in (0,1):
                    steps.append("TCP"+str(val))
                    mark(5,"端口可达" if val else "未连通")
                    note("www.espressif.com 的 TCP 443 端口"+("可达。" if val else "未连通。"))
                    last="等待结束"
                elif (code,val)==("DONE",1) and steps[-1:] in (["DNS0"],["TCP0"],["TCP1"]):
                    note("局域网接入与主动断开后重连通过。")
                    return steps[-1]=="TCP1"
                else:
                    raise Stop("回执顺序不符合预期，不能判定联网成功。")
    raise Stop("测试超时，停在"+last+"。")
