"""Test offline cho judge_items: dựng đầu vào của judge từ file run, câu hỏi và chunks.jsonl giả."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from lawrag.eval.judge_items import ChunkLookup, build_items, resolve_passage, run_config
from lawrag.eval.testset import GoldRef, NumericAnswer, Question, write_questions

ART97 = "Điều 97. Nghỉ lễ\n1. Người lao động nghỉ 01 ngày.\n2. Nghỉ Tết Âm lịch 05 ngày."
CLAUSE81 = "1. Khoản một của Điều tám."
CLAUSE82 = "2. Khoản hai của Điều tám."


def chunk(chunk_id: str, level: str, text: str, article: str, clause: str | None = None) -> dict:
    doc_id = chunk_id.split(":")[0]
    return {
        "chunk_id": chunk_id,
        "doc_id": doc_id,
        "level": level,
        "position": 0,
        "text": text,
        "metadata": {
            "doc_id": doc_id,
            "doc_num": "45/2019/QH14",
            "doc_title": "Bộ luật lao động",
            "doc_type": "Bộ luật",
            "issue_date": "2019-11-20",
            "eff_from": "2021-01-01",
            "article_number": article,
            "clause_number": clause,
        },
    }


def question(qid: str, group: int, *, reference: str | None = "Đáp án mẫu.") -> Question:
    kwargs: dict = {}
    if group == 5:
        kwargs["numeric_answer"] = NumericAnswer(value=1.0, unit="đồng")
    if group == 4:
        kwargs.update(expected_route="refuse")
    else:
        kwargs["gold"] = [GoldRef(doc_num="45/2019/QH14", article="97")] * (2 if group == 2 else 1)
    return Question(
        id=qid,
        group=group,
        question="Câu hỏi kiểm thử offline có đủ độ dài?",
        reference_answer=reference,
        split="dev" if qid in {"q1-01", "q2-01", "q1-05"} else "test",
        snapshot_date=date(2026, 9, 1),
        drafted_by="t",
        **kwargs,
    )


def ctx(
    passage_id: str, text: str, citation: str = "Điều 97 Bộ luật lao động 45/2019/QH14"
) -> dict:
    return {"passage_id": passage_id, "doc_num": "45/2019/QH14", "citation": citation, "text": text}


def run_row(qid: str, group: int, context: list[dict], **extra) -> dict:
    row = {
        "id": qid,
        "group": group,
        "outcome": "answered",
        "final_answer": "Câu trả lời.",
        "context": context,
        "citations_in_context": 0,
    }
    row.update(extra)
    return row


def setup(tmp_path: Path, rows: list[dict], questions: list[Question] | None = None):
    chunks = [
        chunk("d:97", "article", ART97, "97"),
        chunk("d:8:1", "clause", CLAUSE81, "8", "1"),
        chunk("d:8:2", "clause", CLAUSE82, "8", "2"),
    ]
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("".join(json.dumps(c) + "\n" for c in chunks), encoding="utf-8")
    questions_path = tmp_path / "questions.jsonl"
    write_questions(
        questions_path,
        questions
        or [
            question("q1-01", 1),
            question("q2-01", 2),
            question("q1-02", 1),
            question("q4-01", 4),
            question("q1-05", 1),
        ],
    )
    run_path = tmp_path / "run.jsonl"
    run_path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return run_path, questions_path, chunks_path


def build(paths, split="all", context_chars=100000):
    return build_items(*paths, split=split, context_chars=context_chars)


def test_answered_rows_become_items_with_full_chunk_text(tmp_path):
    # Log chỉ ghi 20 ký tự đầu, nguyên văn phải lấy từ chunk
    paths = setup(tmp_path, [run_row("q1-01", 1, [ctx("d:97", ART97[:20])])])
    items, skipped = build(paths)
    assert skipped == []
    (item,) = items
    assert item.id == "q1-01" and item.group == 1 and item.split == "dev"
    assert item.reference_answer == "Đáp án mẫu." and item.answer == "Câu trả lời."
    assert item.passage_ids == ["d:97"]
    assert item.passages[0].endswith("\n" + ART97)
    assert item.context_source == "chunks" and item.log_mismatch == 0
    assert not item.context_truncated


def test_article_id_without_article_chunk_joins_clause_chunks(tmp_path):
    paths = setup(tmp_path, [run_row("q1-01", 1, [ctx("d:8", CLAUSE81)])])
    (item,), _ = build(paths)
    assert item.passages[0].endswith("\n" + CLAUSE81 + "\n" + CLAUSE82)
    assert item.context_source == "chunks"


def test_clause_id_inside_single_chunk_article_uses_article_chunk(tmp_path):
    paths = setup(tmp_path, [run_row("q1-01", 1, [ctx("d:97:2", ART97[:20])])])
    (item,), _ = build(paths)
    assert item.passages[0].endswith("\n" + ART97)
    assert item.context_source == "chunks"


def test_unknown_id_falls_back_to_logged_text(tmp_path):
    ctxs = [ctx("d:97", ART97[:20]), ctx("x:1", "Văn bản chỉ có trong log.", "Điều 1 Luật X")]
    paths = setup(tmp_path, [run_row("q1-01", 1, ctxs)])
    (item,), _ = build(paths)
    assert item.context_source == "mixed"
    assert item.passages[1] == "Điều 1 Luật X\nVăn bản chỉ có trong log."
    assert item.log_mismatch == 0


def test_logged_text_not_prefix_of_chunk_uses_log_and_counts(tmp_path):
    paths = setup(tmp_path, [run_row("q1-01", 1, [ctx("d:97", "Nội dung cũ khác hẳn.")])])
    (item,), _ = build(paths)
    assert item.passages[0].endswith("\nNội dung cũ khác hẳn.")
    assert item.context_source == "log" and item.log_mismatch == 1
    # Dòng đầu vẫn lấy ngày ban hành và hiệu lực từ chunk cùng văn bản
    assert "ban hành 2019-11-20 | hiệu lực 2021-01-01 → nay" in item.passages[0].split("\n")[0]


def test_passage_header_has_citation_type_date_validity(tmp_path):
    paths = setup(tmp_path, [run_row("q1-01", 1, [ctx("d:97", ART97[:20])])])
    (item,), _ = build(paths)
    first = item.passages[0].split("\n")[0]
    assert first == (
        "Điều 97 Bộ luật lao động 45/2019/QH14 | Bộ luật | ban hành 2019-11-20 | "
        "hiệu lực 2021-01-01 → nay"
    )
    assert item.passage_keys == ["p_45-2019-qh14_d97"]


def test_passage_keys_use_clause_and_dedupe(tmp_path):
    ctxs = [ctx("d:97:1", "1."), ctx("d:97:1", "1."), ctx("d:8", CLAUSE81)]
    paths = setup(tmp_path, [run_row("q1-01", 1, ctxs)])
    (item,), _ = build(paths)
    assert item.passage_keys == [
        "p_45-2019-qh14_d97_k1",
        "p_45-2019-qh14_d97_k1_2",
        "p_45-2019-qh14_d8",
    ]
    assert len(item.passage_keys) == len(item.passages)


def test_group4_not_answered_error_and_no_reference_are_skipped(tmp_path):
    rows = [
        run_row("q4-01", 4, [], outcome="refused"),
        run_row("q1-01", 1, [], outcome="no_basis"),
        run_row("q1-02", 1, [], error="boom"),
        run_row("q1-05", 1, []),
        run_row("q2-01", 2, []),
        run_row("zz", 1, []),
    ]
    qs = [
        question("q1-01", 1),
        question("q1-02", 1),
        question("q1-05", 1, reference=None),
        question("q2-01", 2),
        question("q4-01", 4),
    ]
    items, skipped = build(setup(tmp_path, rows, qs))
    assert [i.id for i in items] == ["q2-01"]
    assert {s.id: s.reason for s in skipped} == {
        "q4-01": "not_answered",
        "q1-01": "not_answered",
        "q1-02": "error",
        "q1-05": "no_reference",
        "zz": "no_question",
    }


def test_answered_group4_row_is_skipped_as_group_4(tmp_path):
    items, skipped = build(setup(tmp_path, [run_row("q4-01", 4, [])]))
    assert items == [] and [(s.id, s.reason) for s in skipped] == [("q4-01", "group_4")]


def test_context_budget_truncates_and_flags(tmp_path):
    ctxs = [ctx("d:97", ART97[:20]), ctx("d:8", CLAUSE81)]
    paths = setup(tmp_path, [run_row("q1-01", 1, ctxs)])
    (item,), _ = build(paths, context_chars=100)
    assert item.context_truncated
    assert len(item.passages) == 1 and len(item.passage_keys) == 1
    assert sum(len(p) for p in item.passages) <= 100
    assert item.passage_ids == ["d:97"]


def test_run_without_context_gives_empty_passages(tmp_path):
    paths = setup(tmp_path, [run_row("q1-01", 1, [])])
    (item,), _ = build(paths)
    assert item.passages == [] and item.passage_keys == [] and item.context_source == "none"


def test_split_filter_uses_question_split(tmp_path):
    rows = [run_row("q1-01", 1, []), run_row("q1-02", 1, [])]
    paths = setup(tmp_path, rows)
    assert [i.id for i in build(paths, split="dev")[0]] == ["q1-01"]
    assert [i.id for i in build(paths, split="test")[0]] == ["q1-02"]
    assert len(build(paths, split="all")[0]) == 2


def test_resolve_passage_and_run_config(tmp_path):
    paths = setup(tmp_path, [run_row("q1-01", 1, [], config={"model": "m"})])
    lookup = ChunkLookup.load(paths[2], {"d"})
    text, meta = resolve_passage("d:8", lookup)
    assert text == CLAUSE81 + "\n" + CLAUSE82 and meta.chunk_id == "d:8:1"
    assert resolve_passage("d:9", lookup) is None
    assert [c.chunk_id for c in lookup.clauses_of("d", "8")] == ["d:8:1", "d:8:2"]
    assert run_config(paths[0]) == {"model": "m"}


def test_logged_heading_line_is_kept_when_chunk_text_lacks_it(tmp_path):
    # Log của generator có dòng tên Điều, chunk Khoản đầu không có
    heading = "Điều 8. Tên điều"
    paths = setup(tmp_path, [run_row("q1-01", 1, [ctx("d:8", heading + "\n" + CLAUSE81)])])
    (item,), _ = build(paths)
    assert item.passages[0].endswith("\n" + heading + "\n" + CLAUSE81 + "\n" + CLAUSE82)
    assert item.context_source == "chunks" and item.log_mismatch == 0


def test_logged_clause_inside_article_chunk_is_not_a_mismatch(tmp_path):
    # Generator chỉ thấy Khoản 2 của Điều 97: dùng log, không tính là kho lệch
    clause = "2. Nghỉ Tết Âm lịch 05 ngày."
    paths = setup(tmp_path, [run_row("q1-01", 1, [ctx("d:97:2", clause)])])
    (item,), _ = build(paths)
    assert item.passages[0].endswith("\n" + clause) and item.log_mismatch == 0
    assert item.context_source == "chunks"


def test_long_clause_logged_cut_is_completed_from_article_chunk(tmp_path):
    clause2 = "2. " + "Khoản dài. " * 200
    article = "Điều 5. Tên\n1. Khoản một.\n" + clause2 + "\n3. Khoản ba không được lấy."
    cut = clause2[:1500]
    paths = setup(tmp_path, [run_row("q1-01", 1, [ctx("d:5:2", cut)])])
    chunks = [chunk("d:5", "article", article, "5")]
    paths[2].write_text(json.dumps(chunks[0]) + "\n", encoding="utf-8")
    (item,), _ = build(paths)
    assert item.passages[0].endswith("\n" + clause2.strip())
    assert "Khoản ba" not in item.passages[0] and "Khoản một" not in item.passages[0]
    assert item.log_mismatch == 0 and item.context_source == "chunks"


def test_generator_dropped_passages_are_counted_but_context_is_not_cut_again(tmp_path):
    # generate ghi context = kept vào state, nên dòng run đã không còn đoạn bị bỏ
    row = run_row(
        "q1-01",
        1,
        [ctx("d:97", ART97), ctx("d:8", CLAUSE81)],
        warnings=["bỏ 2 đoạn cuối vì vượt ngân sách token ngữ cảnh", "cảnh báo khác"],
    )
    (item,), _ = build(setup(tmp_path, [row]))
    assert item.dropped_by_generator == 2
    assert len(item.passages) == 2
    (clean,), _ = build(setup(tmp_path, [run_row("q1-01", 1, [ctx("d:97", ART97)])]))
    assert clean.dropped_by_generator == 0


def test_questions_from_several_files_are_merged(tmp_path):
    # Run gộp câu từ nhiều file: câu ở file thứ hai không được bỏ với lý do no_question
    run_path, questions_path, chunks_path = setup(
        tmp_path,
        [run_row("q1-01", 1, [ctx("d:97", ART97)]), run_row("q2-09", 2, [ctx("d:97", ART97)])],
    )
    extra_path = tmp_path / "questions_nodes.jsonl"
    write_questions(extra_path, [question("q2-09", 2)])
    items, skipped = build_items(
        run_path, [questions_path, extra_path], chunks_path, split="all", context_chars=100000
    )
    assert [item.id for item in items] == ["q1-01", "q2-09"]
    assert skipped == []
    _, skipped_one = build_items(
        run_path, questions_path, chunks_path, split="all", context_chars=100000
    )
    assert [s.id for s in skipped_one] == ["q2-09"]
