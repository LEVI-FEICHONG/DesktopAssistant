"""Real HTTP server + native C protocol/model tests. No attached hardware needed."""
import concurrent.futures
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
import uuid
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent))
from server import make_server, today

def key(): return uuid.uuid4().hex

class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.binary=Path(cls.temp.name)/("native_cli.exe" if os.name=="nt" else "native_cli")
        cmd=[os.environ.get("CC","gcc"),"-std=c11","-O2","-Wall","-Wextra","-Werror","-pedantic",
             "-I",str(ROOT/"main"),*shlex.split(os.environ.get("CJSON_CFLAGS","-I/usr/include/cjson")),
             str(ROOT/"main/model.c"),str(ROOT/"tests/model_cli.c"),"-o",str(cls.binary),
             *shlex.split(os.environ.get("CJSON_LIBS","-lcjson")),"-lm"]
        subprocess.run(cmd,check=True)
    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.server=make_server(Path(self.tmp.name)/"family.sqlite3",port=0)
        self.addCleanup(self.server.server_close)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.shutdown)
        self.url=f"http://127.0.0.1:{self.server.server_port}"
        self.parent,codes=self.server.store.codes()
        self.device=codes[0]["device_code"]
        self.child=self.fetch()["child"]["id"]

    def req(self,path,token,body=None,code=200):
        data=None if body is None else json.dumps(body,ensure_ascii=False).encode()
        req=urllib.request.Request(self.url+path,data=data,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,timeout=5) as res:
                self.assertEqual(res.status,code);return json.loads(res.read())
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code,code);return json.loads(e.read())

    def fetch(self): return self.req("/api/device/state",self.device)
    def cli(self,model,args,rc=0):
        out=subprocess.run([str(self.binary),*args],input=json.dumps(model,ensure_ascii=False),text=True,capture_output=True,encoding="utf-8")
        self.assertEqual(out.returncode,rc,out.stderr)
        return json.loads(out.stdout) if rc==0 and out.stdout else None
    def action(self,op,**kw):return self.req("/api/action",self.parent,dict(op=op,key=key(),child=self.child,**kw))
    def context(self,m):return dict(day=m["day"],revision=m["daily"]["revision"],version=m["daily"]["version"])

    def test_core_and_auth(self):
        subprocess.run([str(self.binary),"core"],check=True)
        m=self.fetch();self.assertEqual(self.cli(m,["state"])["balance"],2)
        self.assertNotIn("submissions",m);self.assertNotIn("children",m)
        self.req("/api/device/state",self.parent,code=403)
        self.req("/api/device/state","bad",code=401)
        self.cli(m,["submit"],rc=4)
        other=self.action("child_add",name="另一位",avatar="leaf")["child"]
        self.assertNotEqual(other,self.child)
        self.assertEqual(self.req("/api/device/state?child="+other,self.device)["child"]["id"],self.child)

    def test_roundtrip_review_returns_and_reward(self):
        m=self.fetch()
        old=m
        for t in m["tasks"]:
            m=self.fetch()
            a=self.cli(m,["task",t["id"],"2",key()])
            first=self.req("/api/action",self.device,a)
            self.assertEqual(self.req("/api/action",self.device,a),first)
        stale=self.cli(old,["task",old["tasks"][0]["id"],"1",key()])
        self.req("/api/action",self.device,stale,code=409)
        m=self.fetch();self.assertEqual(self.cli(m,["state"])["done"],3)
        a=self.cli(m,["submit",key()]);self.req("/api/action",self.device,a)
        self.req("/api/action",self.device,a)
        m=self.fetch();self.assertEqual(self.cli(m,["state"])["phase"],1);self.assertEqual(m["child"]["balance"],2)
        self.cli(m,["task",m["tasks"][0]["id"],"0",key()],rc=4)
        self.action("return",ids=[m["tasks"][0]["id"]],reason="请检查计算",**self.context(m))
        m=self.fetch();self.assertEqual(self.cli(m,["state"])["done"],2);self.assertEqual(m["daily"]["note"],"请检查计算")
        self.req("/api/action",self.device,self.cli(m,["task",m["tasks"][0]["id"],"2",key()]))
        m=self.fetch();self.req("/api/action",self.device,self.cli(m,["submit",key()]))
        m=self.fetch()
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda i:self.action("approve",**self.context(m)),range(4)))
        m=self.fetch();result=self.cli(m,["state"])
        self.assertEqual(result["phase"],3);self.assertEqual(result["balance"],6)
        self.action("redeem",id=m["wishes"][0]["id"])
        self.assertEqual(self.cli(self.fetch(),["state"])["balance"],1)

    def test_payload_bounds_and_bad_states(self):
        m=self.fetch()
        for _ in range(27):
            self.action("task_add",title="学"*30,detail="练"*100,stars=99,**self.context(self.fetch()))
        for _ in range(26):self.action("wish_add",title="愿"*32,tier="short",cost=1)
        for _ in range(14):self.action("adjust",amount=1,reason="由"*120)
        m=self.fetch();result=self.cli(m,["state"])
        self.assertEqual((result["tasks"],result["wishes"],result["ledger"]),(30,24,12))
        self.assertEqual(m["wishTotal"],29)
        self.assertLess(len(json.dumps(m,ensure_ascii=False).encode()),65536)
        m["daily"]["phase"]="bad";self.cli(m,["state"],rc=3)
        m=self.fetch();m["child"]["balance"]=-1;self.cli(m,["state"],rc=3)
        m=self.fetch();m["tasks"].append(m["tasks"][0]);self.cli(m,["state"],rc=3)
        m=self.fetch();m["tasks"][0]["stars"]=1.25;self.cli(m,["state"],rc=3)

if __name__=="__main__":unittest.main(verbosity=2)
