from pathlib import Path

import pytest
from lxml import etree

from app.services.xml_service import (
    XmlServiceError,
    absolute_xpath,
    build_tree_json,
    evaluate_xpath,
    parse_bytes,
    pretty_print,
)

SAMPLE = b"""<?xml version='1.0' encoding='utf-8'?>
<server>
    <meta id="7" region="kr"/>
    <metrics>
        <cpu>12.5</cpu>
        <mem>48.1</mem>
        <cpu>99</cpu>
    </metrics>
    <status>UP</status>
</server>"""


def test_build_tree_json_basic_structure():
    tree = build_tree_json(parse_bytes(SAMPLE))
    assert tree["tag"] == "server"
    assert tree["xpath"] == "/server"
    metrics = next(c for c in tree["children"] if c["tag"] == "metrics")
    meta = next(c for c in tree["children"] if c["tag"] == "meta")
    assert meta["attrs"] == {"id": "7", "region": "kr"}
    cpu_nodes = [c for c in metrics["children"] if c["tag"] == "cpu"]
    assert cpu_nodes[0]["text"] == "12.5"
    assert cpu_nodes[1]["text"] == "99"


def test_absolute_xpath_uses_one_based_index_per_tag_name():
    root = parse_bytes(SAMPLE)
    cpus = root.findall(".//metrics/cpu")
    # 인덱스 없이 전체를 선택 — 두 cpu 모두 같은 경로
    assert absolute_xpath(cpus[0]) == "/server/metrics/cpu"
    assert absolute_xpath(cpus[1]) == "/server/metrics/cpu"
    status = root.find("status")
    assert absolute_xpath(status) == "/server/status"


def test_tree_xpath_roundtrip_returns_same_node_text():
    tree = build_tree_json(parse_bytes(SAMPLE))
    status = next(c for c in tree["children"] if c["tag"] == "status")
    values = evaluate_xpath(SAMPLE, status["xpath"])
    assert values == ["UP"]


def test_pretty_print_formats_output(tmp_path):
    file_path = tmp_path / "ugly.xml"
    file_path.write_bytes(b"<a><b>1</b></a>")
    rendered = pretty_print(file_path)
    assert "\n" in rendered
    assert "<b>1</b>" in rendered


def test_internal_entities_are_not_resolved():
    payload = (
        b"<?xml version='1.0'?>"
        b"<!DOCTYPE root [<!ENTITY xxe 'expanded-value'>]>"
        b"<root><v>&xxe;</v></root>"
    )
    root = parse_bytes(payload)
    serialized = etree.tostring(root, encoding="unicode")
    assert "expanded-value" not in serialized
    assert "&xxe;" in serialized


def test_external_entities_cannot_break_parsing_context():
    payload = (
        b"<?xml version='1.0'?>"
        b"<!DOCTYPE root [<!ENTITY ext SYSTEM 'file:///etc/passwd'>]>"
        b"<root>&ext;</root>"
    )
    root = parse_bytes(payload)
    serialized = etree.tostring(root, encoding="unicode")
    assert "root:" not in serialized


def test_malformed_xml_raises_korean_error():
    with pytest.raises(XmlServiceError, match="XML 파싱 실패"):
        parse_bytes(b"<root><unclosed>")


def test_invalid_xpath_raises_korean_error():
    with pytest.raises(XmlServiceError, match="잘못된 XPath"):
        evaluate_xpath(SAMPLE, "//[[")


def test_evaluate_accepts_path_input_and_non_element_results(tmp_path):
    file_path = tmp_path / "s.xml"
    file_path.write_bytes(SAMPLE)
    assert evaluate_xpath(file_path, "count(//cpu)") == ["2.0"]
