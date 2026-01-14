"""
CPCA 地址解析测试

测试 cpca 库对各类地址的解析能力。
"""

import warnings

# 抑制 cpca 库的 pkg_resources 弃用警告
warnings.filterwarnings("ignore", message=".*pkg_resources.*", category=UserWarning)

import cpca  # type: ignore[import-untyped]  # noqa: E402


def test_address_parsing():
    """测试地址解析功能"""
    # 测试地址列表
    test_addresses = [
        "禄丰市金山镇金水路",
        "海安市中坝中路17号",
        "祁阳市龙山街道办事处民生路168号",
        "宁乡市玉潭街道一环路209号",
        "禄丰市金山镇金水路",
        "祁阳市龙山街道办事处民生路168",
        "宜昌市胜利三路2号",
    ]

    print("=" * 80)
    print("CPCA 地址解析测试")
    print("=" * 80)
    print()

    # 解析所有地址
    results = cpca.transform(test_addresses)

    # 统计解析成功率
    success_count = 0
    total_count = len(test_addresses)

    # 输出结果
    for i, address in enumerate(test_addresses):
        print(f"测试 {i + 1}: {address}")
        print("-" * 80)

        if results is not None and len(results) > i:
            row = results.iloc[i]
            province = row["省"]
            city = row["市"]
            district = row["区"]
            address_detail = row["地址"]
            adcode = row.get("adcode", "")

            # 检查是否成功解析（至少有一个字段不为空）
            has_province = province and str(province).strip()
            has_city = city and str(city).strip()
            has_district = district and str(district).strip()

            if has_province or has_city or has_district:
                success_count += 1

            print(f"  省: {province if has_province else '(空)'}")
            print(f"  市: {city if has_city else '(空)'}")
            print(f"  区: {district if has_district else '(空)'}")
            print(
                f"  详细地址: {address_detail if address_detail and str(address_detail).strip() else '(空)'}"
            )
            if adcode:
                print(f"  行政区划代码: {adcode}")
        else:
            print("  解析失败")

        print()

    print("=" * 80)
    print(
        f"测试完成 - 总计: {total_count} 条，成功解析: {success_count} 条，成功率: {success_count / total_count * 100:.1f}%"
    )
    print("=" * 80)


if __name__ == "__main__":
    test_address_parsing()
