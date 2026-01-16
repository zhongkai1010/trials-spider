"""
名称处理工具模块

提供机构名称的规范化、分类等非数据库操作功能。
"""

import queue
import re
import zhconv
from typing import Any, List, Optional, Tuple
from utils.address import parse_address


def _fullwidth_to_halfwidth(text: str) -> str:
    """将全角字符转换为半角字符

    Args:
        text: 包含全角字符的文本

    Returns:
        str: 转换后的文本
    """
    if not text:
        return ""

    result = []
    for char in text:
        code = ord(char)
        # 全角字母 A-Z (U+FF21-U+FF3A) -> 半角 A-Z (U+0041-U+005A)
        if 0xFF21 <= code <= 0xFF3A:
            result.append(chr(code - 0xFEE0))
        # 全角字母 a-z (U+FF41-U+FF5A) -> 半角 a-z (U+0061-U+007A)
        elif 0xFF41 <= code <= 0xFF5A:
            result.append(chr(code - 0xFEE0))
        # 全角数字 0-9 (U+FF10-U+FF19) -> 半角 0-9 (U+0030-U+0039)
        elif 0xFF10 <= code <= 0xFF19:
            result.append(chr(code - 0xFEE0))
        # 全角空格 (U+3000) -> 半角空格 (U+0020)
        elif code == 0x3000:
            result.append(" ")
        # 全角标点符号转换
        elif code == 0xFF01:  # ！
            result.append("!")
        elif code == 0xFF02:  # ＂
            result.append('"')
        elif code == 0xFF03:  # ＃
            result.append("#")
        elif code == 0xFF04:  # ＄
            result.append("$")
        elif code == 0xFF05:  # ％
            result.append("%")
        elif code == 0xFF06:  # ＆
            result.append("&")
        elif code == 0xFF07:  # ＇
            result.append("'")
        elif code == 0xFF08:  # （
            result.append("(")
        elif code == 0xFF09:  # ）
            result.append(")")
        elif code == 0xFF0A:  # ＊
            result.append("*")
        elif code == 0xFF0B:  # ＋
            result.append("+")
        elif code == 0xFF0C:  # ，
            result.append(",")
        elif code == 0xFF0D:  # －
            result.append("-")
        elif code == 0xFF0E:  # ．
            result.append(".")
        elif code == 0xFF0F:  # ／
            result.append("/")
        elif code == 0xFF1A:  # ：
            result.append(":")
        elif code == 0xFF1B:  # ；
            result.append(";")
        elif code == 0xFF1C:  # ＜
            result.append("<")
        elif code == 0xFF1D:  # ＝
            result.append("=")
        elif code == 0xFF1E:  # ＞
            result.append(">")
        elif code == 0xFF1F:  # ？
            result.append("?")
        elif code == 0xFF20:  # ＠
            result.append("@")
        elif code == 0xFF3B:  # ［
            result.append("[")
        elif code == 0xFF3C:  # ＼
            result.append("\\")
        elif code == 0xFF3D:  # ］
            result.append("]")
        elif code == 0xFF3E:  # ＾
            result.append("^")
        elif code == 0xFF3F:  # ＿
            result.append("_")
        elif code == 0xFF40:  # ｀
            result.append("`")
        elif code == 0xFF5B:  # ｛
            result.append("{")
        elif code == 0xFF5C:  # ｜
            result.append("|")
        elif code == 0xFF5D:  # ｝
            result.append("}")
        elif code == 0xFF5E:  # ～
            result.append("~")
        else:
            # 其他字符保持不变
            result.append(char)

    return "".join(result)


def convert_special_digit_like_chars(text: str) -> str:
    """将容易混淆的字符转换为阿拉伯数字

    规则：
    - 〇 -> 0（始终替换）

    Args:
        text: 原始文本

    Returns:
        str: 转换后的文本
    """
    if not text:
        return ""

    result = text.replace("〇", "0")

    return result


