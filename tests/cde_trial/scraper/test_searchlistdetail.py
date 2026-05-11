"""
CDE 临床试验数据查询接口测试

测试 URL: http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml
测试目的：验证使用 common/http.py 发送 POST 请求获取临床试验列表数据

基于 curl 命令转换：
curl "http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml" \
  -H "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7" \
  -H "Accept-Language: zh-CN,zh;q=0.9" \
  -H "Cache-Control: max-age=0" \
  -H "Connection: keep-alive" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -b "FSSBBIl1UgzbN7N80S=...; token=...; FSSBBIl1UgzbN7N80T=..." \
  -H "Origin: http://www.chinadrugtrials.org.cn" \
  -H "Referer: http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml" \
  -H "Upgrade-Insecure-Requests: 1" \
  -H "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36" \
  --data-raw "currentpage=14&sort=asc&sort2=&rule=CTR"
"""

import logging
import sys
from pathlib import Path

# 项目根目录加入 path，便于导入
PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from common.http import _request  # noqa: E402

# 配置日志
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def test_searchlistdetail():
    """测试临床试验列表查询接口"""
    url = "http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml"

    # 请求头
    headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Cache-Control": "max-age=0",
        "Connection": "keep-alive",
        "Content-Type": "application/x-www-form-urlencoded",
        "Origin": "http://www.chinadrugtrials.org.cn",
        "Referer": "http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml",
        "Upgrade-Insecure-Requests": "1",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
    }

    # POST 请求数据
    data = {
        "currentpage": "14",
        "sort": "asc",
        "sort2": "",
        "rule": "CTR",
    }

    logger.info("=" * 60)
    logger.info("开始测试 CDE 临床试验列表查询接口")
    logger.info("=" * 60)
    logger.info(f"URL: {url}")
    logger.info(f"Data: {data}")

    try:
        # 使用 common/http.py 的 _request 函数发送 POST 请求
        response = _request(
            method="POST",
            url=url,
            logger=logger,
            data=data,
            headers=headers,
            timeout=30.0,
            retry_count=3,
            request_delay=1.0,
        )

        # 检查响应
        logger.info("=" * 60)
        logger.info("请求成功")
        logger.info("=" * 60)
        logger.info(f"状态码: {response.status_code}")
        logger.info(f"Content-Type: {response.headers.get('Content-Type', 'unknown')}")
        logger.info(f"响应长度: {len(response.content)} 字节")

        # 保存响应内容到文件（用于调试）
        output_file = Path(__file__).parent / "test_searchlistdetail_response.html"
        output_file.write_text(response.text, encoding="utf-8")
        logger.info(f"响应内容已保存到: {output_file}")

        # 打印响应内容的前 500 个字符（用于快速查看）
        content_preview = response.text[:500] if response.text else ""
        logger.info("响应内容预览（前500字符）:")
        logger.info("-" * 60)
        logger.info(content_preview)
        logger.info("-" * 60)

        logger.info("=" * 60)
        logger.info("测试完成")
        logger.info("=" * 60)

        return response

    except Exception as e:
        logger.error("=" * 60)
        logger.error("测试失败")
        logger.error("=" * 60)
        logger.error(f"错误: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    test_searchlistdetail()
