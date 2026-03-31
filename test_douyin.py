import httpx
import asyncio
import re
import urllib.parse
from urllib.parse import unquote

async def test_douyin(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"
    }
    
    async with httpx.AsyncClient(follow_redirects=True) as client:
        r1 = await client.get(url, headers=headers)
        redirect_url = str(r1.url)
        v1 = re.search(r'video/(\d+)', redirect_url)
        if not v1:
            print("No video ID")
            return
            
        vid = v1.group(1)
        print("VID:", vid)
        
        # Test scraping the web page instead of using API directly
        # Sometimes the video info is embedded in the SSR state
        web_url = f"https://www.douyin.com/video/{vid}"
        headers['referer'] = 'https://www.douyin.com/'
        
        r2 = await client.get(web_url, headers=headers)
        html = r2.text
        
        print("Length:", len(html))
        
        # Look for the SSR hydrated data
        m = re.search(r'<script id="RENDER_DATA" type="application/json">(.*?)</script>', html)
        if m:
            print("FOUND RENDER DATA")
        
        m2 = re.search(r'playAddr', html, re.IGNORECASE)
        if m2:
            print("FOUND playAddr")
            
        m3 = re.search(r'//v\d+\w*-web.douyinvod.com', html)
        if m3:
            print("FOUND video URL pattern directly:", html[m3.start():m3.start()+100])

asyncio.run(test_douyin("https://v.douyin.com/h4MXufj3cEI/"))
