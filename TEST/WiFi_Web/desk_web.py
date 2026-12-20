"""DesktopAssistant local Wi-Fi console. Open via Start.cmd or IDF PowerShell."""
import contextlib
import http.server
import json
import os
import re
import secrets
import sys
import threading
import time
import webbrowser
from importlib import metadata
from pathlib import Path

sys.dont_write_bytecode=True
import device as d

ROOT=Path(__file__).resolve().parent
NAMES=["热点扫描","首次连接","主动断开","自动重连","DNS 解析","TCP 443"]
RESULT=d.BASE/"DeskP4_WiFi_Web_Result.txt"
lock=threading.RLock()
data=dict(mode="idle",stage=-1,busy=False,ports=[],port="",detail="请选择 USB TO UART 对应的串口。",
          logs=[],checks=["待测试"]*6,verdict="",backup=False,restored=False,rev="",env="",error="",saved="",failedStage=-1)
ready=None
seen=0
running=None

def update(**kw):
    with lock:
        data.update(kw)

def log(msg):
    with lock:
        data["logs"].append([time.strftime("%H:%M:%S"),msg])
        data["logs"]=data["logs"][-100:]
d.note=log

def phase(stage,msg):
    update(stage=stage,detail=msg)
    log(msg)

def problem(e):
    if isinstance(e,d.Stop):return str(e)
    if type(e).__name__ in ("SerialException","SerialTimeoutException","PermissionError"):
        return "串口无法打开或操作被拒绝。请关闭串口监视器和原来的串口网页，检查 USB 数据线及文件权限。"
    if isinstance(e,FileNotFoundError):return "没有找到所需文件，请完整解压并检查 ESP-IDF 和本机备份目录。"
    return "操作中断（"+type(e).__name__+"）。请检查数据线、磁盘空间、工程路径和 ESP-IDF 环境。"

def ports():
    from serial.tools.list_ports import comports
    return sorted({p.device.upper() for p in comports() if re.fullmatch(r'COM[0-9]+',p.device,re.I)},key=lambda p:int(p[3:]))

def detect():
    try:
        import serial
        d.SERIAL=serial
        d.TOOL=int(metadata.version("esptool").split(".")[0])
        d.require(d.TOOL in (4,5),"esptool 版本不匹配，请使用 ESP-IDF 5.5.7。")
        found=ports()
        update(ports=found,env="")
        if not d.pending_file().exists():
            d.require((Path(os.environ.get("IDF_PATH",""))/"tools"/"idf.py").is_file(),
                      "未激活 ESP-IDF。请从 5.5.7 IDF PowerShell 启动。")
    except Exception as e:
        update(env=str(e) if isinstance(e,d.Stop) else "缺少串口或烧录工具。请用 ESP-IDF 5.5.7 PowerShell 启动。")

def snapshot():
    global seen
    with lock:
        seen=time.monotonic()
        return dict(data,logs=data["logs"][:],checks=data["checks"][:],folder=str(d.BASE))

def mark(index,value):
    with lock:
        data['checks'][index]=value

def report(manual=False):
    s=snapshot()
    lines=["桌面助手  /  Wi-Fi 联网测试",time.strftime("%Y-%m-%d %H:%M:%S"),
           "H02 横屏 · 用户已确认画面与方向正常","串口  "+s['port']+"   P4 "+s['rev'],
           "网络结果  "+(s["verdict"] or "未完成"),
           "原应用与打卡状态  "+("恢复校验通过" if s['restored'] else "未确认恢复" if d.pending_file().exists() or s["stage"]>=4 else "未执行恢复")]
    if s["env"]:lines.append("运行环境  "+s["env"])
    if s["error"]:lines.append("错误  "+s["error"])
    lines.extend(name+"  "+val for name,val in zip(NAMES,s["checks"]))
    lines.extend(t+"  "+msg for t,msg in s['logs'])
    try:
        folder=d.BASE/"reports"
        folder.mkdir(exist_ok=True)
        prefix="Record_" if manual else "WiFi_"
        archive=folder/(prefix+time.strftime("%Y%m%d_%H%M%S")+"_"+str(time.time_ns()%1000000000)+".txt")
        text="\n".join(lines)+"\n"
        archive.write_text(text,encoding="utf-8-sig")
    except OSError:
        msg="记录保存失败，请检查 TEST 目录权限和磁盘空间。"
        log(msg)
        update(saved=msg)
        if manual:raise d.Stop(msg)
        return
    msg="记录已保存到 reports\\"+archive.name
    if not manual:
        try:
            RESULT.write_text(text,encoding="utf-8-sig")
        except OSError:
            msg+="。最新结果文件未更新，请查看该记录。"
    update(saved=msg)
    log(msg)

