from evalkit import report


def test_published_accuracy_tables_match_measurements(capsys):
    report.main()
    output = capsys.readouterr().out
    document = (report.ROOT / "EVALUATION.md").read_text(encoding="utf-8")
    tables = [block for block in output.split("\n\n") if block.startswith("| ")]
    assert len(tables) == 6
    for table in tables:
        assert table in document
