import pytest
from app import paper

def test_paper_position_lifecycle_and_pnl(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "DB_PATH", str(tmp_path / "paper.sqlite3"))
    paper.initialize_paper_store()
    opened = paper.open_position("BTCUSDT", "LONG", 2, 100)
    assert opened["status"] == "OPEN"
    closed = paper.close_position(opened["id"], 105)
    assert closed["status"] == "CLOSED"
    assert closed["gross_pnl"] == 10
    assert closed["fees_paid"] > 0
    assert closed["slippage_cost"] > 0
    assert closed["realized_pnl"] < closed["gross_pnl"]
    summary = paper.paper_summary()
    assert summary["open_count"] == 0
    assert summary["closed_count"] == 1
    assert summary["gross_pnl"] == 10
    assert summary["realized_pnl"] < 10

def test_paper_rejects_bad_symbol_and_duplicate_close(tmp_path, monkeypatch):
    monkeypatch.setattr(paper, "DB_PATH", str(tmp_path / "paper.sqlite3"))
    paper.initialize_paper_store()
    with pytest.raises(ValueError):
        paper.open_position("BADCOIN", "LONG", 1, 10)
    opened = paper.open_position("ETHUSDT", "SHORT", 1, 20)
    paper.close_position(opened["id"], 18)
    with pytest.raises(ValueError):
        paper.close_position(opened["id"], 18)
