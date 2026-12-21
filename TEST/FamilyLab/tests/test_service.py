import concurrent.futures
import tempfile
import unittest
import uuid
import datetime as dt
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Store, Problem, today

class FamilyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "test.sqlite3"
        self.store = Store(self.path)
        self.parent, codes = self.store.codes()
        self.device = codes[0]["device_code"]
        self.child = self.state()["child"]["id"]

    def state(self, token=None, child=None, day=None):
        with self.store.tx() as db:
            role, bound = self.store.actor(db, token or self.parent)
            return self.store.model(db, role, bound, child, day)

    def action(self, op, token=None, key=None, **kw):
        return self.store.mutate(token or self.parent, dict(child=self.child, op=op, key=key or uuid.uuid4().hex, **kw))

    def context(self, token=None):
        m = self.state(token)
        return dict(day=m["day"], revision=m["daily"]["revision"], version=m["daily"]["version"])

    def finish(self, task):
        return self.action("task_status", self.device, id=task, status="done", **self.context(self.device))

    def submit(self):
        return self.action("submit", self.device, **self.context(self.device))

    def test_review_return_and_concurrent_approval(self):
        tasks = self.state()["tasks"]
        with self.assertRaises(Problem): self.submit()
        for t in tasks: self.finish(t["id"])
        self.assertEqual(self.state()["child"]["balance"], 2)
        self.submit()
        self.assertEqual(self.state()["daily"]["phase"], "pending")
        self.assertEqual(self.state()["child"]["balance"], 2)
        with self.assertRaises(Problem): self.finish(tasks[0]["id"])
        self.action("return", ids=[tasks[0]["id"]], reason="请检查计算", **self.context())
        self.assertEqual([t["status"] for t in self.state()["tasks"]], ["todo","done","done"])
        self.assertEqual(self.state()["child"]["balance"],2)
        self.finish(tasks[0]["id"]); self.submit()
        with self.assertRaises(Problem): self.action("approve", day=today(), version=1)
        ctx=self.context()
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            self.assertEqual(len(list(pool.map(lambda _: self.action("approve", **ctx), range(4)))),4)
        m=self.state(self.device)
        self.assertEqual(m["child"]["balance"],6)
        self.assertEqual(m["daily"]["phase"],"approved")
        self.assertEqual(sum(l["type"]=="reward" for l in m["ledger"]),1)
        self.assertEqual(len(m["submissions"]),2)
        wish=m["wishes"][0]
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _:self.action("redeem",id=wish["id"]),range(4)))
        self.assertEqual(self.state()["child"]["balance"],1)
        self.store=Store(self.path)
        self.assertEqual(self.state()["child"]["balance"],1)

    def test_manual_idempotence_reason_and_insufficient(self):
        key=uuid.uuid4().hex
        for _ in range(2): self.action("adjust",key=key,amount=3,reason="主动阅读")
        self.assertEqual(self.state()["child"]["balance"],5)
        with self.assertRaises(Problem): self.action("adjust",key=key,amount=4,reason="主动阅读")
        with self.assertRaises(Problem): self.action("adjust",amount=1,reason=" ")
        with self.assertRaises(Problem): self.action("adjust",amount=-6,reason="测试")
        self.action("adjust",amount=-2,reason="协商调整")
        self.assertEqual(self.state()["child"]["balance"],3)
        with self.assertRaises(Problem):self.action("redeem",id=self.state()["wishes"][0]["id"])

    def test_roles_child_isolation_pair_rotation(self):
        for op in ["approve","adjust","child_add","wish_add","redeem"]:
            with self.assertRaises(Problem): self.action(op,self.device)
        c=self.action("child_add",name="小林",avatar="moon")["child"]
        m=self.state(child=c)
        self.assertEqual(m["child"]["balance"],0)
        self.assertEqual(m["tasks"],[])
        self.assertEqual(self.state(self.device,child=c)["child"]["id"], self.child)
        code=self.store.mutate(self.parent,dict(op="pair_rotate",key=uuid.uuid4().hex,child=c))["code"]
        self.assertEqual(self.state(code)["child"]["name"],"小林")
        old=self.device
        self.device=self.action("pair_rotate")["code"]
        with self.assertRaises(Problem):self.state(old)
        self.assertEqual(self.state(self.device)["child"]["id"],self.child)

    def test_task_management_dates_and_stale_revision(self):
        ctx=self.context()
        self.action("task_add",title="英语",detail="朗读课文",stars=2,**ctx)
        with self.assertRaises(Problem): self.action("task_add",title="写字",detail="",stars=1,**ctx)
        t=self.state()["tasks"][-1]
        self.finish(t["id"])
        self.action("task_edit",id=t["id"], title="英语朗读",detail="两遍",stars=3,**self.context())
        self.assertEqual(self.state()["tasks"][-1]["status"],"todo")
        self.action("task_delete",id=t["id"],**self.context())
        day=(dt.date.fromisoformat(today())+dt.timedelta(days=1)).isoformat()
        m=self.state(day=day)
        self.action("task_add",day=day,revision=m["daily"]["revision"],title="明天任务",detail="",stars=2)
        self.assertEqual(len(self.state(day=day)["tasks"]),1)
        self.assertEqual(len(self.state(self.device)["tasks"]),3)
        with self.assertRaises(Problem):self.action("submit",self.device,day=day,revision=0,version=0)

    def test_wish_crud_and_malformed_data(self):
        self.action("wish_add",title="画画",tier="middle",cost=3)
        w=self.state()["wishes"][-1]
        self.action("wish_edit",id=w["id"],title="手工",tier="short",cost=2)
        self.action("redeem",id=w["id"])
        self.assertEqual(self.state()["child"]["balance"],0)
        with self.assertRaises(Problem):self.action("wish_delete",id=w["id"])
        self.action("wish_add",title="散步",tier="short",cost=2)
        self.action("wish_delete",id=self.state()["wishes"][-1]["id"])
        with self.assertRaises(Problem):self.action("child_add",name="测试",avatar=[])
        with self.assertRaises(Problem):self.action("task_status",self.device,id=self.state()["tasks"][0]["id"],status=[],**self.context())

if __name__=="__main__": unittest.main()
