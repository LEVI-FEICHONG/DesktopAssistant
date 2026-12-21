"""桌面学习伙伴家庭联调服务。只使用 Python 标准库。"""
import argparse
import datetime as dt
import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote

ROOT = Path(__file__).resolve().parent
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS children(id TEXT PRIMARY KEY,name TEXT NOT NULL,avatar TEXT NOT NULL,device_code TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS days(child TEXT NOT NULL REFERENCES children(id),day TEXT NOT NULL,phase TEXT NOT NULL DEFAULT 'open',revision INTEGER NOT NULL DEFAULT 0,version INTEGER NOT NULL DEFAULT 0,note TEXT NOT NULL DEFAULT '',PRIMARY KEY(child,day));
CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,child TEXT NOT NULL,day TEXT NOT NULL,title TEXT NOT NULL,detail TEXT NOT NULL,stars INTEGER NOT NULL CHECK(stars>=0),status TEXT NOT NULL DEFAULT 'todo',FOREIGN KEY(child,day) REFERENCES days(child,day));
CREATE TABLE IF NOT EXISTS submissions(child TEXT NOT NULL,day TEXT NOT NULL,version INTEGER NOT NULL,snapshot TEXT NOT NULL,decision TEXT NOT NULL DEFAULT 'pending',reason TEXT NOT NULL DEFAULT '',created TEXT NOT NULL,PRIMARY KEY(child,day,version),FOREIGN KEY(child,day) REFERENCES days(child,day));
CREATE TABLE IF NOT EXISTS wishes(id TEXT PRIMARY KEY,child TEXT NOT NULL REFERENCES children(id),title TEXT NOT NULL,tier TEXT NOT NULL,cost INTEGER NOT NULL CHECK(cost>0),redeemed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS ledger(id TEXT PRIMARY KEY,child TEXT NOT NULL REFERENCES children(id),type TEXT NOT NULL,amount INTEGER NOT NULL,reason TEXT NOT NULL,ref TEXT NOT NULL,created TEXT NOT NULL,UNIQUE(child,ref));
CREATE TABLE IF NOT EXISTS requests(actor TEXT NOT NULL,key TEXT NOT NULL,digest TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(actor,key));
"""
AVATARS = {"star", "leaf", "moon"}
PHASES = {"todo", "doing", "done"}


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def require(condition, message, status=400):
    if not condition:
        raise Problem(message, status)


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def today():
    return dt.date.today().isoformat()


def day_value(s):
    try:
        require(isinstance(s, str) and dt.date.fromisoformat(s).isoformat() == s, "日期格式无效")
    except (ValueError, TypeError):
        raise Problem("日期格式无效") from None
    return s


def string(v, label, lo=1, hi=80):
    require(isinstance(v, str) and lo <= len(v.strip()) <= hi and not any(ord(c) < 32 for c in v), label + "长度或格式不正确")
    return v.strip()


def integer(v, label, low, high):
    require(type(v) is int and low <= v <= high, label + "超出允许范围")
    return v


def uid():
    return secrets.token_hex(10)


class Store:
    def __init__(self, file, demo=True):
        self.file = str(file)
        Path(file).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.file) as db:
            db.executescript(SCHEMA)
            db.execute("PRAGMA journal_mode=WAL")
            first = not db.execute("SELECT 1 FROM settings WHERE key='parent_code'").fetchone()
            db.execute("INSERT OR IGNORE INTO settings VALUES('parent_code',?)", (secrets.token_hex(16),))
            if first and demo:
                c = self.add_child(db, "小禾", "star")
                self.day(db, c, today())
                for title, detail, reward in [("数学练习", "完成练习册第 32 页", 2), ("快乐阅读", "阅读 20 分钟", 1), ("整理书包", "准备明天的学习用品", 1)]:
                    self.add_task(db, c, today(), title, detail, reward)
                self.entry(db, c, "opening", 2, "演示期初余额", "opening")
                for title, tier, cost in [("周末亲子游戏", "short", 5), ("选一本喜欢的书", "middle", 20), ("全家去海洋馆", "long", 50)]:
                    db.execute("INSERT INTO wishes VALUES(?,?,?,?,?,0)", (uid(), c, title, tier, cost))

    @contextmanager
    def tx(self):
        db = sqlite3.connect(self.file, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def codes(self):
        with self.tx() as db:
            return db.execute("SELECT value FROM settings WHERE key='parent_code'").fetchone()[0], [dict(r) for r in db.execute("SELECT name,device_code FROM children ORDER BY rowid")]

    def actor(self, db, token):
        require(isinstance(token, str) and 1 <= len(token) <= 128 and token.isascii(), "请先登录", 401)
        admin = db.execute("SELECT value FROM settings WHERE key='parent_code'").fetchone()[0]
        if hmac.compare_digest(admin, token):
            return "parent", None
        for r in db.execute("SELECT id,device_code FROM children"):
            if hmac.compare_digest(r["device_code"], token):
                return "device", r["id"]
        raise Problem("访问码无效，请重新登录", 401)

    def add_child(self, db, name, avatar):
        c = uid()
        require(isinstance(avatar, str) and avatar in AVATARS, "形象无效")
        db.execute("INSERT INTO children VALUES(?,?,?,?)", (c, string(name, "昵称", 1, 16), avatar, secrets.token_hex(16)))
        return c

    def day(self, db, c, day):
        require(db.execute("SELECT 1 FROM children WHERE id=?", (c,)).fetchone(), "孩子不存在", 404)
        db.execute("INSERT OR IGNORE INTO days(child,day) VALUES(?,?)", (c, day))
        return db.execute("SELECT * FROM days WHERE child=? AND day=?", (c, day)).fetchone()

    def add_task(self, db, c, day, title, detail, stars):
        ident = uid()
        db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,'todo')", (ident, c, day, title, detail, stars))
        return ident

    def balance(self, db, c):
        return db.execute("SELECT coalesce(sum(amount),0) FROM ledger WHERE child=?", (c,)).fetchone()[0]

    def entry(self, db, child, kind, amount, reason, ref):
        db.execute("INSERT INTO ledger VALUES(?,?,?,?,?,?,?)", (uid(), child, kind, amount, reason, ref, now()))

    def task_rows(self, db, c, day):
        return [dict(r) for r in db.execute("SELECT id,title,detail,stars,status FROM tasks WHERE child=? AND day=? ORDER BY rowid", (c, day))]

    def profile(self, db, c):
        r = db.execute("SELECT id,name,avatar FROM children WHERE id=?", (c,)).fetchone()
        require(r, "孩子不存在", 404)
        return dict(r, balance=self.balance(db, c))

    def model(self, db, role, bound, c=None, day=None):
        if role == "device":
            c, day = bound, today()
        else:
            c = c or db.execute("SELECT id FROM children ORDER BY rowid LIMIT 1").fetchone()
            if isinstance(c, sqlite3.Row):
                c = c[0]
            day = day_value(day or today())
        result = {"role": role, "today": today(), "day": day, "serverTime": now()}
        if role == "parent":
            result["children"] = [self.profile(db, r[0]) for r in db.execute("SELECT id FROM children ORDER BY rowid")]
        if not c:
            return {**result, "child": None, "tasks": [], "wishes": [], "ledger": [], "daily": None, "submissions": []}
        profile = self.profile(db, c)
        daily = dict(self.day(db, c, day))
        tasks = self.task_rows(db, c, day)
        wishes = [dict(r) for r in db.execute("SELECT id,title,tier,cost,redeemed FROM wishes WHERE child=? ORDER BY rowid", (c,))]
        ledger = [dict(r) for r in db.execute("SELECT type,amount,reason,created,ref FROM ledger WHERE child=? ORDER BY rowid DESC LIMIT 100", (c,))]
        subs = [dict(r, snapshot=json.loads(r["snapshot"])) for r in db.execute("SELECT version,snapshot,decision,reason,created FROM submissions WHERE child=? AND day=? ORDER BY version DESC", (c, day))]
        return {**result, "child": profile, "daily": daily, "tasks": tasks, "wishes": wishes, "ledger": ledger, "submissions": subs}

    def native_model(self, db, role, bound):
        # Native device payload: bounded lists, never send family accounts or submission history.
        require(role == "device", "仅限绑定设备", 403)
        day = today()
        profile = self.profile(db, bound)
        daily = dict(self.day(db, bound, day))
        tasks = self.task_rows(db, bound, day)
        wishes = [dict(r) for r in db.execute(
            "SELECT id,title,tier,cost,redeemed FROM wishes WHERE child=? ORDER BY redeemed, rowid LIMIT 24", (bound,))]
        wish_total = db.execute("SELECT count(*) FROM wishes WHERE child=?", (bound,)).fetchone()[0]
        ledger = [dict(r) for r in db.execute(
            "SELECT type,amount,reason,created,ref FROM ledger WHERE child=? ORDER BY rowid DESC LIMIT 12", (bound,))]
        return {"schema": 1, "role": role, "day": day, "child": profile,
                "daily": daily, "tasks": tasks, "wishes": wishes, "wishTotal": wish_total,
                "ledger": ledger, "serverTime": now()}

    def mutate(self, token, body):
        require(isinstance(body, dict), "请求格式无效")
        op = body.get("op")
        key = string(body.get("key"), "请求标识", 8, 100)
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        with self.tx() as db:
            role, bound = self.actor(db, token)
            actor = "parent" if role == "parent" else bound
            past = db.execute("SELECT digest,result FROM requests WHERE actor=? AND key=?", (actor, key)).fetchone()
            if past:
                require(past["digest"] == digest, "请求标识已使用，请刷新", 409)
                return json.loads(past["result"])
            result = self.apply(db, role, bound, op, body)
            db.execute("INSERT INTO requests VALUES(?,?,?,?)", (actor, key, digest, json.dumps(result, ensure_ascii=False)))
            return result

    def apply(self, db, role, bound, op, b):
        device_ops = {"task_status", "submit"}
        parent_ops = {"child_add", "child_edit", "pair_rotate", "task_add", "task_edit", "task_delete", "approve", "return", "adjust", "wish_add", "wish_edit", "wish_delete", "redeem"}
        require(isinstance(op, str) and op in (device_ops if role == "device" else parent_ops), "当前角色无此操作权限", 403)
        if op == "child_add":
            return {"child": self.add_child(db, b.get("name"), b.get("avatar"))}
        c = bound if role == "device" else string(b.get("child"), "孩子标识")
        self.profile(db, c)
        if op == "child_edit":
            avatar = b.get("avatar")
            require(isinstance(avatar, str) and avatar in AVATARS, "形象无效")
            db.execute("UPDATE children SET name=?,avatar=? WHERE id=?", (string(b.get("name"), "昵称", 1, 16), avatar, c))
            return {"ok": True}
        if op == "pair_rotate":
            code = secrets.token_hex(16)
            db.execute("UPDATE children SET device_code=? WHERE id=?", (code, c))
            return {"code": code}
        if op == "adjust":
            amount = integer(b.get("amount"), "星星数量", -999, 999)
            reason = string(b.get("reason"), "原因", 1, 120)
            require(amount != 0, "星星数量不能为 0")
            require(self.balance(db, c) + amount >= 0, "可用星星不足", 409)
            self.entry(db, c, "manual", amount, reason, "manual:" + b["key"])
            return {"ok": True}
        if op.startswith("wish_") or op == "redeem":
            if op in {"wish_add", "wish_edit"}:
                title = string(b.get("title"), "愿望", 1, 32)
                tier = b.get("tier")
                require(isinstance(tier, str) and tier in {"short", "middle", "long"}, "愿望分类无效")
                cost = integer(b.get("cost"), "所需星星", 1, 99999)
            if op == "wish_add":
                db.execute("INSERT INTO wishes VALUES(?,?,?,?,?,0)", (uid(), c, title, tier, cost))
                return {"ok": True}
            w = db.execute("SELECT * FROM wishes WHERE child=? AND id=?", (c, string(b.get("id"), "愿望标识"))).fetchone()
            require(w, "愿望不存在", 404)
            if op == "redeem" and w["redeemed"]:
                return {"ok": True, "already": True}
            require(not w["redeemed"], "已兑换记录不可修改", 409)
            if op == "wish_edit":
                db.execute("UPDATE wishes SET title=?,tier=?,cost=? WHERE id=?", (title, tier, cost, w["id"]))
            elif op == "wish_delete":
                db.execute("DELETE FROM wishes WHERE id=?", (w["id"],))
            else:
                require(self.balance(db, c) >= w["cost"], "可用星星不足", 409)
                self.entry(db, c, "redeem", -w["cost"], "兑换：" + w["title"], "wish:" + w["id"])
                db.execute("UPDATE wishes SET redeemed=1 WHERE id=?", (w["id"],))
            return {"ok": True}
        day = today() if role == "device" else day_value(b.get("day"))
        if role == "device":
            require(b.get("day") == day, "日期已切换，请刷新今天的清单", 409)
        daily = self.day(db, c, day)
        phase = daily["phase"]
        tasks = self.task_rows(db, c, day)
        if op in {"approve", "return"}:
            v = integer(b.get("version"), "提交版本", 1, 2147483647)
            require(v == daily["version"], "该提交已过期，请刷新", 409)
            if op == "approve" and phase == "approved":
                return {"ok": True, "already": True}
            require(phase == "pending", "当前清单不在待审核状态", 409)
            sub = db.execute("SELECT snapshot FROM submissions WHERE child=? AND day=? AND version=?", (c, day, v)).fetchone()
            require(sub, "审核记录缺失", 409)
            if op == "approve":
                reward = sum(t["stars"] for t in json.loads(sub["snapshot"]))
                self.entry(db, c, "reward", reward, day + " 清单审核通过", "daily:" + day)
                db.execute("UPDATE days SET phase='approved',note='',revision=revision+1 WHERE child=? AND day=?", (c, day))
                decision, reason = "approved", ""
            else:
                ids = b.get("ids")
                require(isinstance(ids, list) and 1 <= len(ids) <= len(tasks) and len(set(str(i) for i in ids)) == len(ids) and all(isinstance(i, str) and i in {t["id"] for t in tasks} for i in ids), "请选择需要补做的事项")
                reason = string(b.get("reason"), "退回原因", 1, 160)
                for ident in ids:
                    db.execute("UPDATE tasks SET status='todo' WHERE id=?", (ident,))
                db.execute("UPDATE days SET phase='returned',note=?,revision=revision+1 WHERE child=? AND day=?", (reason, c, day))
                decision = "returned"
            db.execute("UPDATE submissions SET decision=?,reason=? WHERE child=? AND day=? AND version=?", (decision, reason, c, day, v))
            return {"ok": True}
        if op == "submit" and phase in {"pending", "approved"} and type(b.get("version")) is int and b.get("version") in {daily["version"], daily["version"] - 1}:
            return {"ok": True, "already": True}
        require(phase in {"open", "returned"}, "清单已锁定，等待审核或查看结果", 409)
        require(type(b.get("revision")) is int and b["revision"] == daily["revision"], "清单已更新，请刷新后重试", 409)
        if op == "submit":
            require(tasks and all(t["status"] == "done" for t in tasks), "请完成全部事项再提交")
            version = daily["version"] + 1
            db.execute("INSERT INTO submissions VALUES(?,?,?,?,'pending','',?)", (c, day, version, json.dumps(tasks, ensure_ascii=False), now()))
            db.execute("UPDATE days SET phase='pending',version=?,revision=revision+1,note='' WHERE child=? AND day=?", (version, c, day))
            return {"ok": True, "version": version}
        if op in {"task_add", "task_edit"}:
            title = string(b.get("title"), "事项名称", 1, 30)
            detail = string(b.get("detail", ""), "事项说明", 0, 100)
            stars = integer(b.get("stars"), "奖励星星", 0, 99)
        if op == "task_add":
            require(len(tasks) < 30, "每日最多 30 项")
            self.add_task(db, c, day, title, detail, stars)
        else:
            t = next((t for t in tasks if t["id"] == b.get("id")), None)
            require(t, "事项不存在", 404)
            if op == "task_status":
                status = b.get("status")
                require(isinstance(status, str) and status in PHASES, "事项状态无效")
                db.execute("UPDATE tasks SET status=? WHERE id=?", (status, t["id"]))
            elif op == "task_edit":
                # 要求或奖励变更后，重新由孩子确认完成。
                db.execute("UPDATE tasks SET title=?,detail=?,stars=?,status='todo' WHERE id=?", (title, detail, stars, t["id"]))
            elif op == "task_delete":
                db.execute("DELETE FROM tasks WHERE id=?", (t["id"],))
        db.execute("UPDATE days SET revision=revision+1 WHERE child=? AND day=?", (c, day))
        return {"ok": True}


class Handler(BaseHTTPRequestHandler):
    server_version = "DeskFamilyLab"
    def log_message(self, fmt, *args):
        # 不记录认证信息、访问码及请求正文。
        if self.command == "GET" and self.path.startswith("/api/"):
            return
        if self.command == "POST":
            return
        super().log_message(fmt, *args)

    def response(self, code, content, content_type="application/json; charset=utf-8"):
        data = content if isinstance(content, bytes) else json.dumps(content, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def error(self, e):
        if isinstance(e, Problem):
            self.response(e.status, {"error": str(e)})
        else:
            self.response(500, {"error": "服务端操作失败，请检查本机终端。"})
            print(type(e).__name__, flush=True)

    def token(self):
        h = self.headers.get("Authorization", "")
        require(h.startswith("Bearer "), "请先登录", 401)
        return h[7:]

    def do_GET(self):
        try:
            url = urlsplit(self.path)
            p = url.path
            if p == "/api/health":
                return self.response(200, {"ok": True, "service": "DeskFamilyLab"})
            if p in {"/api/state", "/api/pair", "/api/device/state"}:
                q = parse_qs(url.query)
                with self.server.store.tx() as db:
                    role, bound = self.server.store.actor(db, self.token())
                    c = q.get("child", [None])[0]
                    if p == "/api/device/state":
                        result = self.server.store.native_model(db, role, bound)
                    elif p == "/api/pair":
                        require(role == "parent", "无此权限", 403)
                        r = db.execute("SELECT device_code FROM children WHERE id=?", (c,)).fetchone()
                        require(r, "孩子不存在", 404)
                        result = {"code": r[0]}
                    else:
                        result = self.server.store.model(db, role, bound, c, q.get("day", [None])[0])
                return self.response(200, result)
            files = {"/": ("index.html", "text/html"), "/device": ("device.html", "text/html"), "/parent": ("parent.html", "text/html"), "/ui.css": ("ui.css", "text/css"), "/common.js": ("common.js", "application/javascript"), "/device.js": ("device.js", "application/javascript"), "/parent.js": ("parent.js", "application/javascript")}
            require(p in files, "页面不存在", 404)
            file, mime = files[p]
            return self.response(200, (ROOT / "web" / file).read_bytes(), mime + "; charset=utf-8")
        except Exception as e:
            self.error(e)

    def do_POST(self):
        try:
            require(self.path in {"/api/login", "/api/action"}, "接口不存在", 404)
            require(self.headers.get_content_type() == "application/json", "需要 JSON")
            origin = self.headers.get("Origin")
            require(not origin or origin == "http://" + self.headers.get("Host", ""), "跨站请求已拒绝", 403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise Problem("请求长度无效") from None
            require(0 < size <= 32768, "请求过大")
            try:
                body = json.loads(self.rfile.read(size))
            except (ValueError, UnicodeError):
                raise Problem("JSON 格式无效") from None
            require(isinstance(body, dict), "请求格式无效")
            if self.path == "/api/login":
                with self.server.store.tx() as db:
                    role, bound = self.server.store.actor(db, body.get("code"))
                    require(role == body.get("role"), "请使用对应角色的访问码", 403)
                result = {"role": role, "child": bound}
            else:
                result = self.server.store.mutate(self.token(), body)
            self.response(200, result)
        except Exception as e:
            self.error(e)


def make_server(db, host="127.0.0.1", port=8765, demo=True):
    server = ThreadingHTTPServer((host, port), Handler)
    server.store = Store(db, demo)
    return server


def main():
    ap = argparse.ArgumentParser(description="桌面学习伙伴本机家庭服务")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--db", type=Path, default=ROOT / "data" / "family.sqlite3")
    ap.add_argument("--empty", action="store_true", help="首次建立空白数据库，不写入演示数据")
    ap.add_argument("--lan-demo", action="store_true", help="仅在隔离测试局域网开放 HTTP 演示，请勿使用真实儿童数据")
    ap.add_argument("--no-browser", action="store_true")
    arg = ap.parse_args()
    server = make_server(arg.db, "0.0.0.0" if arg.lan_demo else "127.0.0.1", arg.port, not arg.empty)
    admin, devices = server.store.codes()
    url = f"http://127.0.0.1:{server.server_port}"
    print("\n桌面学习伙伴 · 本机联调\n" + url, flush=True)
    print("家长访问码  " + admin, flush=True)
    for item in devices:
        print("设备访问码（" + item["name"] + "）  " + item["device_code"], flush=True)
    if arg.lan_demo:
        print("已开放测试局域网，仅用于虚构数据。移动端请访问此电脑的局域网 IP 和端口。", flush=True)
    if not arg.no_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
