from pathlib import Path
from typing import Any

from lxml import etree


class XmlServiceError(Exception):
    """XML 파싱/XPath 처리 실패. 메시지는 사용자에게 그대로 노출된다."""


def _safe_parser() -> etree.XMLParser:
    """XXE 방지 파서: 엔티티 미해석, 네트워크/DTD 로드 차단."""
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        dtd_validation=False,
        attribute_defaults=False,
        huge_tree=False,
        recover=False,
    )


def parse_bytes(data: bytes) -> etree._Element:
    try:
        return etree.fromstring(data, parser=_safe_parser())
    except etree.XMLSyntaxError as exc:
        raise XmlServiceError(f"XML 파싱 실패: {exc}") from exc


def _load(source: bytes | Path | str) -> bytes:
    if isinstance(source, bytes):
        return source
    return Path(source).read_bytes()


def absolute_xpath(element: etree._Element) -> str:
    """절대 XPath 생성(1-based). 루트는 /root, 그 외는 /ancestor/tag[n] 형식."""
    parts: list[str] = []
    node: Any = element
    while node is not None and isinstance(node.tag, str):
        parent = node.getparent()
        if parent is None:
            parts.append(f"/{node.tag}")
        else:
            index = 1
            for sibling in parent:
                if isinstance(sibling.tag, str) and sibling.tag == node.tag:
                    if sibling is node:
                        break
                    index += 1
            parts.append(f"/{node.tag}[{index}]")
        node = parent
    return "".join(reversed(parts))


def build_tree_json(element: etree._Element) -> dict:
    children = [child for child in element if isinstance(child.tag, str)]
    text = (element.text or "").strip()
    return {
        "tag": element.tag,
        "attrs": dict(element.attrib),
        "text": text or None,
        "xpath": absolute_xpath(element),
        "children": [build_tree_json(child) for child in children],
    }


def pretty_print(source: bytes | Path | str) -> str:
    root = parse_bytes(_load(source))
    return etree.tostring(root, pretty_print=True, encoding="unicode")


def evaluate_xpath(source: bytes | Path | str, expr: str) -> list[str]:
    """XPath 평가 결과를 문자열 리스트로 반환(Element 결과는 텍스트 콘텐츠)."""
    root = parse_bytes(_load(source))
    try:
        raw_results = root.xpath(expr)
    except (etree.XPathError, ValueError) as exc:
        raise XmlServiceError(f"잘못된 XPath 표현식: {exc}") from exc

    if not isinstance(raw_results, list):
        raw_results = [raw_results]

    values: list[str] = []
    for item in raw_results:
        if isinstance(item, etree._Element):
            values.append("".join(item.itertext()).strip())
        else:
            values.append(str(item))
    return values
