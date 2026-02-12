from common.address import parse_address


def main() -> None:
    cases = ["北京市北京", "重庆市重庆", "重庆市渝中"]

    total = len(cases)
    for i, text in enumerate(cases, 1):
        result = parse_address(text)
        print(f"[{i:02d}/{total:02d}] input={text!r} -> {result!r}")


if __name__ == "__main__":
    main()
