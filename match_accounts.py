#!/usr/bin/env python3
"""
从 wechat-feeds 数据库匹配你的 333 个公众号名称，获取 bizid（__biz）
bizid 是 base64 编码的微信公众号 ID，可以直接用于 WeWeRSS
"""

import base64
import csv
import json
import time
import urllib.parse
import urllib.request

ACCOUNTS_FILE = "/Users/alalei/.openclaw/workspace/wechat_accounts.txt"
FEEDS_CSV = "/tmp/wechat_feeds_list.csv"
OUTPUT_FILE = "/Users/alalei/.openclaw/workspace/wewerss-app/matched_accounts.json"

WEWERSS_URL = "http://localhost:4000"
AUTH_CODE = "wewerss20260308"

def load_accounts():
    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

def load_feeds_db():
    """加载 wechat-feeds 数据库"""
    feeds = {}
    with open(FEEDS_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row["name"].strip()
            bizid = row["bizid"].strip()
            feeds[name] = bizid
    return feeds

def bizid_to_mpid(bizid):
    """将 bizid (base64) 解码得到数字 mpId"""
    try:
        decoded = base64.b64decode(bizid + "==").decode("utf-8")
        return decoded
    except:
        return None

def trpc_post(procedure, input_data):
    """调用 WeWeRSS tRPC POST API"""
    url = f"{WEWERSS_URL}/trpc/{procedure}?batch=1"
    data = json.dumps({"0": {"json": input_data}}).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("authorization", AUTH_CODE)
    req.add_header("Content-Type", "application/json")
    
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            return result
    except Exception as e:
        return {"error": str(e)}

def trpc_get(procedure, input_data):
    """调用 WeWeRSS tRPC GET API"""
    encoded = urllib.parse.quote(json.dumps({"0": {"json": input_data}}))
    url = f"{WEWERSS_URL}/trpc/{procedure}?batch=1&input={encoded}"
    req = urllib.request.Request(url)
    req.add_header("authorization", AUTH_CODE)
    
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            if isinstance(result, list) and len(result) > 0:
                return result[0].get("result", {}).get("data", {}).get("json")
    except Exception as e:
        return None

def add_feed(mp_id, mp_name, mp_cover="", mp_intro=""):
    """直接添加订阅（已有 mpId）"""
    now = int(time.time())
    input_data = {
        "id": mp_id,
        "mpName": mp_name,
        "mpCover": mp_cover,
        "mpIntro": mp_intro,
        "updateTime": now,
        "syncTime": now,
        "status": 1
    }
    return trpc_post("feed.add", input_data)

def main():
    accounts = load_accounts()
    feeds_db = load_feeds_db()
    print(f"公众号列表: {len(accounts)} 个")
    print(f"wechat-feeds 数据库: {len(feeds_db)} 个")
    
    matched = {}
    not_found = []
    
    for name in accounts:
        if name in feeds_db:
            bizid = feeds_db[name]
            mpid = bizid_to_mpid(bizid)
            matched[name] = {"bizid": bizid, "mpid": mpid}
        else:
            not_found.append(name)
    
    print(f"\n匹配成功: {len(matched)} 个")
    print(f"未匹配: {len(not_found)} 个")
    
    if not_found:
        print("\n未匹配的公众号（前20个）:")
        for name in not_found[:20]:
            print(f"  - {name}")
    
    # 保存匹配结果
    result = {
        "matched": matched,
        "not_found": not_found
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\n结果保存到: {OUTPUT_FILE}")
    
    # 询问是否立即导入
    print("\n是否立即将匹配到的公众号导入 WeWeRSS？(y/n)")
    choice = input().strip().lower()
    
    if choice == "y":
        print("\n开始导入...")
        success = 0
        failed = 0
        
        for name, info in matched.items():
            mpid = info["mpid"]
            bizid = info["bizid"]
            
            if not mpid:
                print(f"  ❌ {name}: 无法解码 mpId")
                failed += 1
                continue
            
            print(f"  添加: {name} (mpid: {mpid})", end=" ")
            result = add_feed(mpid, name)
            
            if result and not isinstance(result, dict) or (isinstance(result, dict) and "error" not in result):
                print("✅")
                success += 1
            else:
                print(f"❌ {result}")
                failed += 1
            
            time.sleep(1)  # 1秒间隔
        
        print(f"\n导入完成: 成功 {success}, 失败 {failed}")

if __name__ == "__main__":
    main()
