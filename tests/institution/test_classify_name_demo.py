"""institution 名称分类演示脚本.

通过一组示例名称调用 classify_name, 在控制台打印分类结果.
仅用于开发/调试, 不作为正式单元测试.
"""

from __future__ import annotations

from apps.institution.utils.name import classify_name


def main() -> None:
    """简单遍历一组名称并打印分类结果."""
    samples: list[str] = [
        "新疆医科大学第三附属医院（新疆医科大学第三临床医学院、新疆医科大学附属肿瘤医院、新疆维吾尔自治区肿瘤医院、新疆维吾尔自治区肿瘤防治中心）",
        "東部潘蜜拉尤德那打素醫院（PYNEH）、光華醫院（KWH）、瑪格麗特親王醫院（PMH）、威爾士親王醫院（PWH）和愛麗絲何妙齡那打素醫院（AHNH）",
        "温州医学院附属二院、育英儿童医院",
        "温州医科大学附属第二临床医院、育英儿童医院",
        "濯水、石会、阿蓬江、金溪、冯家、石家",
        "甘肃省医学科学研究院 （甘肃省肿瘤医院、甘肃省肿瘤研究所，甘肃省中西医结合肿瘤医院）",
        "甘肃省医学科学研究院（甘肃省肿瘤医院、甘肃省肿瘤研究所、甘肃省中西医结合肿瘤医院）",
        "甘肃省医学科学研究院（甘肃省肿瘤医院、甘肃省肿瘤研究所、甘肃省中西医结合肿瘤医院）",
        "北京协和医院",
        "北京协和医院（分院）",
        "北京第3人民医院",
        "北京ABC医院",
        "Beijing Hospital",
        "Hospital(A)",
        "Room 301",
        "---",
        "",
        "臺北協和醫院（分院）",
    ]

    for text in samples:
        category = classify_name(text)
        print(f"text={text!r} -> category={category}")


if __name__ == "__main__":
    main()
