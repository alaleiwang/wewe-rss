#!/usr/bin/env python3
"""
用微信读书搜索公众号名字 → 直接拿 mpId → feed.add
完全不依赖文章链接
"""
import json, time, random, sqlite3, urllib.request, urllib.error

DB_PATH      = "/Users/alalei/wewerss-app/data/wewerss.db"
MATCHED_FILE = "/Users/alalei/wewerss-app/matched_accounts.json"
STATE_FILE   = "/Users/alalei/wewerss-app/import_search_state.json"
WEWERSS_URL  = "http://localhost:4000"
AUTH_CODE    = "wewerss20260308"
PLATFORM_URL = "https://weread.111965.xyz"

def get_account():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, token FROM accounts WHERE status=1 LIMIT 1")
    row = cur.fetchone()
    conn.close()
    return row if row else (None, None)

def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"done": {}, "failed": {}, "not_found": []}

def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def search_mp(name, account_id, token):
    """通过微信读书搜索公众号，返回 mpId"""
    import urllib.parse
    encoded = urllib.parse.quote(name)
    url = f"{PLATFORM_URL}/api/v2/platform/search/mp?name={encoded}"
    req = urllib.request.Request(url)
    req.add_header("xid", account_id)
    req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read()), None
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}: {e.read().decode()[:100]}"
    except Exception as ex:
        return None, str(ex)

def get_mp_info_by_link(link, account_id, token):
    """通过文章链接获取公众号信息"""
    payload = json.dumps({"0": {"wxsLink": link}}).encode()
    req = urllib.request.Request(
        f"{WEWERSS_URL}/trpc/platform.getMpInfo?batch=1",
        data=payload, method="POST")
    req.add_header("authorization", AUTH_CODE)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = json.loads(r.read())
            if isinstance(resp, list) and "result" in resp[0]:
                data = resp[0]["result"]["data"]
                return (data[0] if isinstance(data, list) and data else data), None
            if isinstance(resp, list) and "error" in resp[0]:
                return None, resp[0]["error"].get("message", "unknown")
    except Exception as e:
        return None, str(e)
    return None, "empty"

def get_mp_article_then_info(name, account_id, token):
    """用微信读书 API 搜公众号，取最新文章链接，再 getMpInfo"""
    import urllib.parse
    # 微信读书搜公众号
    encoded = urllib.parse.quote(name)
    url = f"{PLATFORM_URL}/api/v2/platform/mp/articles?name={encoded}&count=1"
    req = urllib.request.Request(url)
    req.add_header("xid", account_id)
    req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read())
            articles = data.get("articles") or data.get("items") or []
            if articles:
                link = articles[0].get("url") or articles[0].get("link")
                if link:
                    return get_mp_info_by_link(link, account_id, token)
    except Exception as e:
        pass
    return None, "no articles"

def add_feed(mp_id, name, cover="", intro="", update_time=None):
    now = int(time.time())
    payload = json.dumps({"0": {
        "id":         mp_id,
        "mpName":     name,
        "mpCover":    cover,
        "mpIntro":    intro,
        "updateTime": update_time or now,
        "status":     1,
    }}).encode()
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
        return False, f"HTTP {e.code}: {body[:150]}"
    except Exception as e:
        return False, str(e)

def main():
    account_id, token = get_account()
    if not account_id:
        print("❌ 没有可用账号")
        return

    with open(MATCHED_FILE, encoding="utf-8") as f:
        data = json.load(f)
    not_found = data.get("not_found", [])

    state = load_state()
    done = set(state["done"].keys()) | set(state.get("not_found", []))
    to_do = [n for n in not_found if n not in done]

    print(f"待处理 {len(to_do)} 个\n")
    success = skip = failed = 0

    for i, name in enumerate(to_do, 1):
        print(f"[{i}/{len(to_do)}] {name}", end=" ", flush=True)

        # 直接调平台搜索
        result, err = search_mp(name, account_id, token)
        mp_id = None
        mp_info = {}

        if result:
            # 解析返回结构
            items = result if isinstance(result, list) else result.get("items") or result.get("data") or []
            if isinstance(items, list) and items:
                item = items[0]
                mp_id = item.get("id") or item.get("mpId") or item.get("fakeid")
                mp_info = item
            elif isinstance(result, dict) and result.get("id"):
                mp_id = result["id"]
                mp_info = result

        if not mp_id:
            # 备选：通过 getMpInfo (用搜到的文章)
            mp, err2 = get_mp_article_then_info(name, account_id, token)
            if mp and mp.get("id"):
                mp_id = mp["id"]
                mp_info = mp

        if not mp_id:
            print(f"→ 未找到 ⚠  ({err or 'no result'})")
            state["not_found"].append(name)
            skip += 1
            time.sleep(random.uniform(1, 3))
            continue

        ok, res = add_feed(
            mp_id,
            mp_info.get("name") or name,
            mp_info.get("cover", ""),
            mp_info.get("intro", ""),
            mp_info.get("updateTime"),
        )
        if ok:
            print(f"→ ✅ {mp_info.get('name', name)}")
            state["done"][name] = mp_id
            success += 1
        else:
            print(f"→ ❌ {res}")
            state["failed"][name] = {"mpId": mp_id, "error": str(res)}
            failed += 1

        if i % 10 == 0:
            save_state(state)
            print(f"\n  --- {i}/{len(to_do)}: ✅{success} ⚠{skip} ❌{failed} ---\n")

        time.sleep(random.uniform(2, 4))

    save_state(state)
    print(f"\n完成！✅{success} ⚠未找到{skip} ❌失败{failed}")

if __name__ == "__main__":
    main()
