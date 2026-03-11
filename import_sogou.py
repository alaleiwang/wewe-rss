#!/usr/bin/env python3
"""
通过搜狗微信搜索补全 not_found 公众号
流程：搜狗搜索 → 拿文章链接 → WeWeRSS platform.getMpInfo → feed.add
"""
import json, time, random, urllib.request, urllib.error, urllib.parse
import requests
from bs4 import BeautifulSoup

MATCHED_FILE  = "/Users/alalei/.openclaw/workspace/wewerss-app/matched_accounts.json"
STATE_FILE    = "/Users/alalei/.openclaw/workspace/wewerss-app/import_sogou_state.json"
WEWERSS_URL   = "http://localhost:4000"
AUTH_CODE     = "wewerss20260308"

SOGOU_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://weixin.sogou.com/",
}

def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"done": {}, "failed": {}, "no_article": []}

def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def sogou_search(name):
    """搜索公众号，返回最新文章链接"""
    url = f"https://weixin.sogou.com/weixin?type=1&query={urllib.parse.quote(name)}&ie=utf8"
    try:
        r = requests.get(url, headers=SOGOU_HEADERS, timeout=15, allow_redirects=True)
        if r.status_code != 200:
            return None
        soup = BeautifulSoup(r.text, "html.parser")
        # 找公众号结果中的文章链接
        for a in soup.select("a[href*='mp.weixin.qq.com/s']"):
            href = a.get("href", "")
            if href.startswith("http") and "mp.weixin.qq.com/s" in href:
                return href
        # 备选：找搜狗代理链接
        for a in soup.select("a[href*='weixin.sogou.com/link']"):
            href = a.get("href", "")
            if href:
                return href
    except Exception as e:
        print(f"    搜狗请求失败: {e}")
    return None

def get_mp_info(wx_link):
    """通过文章链接获取公众号信息"""
    payload = json.dumps({"0": {"wxsLink": wx_link}}).encode()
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
                if isinstance(data, list) and data:
                    return data[0]
                return data
            if isinstance(resp, list) and "error" in resp[0]:
                return {"_error": resp[0]["error"].get("message", "unknown")}
    except Exception as e:
        return {"_error": str(e)}
    return None

def add_feed(mp_info, name):
    """添加订阅"""
    now = int(time.time())
    payload = json.dumps({"0": {
        "id":         mp_info.get("id", ""),
        "mpName":     mp_info.get("name") or name,
        "mpCover":    mp_info.get("cover", ""),
        "mpIntro":    mp_info.get("intro", ""),
        "updateTime": mp_info.get("updateTime") or now,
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
    with open(MATCHED_FILE, encoding="utf-8") as f:
        data = json.load(f)
    not_found = data.get("not_found", [])
    state = load_state()
    done = set(state["done"].keys()) | set(state.get("no_article", []))

    to_do = [n for n in not_found if n not in done]
    print(f"not_found 共 {len(not_found)} 个，已处理 {len(done)} 个，本次 {len(to_do)} 个\n")

    success = skip = failed = 0

    for i, name in enumerate(to_do, 1):
        print(f"[{i}/{len(to_do)}] {name}", end=" ", flush=True)

        # 1. 搜狗搜索
        link = sogou_search(name)
        if not link:
            print("→ 搜狗无结果 ⚠")
            state["no_article"].append(name)
            skip += 1
            time.sleep(random.uniform(2, 4))
            continue

        print(f"→ 有链接", end=" ", flush=True)

        # 2. 获取公众号信息
        mp = get_mp_info(link)
        if not mp or "_error" in mp:
            err = mp.get("_error", "unknown") if mp else "null"
            print(f"→ getMpInfo失败: {err[:80]} ❌")
            state["failed"][name] = {"link": link, "error": err}
            failed += 1
            # 如果是无可用账号，后续全部会失败，提前报警
            if "账号" in err or "account" in err.lower():
                print("\n⚠️ 微信读书账号未登录，platform.getMpInfo 全部会失败，终止")
                save_state(state)
                return
            time.sleep(random.uniform(3, 5))
            continue

        mp_id = mp.get("id", "")
        if not mp_id:
            print(f"→ 无mpId ❌")
            state["failed"][name] = {"link": link, "error": "no mpId", "mp": mp}
            failed += 1
            time.sleep(random.uniform(2, 4))
            continue

        # 3. 添加订阅
        ok, result = add_feed(mp, name)
        if ok:
            print(f"→ ✅ {mp.get('name', name)}")
            state["done"][name] = mp_id
            success += 1
        else:
            print(f"→ add失败: {result} ❌")
            state["failed"][name] = {"link": link, "mpId": mp_id, "error": str(result)}
            failed += 1

        if i % 10 == 0:
            save_state(state)
            print(f"\n  --- 进度 {i}/{len(to_do)}: 成功{success} 无结果{skip} 失败{failed} ---\n")

        time.sleep(random.uniform(3, 6))

    save_state(state)
    print(f"\n完成！成功: {success} / 无结果: {skip} / 失败: {failed}")

if __name__ == "__main__":
    main()
