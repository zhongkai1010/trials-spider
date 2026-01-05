import requests


def main():
    url = "https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do"

    # 设置请求头，模拟正常浏览器访问
    headers = {
        "Content-Type": "application/json;charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Referer": "https://beian.cfdi.org.cn/",
    }
    params = {
        "method": "handle05",
        "page": 1,
        "pageSize": 100,
    }
    response = requests.get(url, headers=headers, params=params)
    data = response.json()
    list_data = data.get("data")
    for item in list_data:
        # 每行打印一个字段
        for key, value in item.items():
            print(f"{key}: {value}")
        print("-" * 50)  # 分隔线，区分不同记录


if __name__ == "__main__":
    main()
