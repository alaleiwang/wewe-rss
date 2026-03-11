#!/usr/bin/env python3
"""
通过搜狗微信搜索，批量查找公众号名称对应的文章链接，
然后通过 WeWeRSS API 获取 mpId，最终批量添加订阅。
"""

import asyncio
import json
import time
import os
import sys
import urllib.parse
import urllib.request
import subprocess

ACCOUNTS_FILE = "/Users/alalei/.openclaw/workspace/wechat_accounts.txt"
OUTPUT_FILE = "/Users/alalei/.openclaw/workspace/wewerss-app/mp_ids.json"
WEWERSS_URL = "http://localhost:4000"
AUTH_CODE = "wewerss20260308"

# 从数据库获取 account token
def get_account_token():
    result = subprocess.run(
        ["sqlite3", "/Users/alalei/.openclaw/workspace/wewerss-app/data/wewerss.db",
         "SELECT token FROM accounts WHERE status=1 LIMIT 1;"],
        capture_output=True, text=True
    )
    return result.stdout.strip()

def trpc_call(procedure, input_data, method="GET"):
    """调用 WeWeRSS tRPC API"""
    encoded = urllib.parse.quote(json.dumps({"0": {"json": input_data}}))
    url = f"{WEWERSS_URL}/trpc/{procedure}?batch=1&input={encoded}"
    
    req = urllib.request.Request(url)
    req.add_header("authorization", AUTH_CODE)
    req.add_header("Content-Type", "application/json")
    
    if method == "POST":
        data = json.dumps({"0": {"json": input_data}}).encode()
        req = urllib.request.Request(url.split("?")[0], data=data, method="POST")
        req.add_header("authorization", AUTH_CODE)
        req.add_header("Content-Type", "application/json")
        # POST 的 URL 格式不同
        url = f"{WEWERSS_URL}/trpc/{procedure}?batch=1"
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("authorization", AUTH_CODE)
        req.add_header("Content-Type", "application/json")
    
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            if isinstance(result, list) and len(result) > 0:
                return result[0].get("result", {}).get("data", {}).get("json")
    except Exception as e:
        print(f"  tRPC error: {e}")
    return None


async def search_mp_via_sogou(name):
    """通过搜狗微信搜索公众号，获取文章链接"""
    from playwright.async_api import async_playwright
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        
        try:
            url = f"https://weixin.sogou.com/weixin?type=1&query={urllib.parse.quote(name)}&ie=utf8"
            await page.goto(url, timeout=15000)
            await page.wait_for_timeout(3000)
            
            # 查找公众号结果
            results = await page.query_selector_all(".news-box .txt-box a[href*='mp.weixin']")
            if not results:
                results = await page.query_selector_all("a[href*='mp.weixin.qq.com/s']")
            
            for result in results[:3]:
                href = await result.get_attribute("href")
                if href and "mp.weixin.qq.com/s" in href:
                    await browser.close()
                    return href
                    
            # 备选：找公众号主页链接
            mp_links = await page.query_selector_all("a[href*='mp.weixin.qq.com']")
            for link in mp_links[:5]:
                href = await link.get_attribute("href")
                if href and "/s/" in href:
                    await browser.close()
                    return href
                    
        except Exception as e:
            print(f"  搜索出错: {e}")
        finally:
            await browser.close()
    
    return None


async def get_mp_info_from_wewerss(article_url):
    """通过 WeWeRSS API 获取公众号信息"""
    result = trpc_call("platform.getMpInfo", {"wxsLink": article_url})
    return result


async def add_feed(mp_info):
    """通过 tRPC 添加订阅"""
    input_data = {
        "id": mp_info["id"],
        "mpName": mp_info["name"],
        "mpCover": mp_info.get("cover", ""),
        "mpIntro": mp_info.get("intro", ""),
        "updateTime": mp_info.get("updateTime", int(time.time())),
        "syncTime": int(time.time()),
        "status": 1
    }
    
    # POST 请求
    url = f"{WEWERSS_URL}/trpc/feed.add?batch=1"
    data = json.dumps({"0": {"json": input_data}}).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("authorization", AUTH_CODE)
    req.add_header("Content-Type", "application/json")
    
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            return result
    except Exception as e:
        print(f"  添加失败: {e}")
    return None


async def main():
    # 读取公众号列表
    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        accounts = [line.strip() for line in f if line.strip()]
    
    print(f"共 {len(accounts)} 个公众号")
    
    # 加载已处理的记录
    results = {}
    if os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            results = json.load(f)
    
    processed = set(results.keys())
    remaining = [a for a in accounts if a not in processed]
    print(f"已处理: {len(processed)}, 剩余: {len(remaining)}")
    
    for i, account_name in enumerate(remaining):
        print(f"\n[{i+1}/{len(remaining)}] 搜索: {account_name}")
        
        # 1. 搜索文章链接
        article_url = await search_mp_via_sogou(account_name)
        if not article_url:
            print(f"  ❌ 未找到文章链接")
            results[account_name] = {"status": "not_found"}
            continue
        
        print(f"  文章链接: {article_url[:80]}...")
        
        # 2. 获取公众号信息
        mp_info = await get_mp_info_from_wewerss(article_url)
        if not mp_info:
            print(f"  ❌ 无法获取公众号信息")
            results[account_name] = {"status": "mp_info_failed", "url": article_url}
        elif isinstance(mp_info, list) and len(mp_info) > 0:
            mp = mp_info[0]
            print(f"  ✅ 公众号: {mp.get('name')} (id: {mp.get('id')})")
            
            # 3. 添加订阅
            add_result = await add_feed(mp)
            print(f"  添加结果: {add_result}")
            results[account_name] = {"status": "added", "mp": mp}
        else:
            print(f"  ❓ 返回结果异常: {mp_info}")
            results[account_name] = {"status": "unknown", "result": str(mp_info)}
        
        # 保存进度
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        
        # 间隔避免频率限制
        await asyncio.sleep(3)
    
    # 统计
    added = sum(1 for v in results.values() if v.get("status") == "added")
    not_found = sum(1 for v in results.values() if v.get("status") == "not_found")
    failed = len(results) - added - not_found
    
    print(f"\n\n===== 完成 =====")
    print(f"✅ 成功添加: {added}")
    print(f"❌ 未找到: {not_found}")
    print(f"⚠️  失败: {failed}")


if __name__ == "__main__":
    asyncio.run(main())
