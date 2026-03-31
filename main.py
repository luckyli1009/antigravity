from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import yt_dlp
import traceback
import logging
import re
import httpx
from bs4 import BeautifulSoup
import json
import os

app = FastAPI()

# Mount the static directory to serve the frontend
app.mount("/static", StaticFiles(directory="static"), name="static")

class ExtractRequest(BaseModel):
    url: str

@app.post("/api/extract")
async def extract_media(request: ExtractRequest):
    url = request.url
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")

    # Clean URL
    url = request.url.strip()
    match = re.search(r'https?://[^\s]+', url)
    if match:
        url = match.group(0)

    try:
        if "douyin.com" in url:
            return await extract_douyin(url)
        elif "xiaohongshu.com" in url or "xhslink.com" in url:
            return await extract_xiaohongshu(url)
        else:
            # Fallback to yt-dlp for YouTube and others
            return await extract_ytdlp(url)
    except Exception as e:
        logging.error(f"Extraction failed: {str(e)}")
        logging.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to extract media: {str(e)}")

async def extract_ytdlp(url: str):
    ydl_opts = {
        'format': 'best',
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        # 'ios' client is currently the most robust for bypassing 403/DRM and getting single-link URLs
        'extractor_args': {'youtube': ['player_client=ios,android']}
    }
    
    # Check if user provided a cookies.txt file to bypass bot checks locally
    if os.path.exists("cookies.txt"):
        ydl_opts['cookiefile'] = "cookies.txt"
    elif os.path.exists("cookie.txt"):
        ydl_opts['cookiefile'] = "cookie.txt"
        
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
            # If it's a playlist, return the first video
            if '_type' in info and info['_type'] == 'playlist':
                if len(info.get('entries', [])) > 0:
                    info = info['entries'][0]
                else:
                    raise Exception("Playlist is empty")
            
            # Get best video URL
            video_url = info.get('url')
            if not video_url and 'formats' in info:
                # Find the best format
                formats = [f for f in info['formats'] if f.get('vcodec') != 'none']
                if formats:
                    video_url = formats[-1].get('url')
            
            return {
                "success": True,
                "type": "video",
                "title": info.get('title', 'Extracted Video'),
                "thumbnail": info.get('thumbnail'),
                "media": [{"type": "video", "url": video_url}]
            }
    except Exception as e:
        error_msg = str(e)
        if "confirm you're not a bot" in error_msg or "429: Too Many Requests" in error_msg or "Video unavailable" in error_msg:
            raise Exception("因为你当前使用的翻墙节点网络已被YouTube打上了“机器人”标记，禁止匿名请求。\n\n▶ 【解决思路1】：在代码文件夹中放入 'cookies.txt' 文件（浏览器安装 Get cookies.txt 并导出 YouTube 站点的cookie即可100%绕过阻击）。\n▶ 【解决思路2】：彻底重启本程序的黑框终端，或切换另一个干净稳定的海外梯子节点。")
        raise Exception(f"yt-dlp extraction error: {error_msg}")