def normalize_name(name: str) -> str:
    """规范化名称：繁体转简体、全角转半角、去除空格、统一大小写、替换符号为空格

    Args:
        name: 原始名称

    Returns:
        str: 规范化后的名称
    """
    if not name:
        return ""

    # 繁体转简体
    if zhconv:
        normalized = zhconv.convert(name, "zh-cn")
    else:
        normalized = name

    # 全角转半角
    normalized = _fullwidth_to_halfwidth(normalized)

    # 将容易混淆的字符转换为阿拉伯数字
    normalized = convert_special_digit_like_chars(normalized)

    # 统一大小写：英文全部转小写
    normalized = normalized.lower()

    # 半角符号替换为空格
    # 注意：全角符号已在全角转半角步骤中转换为半角，这里只需要处理半角符号
    # 包括：括号、标点、分隔符、特殊字符等
    symbols_to_replace = [
        # 括号类
        "[",
        "]",  # 方括号
        "{",
        "}",  # 花括号
        "<",
        ">",  # 尖括号
        # 标点符号
        ",",  # 逗号
        "、",  # 中文顿号（保留，因为顿号不是全角标点）
        ".",  # 句号
        "·",  # 中间点
        "•",  # 项目符号
        "…",  # 省略号
        ":",  # 冒号
        ";",  # 分号
        "?",  # 问号
        "!",  # 感叹号
        # 引号类
        '"',  # 双引号
        "'",  # 单引号
        # 分隔符类
        "/",  # 斜杠
        "\\",  # 反斜杠
        "|",  # 竖线
        "-",  # 连字符
        "–",  # 半角破折号
        "_",  # 下划线
        # 其他特殊符号
        "#",  # 井号
        "*",  # 星号
        "~",  # 波浪号
        "%",  # 百分号
        "+",  # 加号
        "=",  # 等号
        "@",  # @符号
        "$",  # 美元符号
        "&",  # &符号
        "^",  # 脱字符
        "`",  # 反引号
    ]

    # 逐个替换符号为空格
    for symbol in symbols_to_replace:
        normalized = normalized.replace(symbol, " ")

    # 去除首尾空格
    normalized = normalized.strip()

    # 删除中间多余空格：多个连续空格合并为一个空格
    normalized = re.sub(r"\s+", " ", normalized)

    return normalized


def classify_name(name: str) -> str:
    """根据名称内容分类

    Args:
        name: 机构名称

    Returns:
        str: 分类类型，可选值：
            - 'eng_pure': 仅包含英文字母、数字、英文标点，无任何中文字符
            - 'cn_pure': 仅包含中文字符（简/繁均视为中文）、中文标点，无任何英文字母和数字
            - 'cn_eng_mixed': 同时包含中文字符和英文字母/数字
            - 'none_lang': 既无中文字符，也无英文字母和数字，仅包含特殊符号、空格等
    """
    if not name:
        return "none_lang"

    # 判断是否包含中文字符（Unicode范围：\u4e00-\u9fff）
    has_chinese = bool(re.search(r"[\u4e00-\u9fff]", name))
    # 判断是否包含英文字母或数字
    has_english = bool(re.search(r"[a-zA-Z0-9]", name))

    # 如果包含中文字符
    if has_chinese:
        if has_english:
            return "cn_eng_mixed"
        else:
            return "cn_pure"
    elif has_english:
        return "eng_pure"
    else:
        return "none_lang"


def parse_address_for_site(
    address: str,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """解析地址文本（站点名称映射专用）

    说明：
    - 预处理：去除地址中的 `-` 符号，减少噪声（如"xx-xx路xx号"）
    - 解析：复用 `utils.address.parse_address` 提取省市区

    Args:
        address: 原始地址文本

    Returns:
        Tuple[Optional[str], Optional[str], Optional[str]]: (省, 市, 区)
    """
    if not address or not address.strip():
        return None, None, None

    cleaned = address.replace("-", "")
    return parse_address(cleaned)


def split_tasks(
    total_count: int, num_workers: int, start_index: int = 0
) -> List[Tuple[int, int]]:
    """
    按总数量和并发数智能分配任务区间。

    Args:
        total_count: 要处理的数据总量
        num_workers: 并发数（进程数）
        start_index: 起始编号（默认为0）

    Returns:
        List[(start, end)]: 每个工作单元的任务区间（含起止，闭区间）
    """
    if total_count <= 0:
        return []

    if num_workers <= 0:
        num_workers = 1

    if num_workers >= total_count:
        # 如果并发数大于等于总数，每个工作单元处理一个项目
        return [(start_index + i, start_index + i) for i in range(total_count)]

    base_num = total_count // num_workers
    left = total_count % num_workers
    result = []
    start = start_index
    for i in range(num_workers):
        end = start + base_num - 1
        if i < left:
            end += 1
        result.append((start, end))
        start = end + 1
    return result


def progress_updater(pbar: Any, progress_queue: Any, total_count: int) -> None:
    """
    进度更新线程函数，从队列中读取进度更新信号并更新进度条

    Args:
        pbar: tqdm 进度条对象
        progress_queue: 进度队列（Manager().Queue()）
        total_count: 总记录数
    """
    processed_count = 0
    while processed_count < total_count:
        try:
            # 从队列中获取进度更新信号（阻塞等待）
            signal = progress_queue.get(timeout=1)
            if signal is None:  # 结束信号
                break
            processed_count += signal
            pbar.update(signal)
        except queue.Empty:
            # 超时或暂时没有进度更新，继续等待
            continue
        except (AttributeError, OSError, ConnectionError, KeyError):
            # 队列引用失效或 Manager 已关闭，退出线程
            # 这些异常通常发生在 Manager 关闭后尝试访问队列时
            break
        except Exception:
            # 其他异常，继续等待（避免线程崩溃）
            continue
