import httpx
print(httpx.post('http://127.0.0.1:8000/api/extract', json={'url': 'https://v.douyin.com/h4MXufj3cEI/'}).json())
