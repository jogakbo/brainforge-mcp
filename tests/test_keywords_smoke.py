"""Quick smoke test for extract_keywords."""
from llm_wiki_mcp.server import extract_keywords, STOPWORDS_KO


def test_stopwords_count():
    assert len(STOPWORDS_KO) == 20


def test_korean_stopwords_removed():
    r = extract_keywords("LoRA는 fine-tuning의 효율적인 방법이다")
    assert "는" not in r
    assert "의" not in r
    # LoRA with 는 stripped should become lora (ascii lowercased)
    assert "lora" in r


def test_english_lowercased():
    r = extract_keywords("Transformer Attention Mechanism")
    assert r == ["transformer", "attention", "mechanism"]


def test_empty_string():
    assert extract_keywords("") == []


def test_only_stopwords():
    assert extract_keywords("은 는 이 가") == []


def test_duplicates_removed():
    r = extract_keywords("LoRA LoRA transformer transformer")
    assert r == ["lora", "transformer"]


def test_punctuation_handling():
    r = extract_keywords("hello, world! test.")
    assert r == ["hello", "world", "test"]


def test_mixed_korean_english():
    """Korean particles attached to words should be stripped."""
    r = extract_keywords("transformer를 사용한 모델에서")
    assert "transformer" in r
    assert "를" not in r
    assert "에서" not in r
