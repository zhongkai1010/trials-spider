"""临时脚本：根据文件夹中的文件更新数据库的 is_download 字段

读取指定文件夹，检查文件是否存在，如果存在则更新数据库中对应记录的 is_download 字段。
"""

import os
import sys
from pathlib import Path

# 将项目根目录加入 sys.path，便于导入 common 包
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.sqlite import SQLiteClient  # type: ignore
from utils.constants import FILE_EXTENSION_HTML


def main():
    """主函数"""
    # 配置路径
    folder_path = Path(r"D:\中国临床试验注册中心")
    database_path = r"D:\projects\python-examples\data\database.db"

    print("=" * 60)
    print("开始更新 is_download 字段")
    print("=" * 60)
    print(f"文件夹路径: {folder_path}")
    print(f"数据库路径: {database_path}")
    print("-" * 60)

    # 检查文件夹是否存在
    if not folder_path.exists():
        print(f"错误: 文件夹不存在: {folder_path}")
        return

    if not folder_path.is_dir():
        print(f"错误: 路径不是文件夹: {folder_path}")
        return

    # 连接数据库
    try:
        db = SQLiteClient(database_path)
        db.conn.execute("PRAGMA busy_timeout = 30000")
        db.execute_and_commit("PRAGMA journal_mode=WAL")
        print("数据库连接成功")
    except Exception as e:
        print(f"错误: 数据库连接失败: {e}")
        return

    try:
        # 读取 ctr_trials 表的所有记录
        query_sql = "SELECT registration_number FROM ctr_trials"
        result = db.execute(query_sql)
        rows = result.fetchall()
        total_records = len(rows)
        print(f"找到 {total_records} 条记录")
        print("-" * 60)

        # 统计变量
        updated_count = 0
        not_found_count = 0
        already_updated_count = 0

        # 遍历每条记录
        for idx, (registration_number,) in enumerate(rows, 1):
            if not registration_number:
                continue

            # 检查文件是否存在
            filename = f"{registration_number}{FILE_EXTENSION_HTML}"
            file_path = folder_path / filename

            if file_path.exists() and file_path.is_file():
                # 文件存在，检查是否需要更新
                check_sql = (
                    "SELECT is_download FROM ctr_trials WHERE registration_number = ?"
                )
                check_result = db.execute(check_sql, (registration_number,))
                check_row = check_result.fetchone()

                if check_row and check_row[0] != 1:
                    # 更新 is_download 字段为 1
                    update_sql = "UPDATE ctr_trials SET is_download = 1 WHERE registration_number = ?"
                    db.execute_and_commit(update_sql, (registration_number,))
                    updated_count += 1
                    if updated_count % 100 == 0:
                        print(f"已更新 {updated_count} 条记录...")
                else:
                    already_updated_count += 1
            else:
                not_found_count += 1

            # 显示进度
            if idx % 1000 == 0:
                print(f"已处理 {idx}/{total_records} 条记录...")

        # 输出统计结果
        print("-" * 60)
        print("更新完成！")
        print(f"总记录数: {total_records}")
        print(f"已更新: {updated_count} 条")
        print(f"已存在（无需更新）: {already_updated_count} 条")
        print(f"文件不存在: {not_found_count} 条")
        print("=" * 60)

    except Exception as e:
        print(f"错误: 处理过程中发生异常: {e}")
        import traceback

        traceback.print_exc()
    finally:
        db.close()
        print("数据库连接已关闭")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n程序被用户中断")
        sys.exit(1)
