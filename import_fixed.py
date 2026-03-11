#!/usr/bin/env python3
"""
批量导入微信公众号到 WeWeRSS
修复版：tRPC body 格式为 {"0": input}，而非 {"0": {"json": input}}
断点续传，跳过已完成的
"""
import json, time, urllib.request, urllib.error

MATCHED_FILE = "/Users/alalei/.openclaw/workspace/wewerss-app/matched_accounts.json"
STATE_FILE   = "/Users/alalei/.openclaw/workspace/wewerss-app/import_state2.json"
WEWERSS_URL  = "http://localhost:4000"
AUTH_CODE    = "wewerss20260308"
DELAY        = 1.5  # 秒

def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"done": {}, "failed": {}}

def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def add_feed(bizid, name, retries=3):
    now = int(time.time())
    payload = json.dumps({"0": {
        "id":         bizid,
        "mpName":     name,
        "mpCover":    "",
        "mpIntro":    "",
        "updateTime": now,
        "status":     1,
    }}).encode()

    for attempt in range(1, retries + 1):
        req = urllib.request.Request(
            f"{WEWERSS_URL}/trpc/feed.add?batch=1",
            data=payload, method="POST")
        req.add_header("authorization", AUTH_CODE)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                resp = json.loads(r.read())
                if isinstance(resp, list) and "result" in resp[0]:
                    return True, resp[0]["result"]["data"]
                return False, str(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode()
            if "already" in body.lower() or "Unique" in body:
                return True, "already_exists"
            if attempt < retries:
                time.sleep(2 ** attempt)
            else:
                return False, f"HTTP {e.code}: {body[:200]}"
        except Exception as ex:
            if attempt < retries:
                time.sleep(2 ** attempt)
            else:
                return False, str(ex)

def main():
    with open(MATCHED_FILE, encoding="utf-8") as f:
        data = json.load(f)

    matched = data.get("matched", {})
    state   = load_state()
    done    = set(state["done"].keys())

    to_import = [(name, info["bizid"]) for name, info in matched.items() if name not in done]

    print(f"匹配到 {len(matched)} 个，已完成 {len(done)} 个，本次导入 {len(to_import)} 个\n")

    success = 0
    failed  = 0

    for i, (name, bizid) in enumerate(to_import, 1):
        print(f"[{i}/{len(to_import)}] {name} ({bizid}) ...", end=" ", flush=True)
        ok, result = add_feed(bizid, name)
        if ok:
            print("✅")
            state["done"][name] = bizid
            success += 1
        else:
            print(f"❌ {result}")
            state["failed"][name] = {"bizid": bizid, "error": str(result)}
            failed += 1

        if i % 10 == 0:
            save_state(state)
            print(f"  --- 进度 {i}/{len(to_import)}: 成功{success} 失败{failed} ---")

        time.sleep(DELAY)

    save_state(state)
    print(f"\n完成！成功: {success} / 失败: {failed}")

if __name__ == "__main__":
    main()
