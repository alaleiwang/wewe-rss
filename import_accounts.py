#!/usr/bin/env python3
"""
批量导入微信公众号到 WeWeRSS
"""
import urllib.request
import urllib.parse
import json
import time
import sys

BASE_URL = "http://localhost:4000"
AUTH_CODE = "wewerss20260308"
ACCOUNTS_FILE = "/Users/alalei/.openclaw/workspace/wechat_accounts.txt"
DELAY = 3  # 每次请求间隔秒数，避免触发限流

headers = {
    "authorization": AUTH_CODE,
    "Content-Type": "application/json",
}

def api_get(path):
    req = urllib.request.Request(BASE_URL + path, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())

def api_post(path, data):
    body = json.dumps(data).encode()
    req = urllib.request.Request(BASE_URL + path, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())

def search_account(name):
    """搜索公众号，返回第一个结果"""
    encoded = urllib.parse.quote(name)
    path = f"/trpc/feed.search?batch=1&input=%7B%220%22%3A%7B%22json%22%3A%7B%22name%22%3A%22{encoded}%22%7D%7D%7D"
    try:
        result = api_get(path)
        items = result[0]["result"]["data"]["items"]
        return items[0] if items else None
    except Exception as e:
        return None

def add_feed(feed_id):
    """添加公众号订阅"""
    path = "/trpc/feed.add?batch=1"
    data = [{"json": {"id": feed_id}}]
    try:
        result = api_post(path, data)
        return result[0]["result"]["data"]
    except Exception as e:
        return None

def get_existing_feeds():
    """获取已订阅的公众号列表"""
    try:
        result = api_get("/feeds?token=" + AUTH_CODE)
        # result 是列表，每项有 id/title
        return {f.get("id", "") for f in result}
    except:
        return set()

def main():
    # 读取账号列表
    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        accounts = [line.strip() for line in f if line.strip()]
    
    print(f"共 {len(accounts)} 个公众号待导入")
    
    # 获取已有订阅
    existing = get_existing_feeds()
    print(f"已订阅 {len(existing)} 个")
    
    success = 0
    failed = 0
    not_found = 0
    
    for i, name in enumerate(accounts, 1):
        print(f"[{i}/{len(accounts)}] 搜索: {name}", end=" ... ", flush=True)
        
        # 搜索
        feed = search_account(name)
        if not feed:
            print(f"❌ 未找到")
            not_found += 1
            time.sleep(DELAY)
            continue
        
        feed_id = feed.get("id") or feed.get("feedId") or feed.get("fakeid")
        feed_name = feed.get("name") or feed.get("title") or ""
        
        if not feed_id:
            print(f"❌ 无ID")
            not_found += 1
            time.sleep(DELAY)
            continue
        
        # 添加订阅
        r = add_feed(feed_id)
        if r is not None:
            print(f"✅ {feed_name}")
            success += 1
        else:
            print(f"⚠️ 添加失败")
            failed += 1
        
        time.sleep(DELAY)
        
        # 每50个报告一次进度
        if i % 50 == 0:
            print(f"\n--- 进度 {i}/{len(accounts)}: 成功{success} 未找到{not_found} 失败{failed} ---\n")
    
    print(f"\n完成！成功: {success} / 未找到: {not_found} / 失败: {failed}")

if __name__ == "__main__":
    main()