pack = d.pack

def prepare(port):
    global ready
    ready=None
    update(logs=[],checks=["待测试"]*6,verdict="",backup=False,restored=False,error="",rev="",saved="",failedStage=-1)
    log("H02 屏幕画面和方向已由用户确认，沿用标准横屏。")
    phase(0,"正在读取 DeskP4 握手与分区表，主板会自动重启。")
    state=d.hello(port)
    log("已收到 #D6 HELLO")
    chip,rev,pt=d.inspect(port)
    update(rev=rev)
    log("ESP32-P4 "+rev+" · 标准单应用分区")
    phase(1,"首次编译会从电脑下载乐鑫组件，请保持电脑联网。")
    fw,sha=d.build()
    phase(2,"正在备份并核对原应用，请保持连接。")
    info=d.backup(port,chip,pt,state)
    ready=(port,info,fw,sha)
    update(mode="ready",backup=True,detail="原应用已备份并通过校验。请在本机输入 2.4 GHz 热点信息。")

def recover(port):
    update(mode="work",busy=True)
    phase(5,"正在恢复原程序并校验打卡状态，请勿断电。")
    d.restore(port)
    update(restored=True)
    log("原应用与打卡状态校验通过。")

def start(port,params):
    global ready
    d.require(ready is not None and ready[0]==port,"请先为当前串口检查主板和备份。")
    _,info,fw,sha=ready
    ready=None
    phase(3,"正在复核主板和备份，请勿拔线或关闭启动窗口。")
    d.guard(port,info)
    original=d.saved_image(info)
    d.require(d.hello(port)==info["state"],"打卡状态发生变化，未写入，请重新准备。")
    out=d.esptool(port,"verify_flash",hex(d.START),original)
    d.require(d.identify(out)[0]==info["chip"],"设备发生变化，未写入。")
    d.validate_image(fw.read_bytes(),b"DeskWiFi")
    d.require(d.digest(fw.read_bytes())==sha,"测试程序发生变化，未写入。")
    with lock:
        d.require(time.monotonic()-seen<8,"网页已离开，取消烧录。")
    # 独占创建恢复记录，恢复时复核设备指纹、分区与原应用。
    d.require(not d.pending_file().exists(),"有未完成的恢复记录，已取消写入。")
    with d.PENDING.open("x",encoding="ascii") as f:
        json.dump(info,f)
        f.flush()
        os.fsync(f.fileno())
    try:
        log("临时写入 P4 的 factory 应用区。")
        d.write_app(port,fw,sha)
        phase(4,"正在检查无线模块、获取 IP 并测试重连。请保持供电。")
        ok=d.probe(port,params,mark)
        update(verdict="局域网重连与外网端口检测通过" if ok else "局域网重连通过，外网端口未确认")
    except Exception as e:
        update(verdict="联网测试未完成",failedStage=data['stage'])
        log("测试未完成，正在尝试恢复。"+problem(e))
        raise
    finally:
        d.clear(params)
        recover(port)

def worker(op,port,params):
    global running,ready
    try:
        if op=="prepare":prepare(port)
        else:
            if op=="restore":recover(port)
            else:start(port,params)
            update(mode="done",stage=6,detail="原应用已恢复，打卡状态与审核版本核对一致。")
    except Exception as e:
        why=problem(e)
        log(why)
        ready=None
        if d.pending_file().exists():
            update(mode="recovery",detail="存在待恢复备份。接回原板，选择对应串口，再点击“恢复原程序”。",error=why)
        else:
            update(mode="error",error=why,detail="请查看操作记录。")
    finally:
        d.clear(params)
        with lock:
            if op!="prepare" or data["mode"]=="error":report()
            update(busy=False)
            running=None

