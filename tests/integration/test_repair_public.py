from embedpilot.cli import main


def test_public_repair_rejects_unreviewed_source_before_execution(tmp_path, capsys):
    source = tmp_path / "modbus-tcp.c"
    source.write_text("unreviewed input", encoding="utf-8")
    output = tmp_path / "result"
    assert main([
        "repair-public", "--source", str(source), "--toolchain", str(tmp_path),
        "--output", str(output),
    ]) == 2
    assert "repair_public_source_mismatch" in capsys.readouterr().err
    assert not output.exists()
