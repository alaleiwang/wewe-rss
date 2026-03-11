#!/usr/bin/env python3
"""
批量导入微信公众号到 WeWeRSS（第一层：wechat-feeds CSV 已匹配的账号）
- 无网络请求，直接用本地 CSV 数据
- 1秒间隔，顺序导入
- 断点续传：已导入的跳过
"""

import csv, json, time, urllib.request, urllib.error

ACCOUNTS_FILE = "/Users/alalei/.openclaw/workspace/wechat_accounts.txt"
FEEDS_CSV     = "/tmp/wechat_feeds_list.csv"
STATE_FILE    = "/Users/alalei/.openclaw/workspace/wewerss-app/import_state.json"
WEWERSS_URL   = "http://localhost:4000"
AUTH_CODE     = "wewerss20260308"

# ── 加载账号列表 ──────────────────────────────────────────
def load_accounts():
    with open(ACCOUNTS_FILE, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip()]

# ── 加载 wechat-feeds 数据库 ──────────────────────────────
def load_feeds_db():
    db = {}
    with open(FEEDS_CSV, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            db[row["name"].strip()] = row["bizid"].strip()
    return db

# ── 加载/保存进度 ─────────────────────────────────────────
def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"done": {}, "failed": {}, "not_found": []}

def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

# ── tRPC feed.add ─────────────────────────────────────────
def add_feed(bizid, name, retries=3):
    now = int(time.time())
    payload = json.dumps({"0": {"json": {
        "id":       bizid,
        "mpName":   name,
        "mpCover":  "",
        "mpIntro":  "",
        "updateTime": now,
        "syncTime":   now,
        "status":   1,
    }}}).encode()

    for attempt in range(1, retries + 1):
        req = urllib.request.Request(
            f"{WEWERSS_URL}/trpc/feed.add?batch=1",
            data=payload, method="POST")
        req.add_header("authorization", AUTH_CODE)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return True, json.loads(r.read())
        except urllib.error.HTTPError as e:
            body = e.read().decode()
            if e.code == 409 or "already exists" in body.lower() or "Unique" in body:
                return True, "already_exists"   # 已存在视为成功
            if attempt < retries:
                time.sleep(2 ** attempt)        # 指数退避
            else:
                return False, f"HTTP {e.code}: {body[:200]}"
        except Exception as e:
            if attempt < retries:
                time.sleep(2 ** attempt)
            else:
                return False, str(e)

# ── 主流程 ────────────────────────────────────────────────
def main():
    accounts = load_accounts()
    feeds_db = load_feeds_db()
    state    = load_state()

    done_set = set(state["done"].keys())

    # 匹配 + 过滤已完成
    to_import = []
    for name in accounts:
        if name in done_set:
            continue
        if name in feeds_db:
            to_import.append((name, feeds_db[name]))
        elif name not in state["not_found"]:
            state["not_found"].append(name)

    print(f"共 {len(accounts)} 个账号")
    print(f"已导入: {len(done_set)}")
    print(f"本次待导入: {len(to_import)}")
    print(f"未在数据库找到: {len(state['not_found'])}")
    print()

    if not to_import:
        print("✅ 没有新的账号需要导入")
        save_state(state)
        return

    ok = fail = skip = 0

    for i, (name, bizid) in enumerate(to_import, 1):
        print(f"[{i}/{len(to_import)}] {name}  ({bizid})", end="  ")

        success, result = add_feed(bizid, name)

        if success:
            state["done"][name] = {"bizid": bizid, "time": int(time.time())}
            if result == "already_exists":
                print("⏭  已存在")
                skip += 1
            else:
                print("✅")
                ok += 1
        else:
            state["failed"][name] = {"bizid": bizid, "error": result}
            print(f"❌  {result[:80]}")
            fail += 1

        # 每5条保存一次进度
        if i % 5 == 0:
            save_state(state)

        # 间隔：1~2秒随机，避免限流
        time.sleep(1.2 if i % 3 != 0 else 1.8)

    save_state(state)
    print()
    print(f"===== 完成 =====")
    print(f"✅ 新增: {ok}  ⏭  已存在: {skip}  ❌ 失败: {fail}")
    print(f"📋 未在 wechat-feeds 找到的账号: {len(state['not_found'])} 个（见 import_state.json）")

if __name__ == "__main__":
    main()
