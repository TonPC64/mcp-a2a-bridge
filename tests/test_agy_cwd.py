from pathlib import Path

from examples import run_agy_co_developer as agy


def test_split_cwd(tmp_path, monkeypatch):
    monkeypatch.setattr(agy, "ALLOWED_ROOTS", [tmp_path.resolve()])
    repo = tmp_path / "repo"
    repo.mkdir()
    default = Path("/default")
    assert agy.split_cwd("do it", default) == (default, "do it", None)
    assert agy.split_cwd(f"cwd: {repo}\ndo it", default) == (repo.resolve(), "do it", None)
    assert agy.split_cwd("cwd: /etc\ndo it", default)[2] is not None
    assert agy.split_cwd(f"cwd: {tmp_path}/../x\ndo it", default)[2] is not None
