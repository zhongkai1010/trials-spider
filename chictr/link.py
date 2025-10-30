import re
import os


def extract_ids(input_file: str, output_file: str = "chictr_ids.txt"):
    """
    从输出文件中提取所有 ID

    Args:
        input_file: 输入文件路径
        output_file: 输出文件路径
    """
    if not os.path.exists(input_file):
        print(f"错误：文件 {input_file} 不存在")
        return

    ids = []
    pattern = r"ID：(\d+)"

    print(f"正在读取文件: {input_file}")
    with open(input_file, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue

            # 使用正则表达式提取 ID
            match = re.search(pattern, line)
            if match:
                id_value = match.group(1)
                ids.append(id_value)
            else:
                print(f"警告：第 {line_num} 行未找到 ID: {line[:50]}...")

    print(f"共提取到 {len(ids)} 个 ID")

    # 将 ID 拼接成完整 URL 并写入输出文件
    base_url = "https://www.chictr.org.cn/showproj.html?proj="
    with open(output_file, "w", encoding="utf-8") as f:
        for id_value in ids:
            url = f"{base_url}{id_value}"
            f.write(url + "\n")

    print(f"链接已保存到文件: {output_file}")
    print("示例链接 (前5个):")
    for i, id_value in enumerate(ids[:5], 1):
        print(f"  {i}. {base_url}{id_value}")


def main():
    input_file = "chictr_output.txt"
    output_file = "chictr_ids.txt"

    extract_ids(input_file, output_file)


if __name__ == "__main__":
    main()