def dispatch(body):
    global running
    with lock:
        op=body.get("op")
        mode=data["mode"]
        if op=="folder":
            try:os.startfile(str(d.BASE))
            except OSError:raise d.Stop("无法打开文件夹，请复制页面上的目录地址。") from None
            return
        d.require(not data["busy"],"上一项操作尚未完成。")
        d.require(running is None,"正在测试，请等本次完成。")
        if op=="save":
            report(manual=True)
            return
        if op=="refresh":
            detect()
            return
        d.require(op in ("prepare","start","restore"),"操作不支持。")
        d.require(not data['env'],data['env'])
        port=body.get("port")
        d.require(port in data["ports"] and port in ports(),"没有找到该串口，请刷新列表。")
        d.require((op=="restore")==d.pending_file().exists(),"恢复记录已变化，请重新启动控制台检查。")
        if op=="start":
            d.require(mode=="ready" and port==data["port"] and body.get("confirm") is True,"请检查当前板并确认临时烧录。")
        if op=="restore":d.require(body.get("confirm") is True,"请确认接回原板。")
        params=pack(body) if op=="start" else bytearray()
        update(mode="work",busy=True,port=port,error="")
        running=threading.Thread(target=worker,args=(op,port,params),daemon=False)
        running.start()

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def valid(self):
        return self.headers.get("Host")==self.server.host
    def reply(self,code,payload,kind="application/json"):
        raw=payload if isinstance(payload,bytes) else json.dumps(payload,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",kind+"; charset=utf-8")
        self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'; script-src 'nonce-"+self.server.key+"'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        with contextlib.suppress(ConnectionError):self.wfile.write(raw)
    def do_GET(self):
        if not self.valid():return self.reply(403,{})
        if self.path=="/":
            return self.reply(200,self.server.page,"text/html")
        if self.path=="/state" and self.headers.get("X-Desk")==self.server.key:
            return self.reply(200,snapshot())
        self.reply(404,{})
    def do_POST(self):
        if not self.valid() or self.path!="/action" or self.headers.get("X-Desk")!=self.server.key or self.headers.get("Origin")!="http://"+self.server.host:
            return self.reply(403,{})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=512 or self.headers.get_content_type()!="application/json":raise ValueError()
            body=json.loads(self.rfile.read(n))
            if not isinstance(body,dict):raise ValueError()
            dispatch(body)
            return self.reply(200,{"ok":True})
        except d.Stop as e:return self.reply(409,{"error":str(e)})
        except Exception:return self.reply(400,{"error":"无法完成请求，请刷新页面和串口列表。"})

def server():
    local_server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
    local_server.host="127.0.0.1:%d"%local_server.server_port
    local_server.key=secrets.token_hex(24)
    local_server.page=(ROOT/"index.html").read_bytes().replace(b"__SESSION__",local_server.key.encode())
    return local_server

def serve():
    pending=d.pending_file()
    if pending.exists():
        source="旧版" if pending.parent==d.LEGACY else "上次"
        update(mode="recovery",detail="检测到"+source+"中断的测试。请接回原板，选择串口并恢复原程序。")
        log("检测到"+source+"待恢复记录，先恢复原程序。")
    detect()
    log("H02 屏幕画面和方向已由用户确认，沿用标准横屏。")
    http=server()
    url="http://"+http.host+"/"
    print("DeskP4   "+url+"\n请在测试结束、恢复完成后再关闭本窗口。",flush=True)
    threading.Timer(0.4,lambda:webbrowser.open(url)).start()
    try:http.serve_forever()
    except KeyboardInterrupt:
        print("等待当前操作结束。")
    finally:
        http.server_close()
        if running:running.join()
    return 0

def prepare_output():
    d.BASE.mkdir(exist_ok=True,parents=True)
    # 本地备份和设备信息不应随项目源码提交。
    with contextlib.suppress(FileExistsError):
        with (d.BASE/".gitignore").open("x",encoding="ascii") as f:f.write("*\n")
    (d.BASE/"reports").mkdir(exist_ok=True)

def main():
    import argparse
    parser=argparse.ArgumentParser(description="DeskP4 Wi-Fi 联调")
    parser.add_argument("--build-only",action="store_true",help="仅编译并校验测试应用，不连接串口")
    args=parser.parse_args()
    if os.name!="nt":
        print("请在连接开发板的 Windows 电脑上运行 Start.cmd。")
        return 1
    import msvcrt
    with contextlib.ExitStack() as stack:
        try:
            prepare_output()
            guards=[stack.enter_context((d.BASE/"control.lock").open("a+b"))]
            legacy=d.LEGACY/"control.lock"
            if not args.build_only and legacy.is_file():
                guards.append(stack.enter_context(legacy.open("r+b")))
        except OSError as e:
            print("无法初始化本机目录，请检查磁盘和写入权限。",d.BASE,e)
            return 1
        for guard in guards:
            guard.seek(0)
            try:msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:
                print("另一个调试窗口正在运行，请先等待它恢复原程序并关闭旧窗口。")
                return 1
        print("本机输出目录",d.BASE,flush=True)
        if args.build_only:
            d.note=lambda msg: print(msg,flush=True)
            try:
                image,_=d.build()
            except Exception as error:
                print(problem(error),file=sys.stderr)
                return 1
            print("镜像",image)
            return 0
        return serve()

if __name__=="__main__":sys.exit(main())