async def extract_douyin(url: str):
    # Very basic douyin non-watermark extraction
    # 1. Get redirect URL to find item_id
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
        
    async with httpx.AsyncClient(follow_redirects=True) as client:
        response = await client.get(url, headers=headers)
        redirect_url = str(response.url)
        
    # Extract video ID
    video_id_match = re.search(r'video/(\d+)', redirect_url)
    if not video_id_match:
        # Check for image/note format
        video_id_match = re.search(r'note/(\d+)', redirect_url)
    
    if not video_id_match:
        # Try yt-dlp fallback
        return await extract_ytdlp(url)
        
    video_id = video_id_match.group(1)
    
    # Use Mobile web page to avoid captchas
    headers["User-Agent"] = "Mozilla/5.0 (iPhone; CPU iPhone OS 13_2_3 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/13.0.3 Mobile/15E148 Safari/604.1"
    share_url = f"https://www.iesdouyin.com/share/video/{video_id}/"
    if "note" in redirect_url:
        share_url = f"https://www.iesdouyin.com/share/note/{video_id}/"
        
    async with httpx.AsyncClient(follow_redirects=True) as client:
        response = await client.get(share_url, headers=headers)
        html = response.text
        
    # Extract window._ROUTER_DATA
    m = re.search(r'window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>', html)
    if not m:
        # Fallback to yt-dlp
        return await extract_ytdlp(url)
        
    try:
        router_data = json.loads(m.group(1))
        loader_data = router_data.get('loaderData', {})
        
        item_list = []
        for key, value in loader_data.items():
            if isinstance(value, dict) and 'videoInfoRes' in value:
                item_list = value['videoInfoRes'].get('item_list', [])
                if item_list: break
                
        if item_list:
            item = item_list[0]
            title = item.get('desc', 'Douyin Media')
            
            # Check if it's images or video
            if 'images' in item and item['images']:
                media_list = []
                for img in item['images']:
                    if 'url_list' in img and img['url_list']:
                        media_list.append({"type": "image", "url": img['url_list'][0]})
                return {
                    "success": True,
                    "type": "image",
                    "title": title,
                    "thumbnail": media_list[0]['url'] if media_list else None,
                    "media": media_list
                }
            elif 'video' in item:
                play_addr = item['video'].get('play_addr', {})
                url_list = play_addr.get('url_list', [])
                if url_list:
                    # Replace playwm with play to remove watermark
                    video_url = url_list[0].replace('playwm', 'play')
                    thumbnail = item['video'].get('cover', {}).get('url_list', [None])[0]
                    return {
                        "success": True,
                        "type": "video",
                        "title": title,
                        "thumbnail": thumbnail,
                        "media": [{"type": "video", "url": video_url}]
                    }
    except Exception as e:
        logging.error(f"Failed to parse douyin json: {e}")
        
    # Fallback to yt-dlp
    return await extract_ytdlp(url)

async def extract_xiaohongshu(url: str):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }


    # Use yt-dlp as primary for Xiaohongshu (it has good support)
    try:
        return await extract_ytdlp(url)
    except Exception:
        pass
        
    # Manual extraction as fallback
    async with httpx.AsyncClient(follow_redirects=True) as client:
        response = await client.get(url, headers=headers)
        html = response.text
        
    soup = BeautifulSoup(html, 'html.parser')
    
    # Find window.__INITIAL_STATE__
    script_tag = None
    for script in soup.find_all('script'):
        if script.string and 'window.__INITIAL_STATE__' in script.string:
            script_tag = script.string
            break
            
    if not script_tag:
        raise Exception("Could not find Xiaohongshu JSON state")
        
    # Extract JSON object
    json_str_match = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?})</script>', html, re.DOTALL)
    if not json_str_match:
         json_str_match = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', script_tag, re.DOTALL)
         
    if not json_str_match:
        raise Exception("Could not parse Xiaohongshu JSON state")
        
    # Remove escaped html or undefined
    json_str = json_str_match.group(1)
    json_str = json_str.replace('undefined', 'null')
    
    try:
        data = json.loads(json_str)
        # Deep search for note info
        note_data = list(data.get('note', {}).get('noteDetailMap', {}).values())
        if not note_data:
            raise Exception("Note data not found in state")
            
        note = note_data[0].get('note', {})
        title = note.get('title', 'Xiaohongshu Media')
        
        # Check if video or images
        if note.get('type') == 'video' and 'video' in note:
            video_url = note['video'].get('media', {}).get('stream', {}).get('h264', [{}])[0].get('masterUrl')
            thumbnail = note.get('imageList', [{}])[0].get('urlDefault')
            if video_url:
                return {
                    "success": True,
                    "type": "video",
                    "title": title,
                    "thumbnail": thumbnail,
                    "media": [{"type": "video", "url": video_url}]
                }
                
        # Images
        image_list = note.get('imageList', [])
        media_list = []
        for img in image_list:
            # Usually 'urlOriginal' or 'urlDefault' but remove the watermark logic
            # The default urls usually don't have watermarks if accessed directly
            img_url = img.get('urlOriginal') or img.get('urlDefault')
            if img_url:
                media_list.append({"type": "image", "url": img_url})
                
        if media_list:
            return {
                "success": True,
                "type": "image",
                "title": title,
                "thumbnail": media_list[0]['url'],
                "media": media_list
            }
            
    except Exception as e:
        raise Exception(f"Failed to parse Xiaohongshu data: {str(e)}")
        
    raise Exception("Unsupported Xiaohongshu media format")

@app.get("/")
def read_root():
    return {"message": "Go to /static/index.html"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
