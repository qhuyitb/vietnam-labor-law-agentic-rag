"""Prompt của grade_context: ví dụ đa dạng chủ đề và không bắt mô hình chép lại câu hỏi mẫu."""

from __future__ import annotations

import re

from lawrag.agent.llm import load_prompt


def _system() -> str:
    return load_prompt("grade_context")[0]


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_definition_of_ambiguous_does_not_list_concrete_missing_details() -> None:
    # Danh sách này từng bị mô hình chép nguyên văn thành câu hỏi lại cho 4 câu nhóm 4 khác chủ đề.
    assert "vùng lương, ai chấm dứt hợp đồng" not in _system()


def test_clarify_question_must_name_the_detail_missing_from_this_question() -> None:
    system = _flat(_system())

    assert "không chép lại ví dụ" in system
    assert "Câu hỏi lại phải nêu đúng chi tiết còn thiếu của câu hỏi này" in system


def test_examples_cover_different_topics_and_off_topic_context_never_asks_back() -> None:
    system = _system()
    examples = re.findall(r"CÂU HỎI: (.+)\nNGỮ CẢNH: .+\n-> (\{.+\})", system)
    clarify = [
        re.search(r'"clarify_question": "(.+?)"\}', result).group(1)
        for _, result in examples
        if '"clarify_question": "' in result
    ]
    asked = [question for question, _ in examples]

    assert len(examples) >= 5 and len(set(asked)) == len(asked)
    assert len(clarify) >= 2 and len(set(clarify)) == len(clarify)
    for _, result in examples:
        if '"retrieval_eval": "incorrect"' in result:
            assert '"clarify_question": null' in result
