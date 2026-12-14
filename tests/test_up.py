import pytest

from opslab import up


def test_erpnext_passwords_are_written_once_and_the_rest_of_the_example_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(up, "INFRA", tmp_path)
    (tmp_path / "erpnext").mkdir()
    (tmp_path / "erpnext" / ".env.example").write_text("# comment\nDB_ROOT_PASSWORD=\nADMIN_PASSWORD=\nERP_PORT=8080\n")

    up._passwords("erpnext")
    first = (tmp_path / "erpnext" / ".env").read_text()
    up._passwords("erpnext")

    env = dict(line.split("=", 1) for line in first.splitlines()[1:])
    assert (tmp_path / "erpnext" / ".env").read_text() == first
    assert len(env["ADMIN_PASSWORD"]) > 12 and env["ADMIN_PASSWORD"] != env["DB_ROOT_PASSWORD"]
    assert env["ERP_PORT"] == "8080"


def test_waiting_gives_up_with_the_last_reason():
    def never():
        raise RuntimeError("still starting")

    with pytest.raises(RuntimeError, match="still starting"):
        up.wait("ERPNext", never, timeout=0, pause=0)
