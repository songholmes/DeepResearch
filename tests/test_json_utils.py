from deepresearch.json_utils import extract_json_string


def test_extract_json_string_from_fenced_block() -> None:
    raw = "Here you go\n```json\n{\"alpha\": 1, \"beta\": 2}\n```"
    assert extract_json_string(raw) == "{\"alpha\": 1, \"beta\": 2}"


def test_extract_json_string_from_plain_text() -> None:
    raw = "prefix {\"alpha\": 1} suffix"
    assert extract_json_string(raw) == "{\"alpha\": 1}"

