import contextlib
import importlib.util
import io
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_package_files.py"
_spec = importlib.util.spec_from_file_location("check_package_files", SCRIPT)
assert _spec and _spec.loader
cpf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cpf)


def git_repo(tmp_path, files):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for name in files:
        p = repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    return repo


def make_tar(path, names, dirs=()):
    with tarfile.open(path, "w:gz") as tf:
        for d in dirs:
            info = tarfile.TarInfo(d)
            info.type = tarfile.DIRTYPE
            tf.addfile(info)
        for n in names:
            data = b"x"
            info = tarfile.TarInfo(n)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return str(path)


def make_zip(path, names, dirs=()):
    with zipfile.ZipFile(path, "w") as zf:
        for d in dirs:
            zf.writestr(d, "")
        for n in names:
            zf.writestr(n, "x")
    return str(path)


class Result:
    def __init__(self, returncode, stdout, stderr):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cpf.main(list(args))
        except SystemExit as e:
            code = e.code
    return Result(code, out.getvalue(), err.getvalue())


def run_cli(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


@pytest.fixture
def chart(tmp_path):
    return git_repo(tmp_path, ["chart/Chart.yaml", "chart/values.yaml", "chart/templates/a.yaml"])


def test_chart_with_only_tracked_files_passes(tmp_path, chart):
    tgz = make_tar(
        tmp_path / "c.tgz",
        ["chart/Chart.yaml", "chart/values.yaml", "chart/templates/a.yaml"],
        dirs=["chart", "chart/templates"],
    )
    r = run("--root", str(chart / "chart"), tgz)
    assert r.returncode == 0, r.stderr
    assert "every file is tracked" in r.stdout


def test_chart_with_untracked_file_fails(tmp_path, chart):
    tgz = make_tar(tmp_path / "c.tgz", ["chart/Chart.yaml", "chart/my-values.yaml"])
    r = run("--root", str(chart / "chart"), tgz)
    assert r.returncode == 1
    assert "chart/my-values.yaml" in r.stderr
    assert "chart/Chart.yaml" not in r.stderr


def test_untracked_file_inside_tracked_folder_fails(tmp_path, chart):
    tgz = make_tar(tmp_path / "c.tgz", ["chart/templates/b.yaml"])
    assert run("--root", str(chart / "chart"), tgz).returncode == 1


def test_allow_glob_accepts_downloaded_dependency(tmp_path, chart):
    tgz = make_tar(tmp_path / "c.tgz", ["chart/Chart.yaml", "chart/charts/dep-1.0.0.tgz"])
    assert run("--root", str(chart / "chart"), tgz).returncode == 1
    r = run("--root", str(chart / "chart"), "--allow", "charts/*.tgz", tgz)
    assert r.returncode == 0, r.stderr


def test_allow_glob_does_not_match_other_folders(tmp_path, chart):
    tgz = make_tar(tmp_path / "c.tgz", ["chart/charts/sub/x.yaml"])
    assert run("--root", str(chart / "chart"), "--allow", "charts/*.tgz", tgz).returncode == 1


def test_dependency_archive_members_accepted_under_charts(tmp_path, chart):
    dep = make_tar(tmp_path / "dep-1.0.0.tgz", ["dep/Chart.yaml", "dep/templates/a.yaml"])
    tgz = make_tar(
        tmp_path / "c.tgz",
        ["chart/Chart.yaml", "chart/charts/dep/Chart.yaml", "chart/charts/dep/templates/a.yaml"],
    )
    assert run("--root", str(chart / "chart"), tgz).returncode == 1
    r = run("--root", str(chart / "chart"), "--dependency", dep, tgz)
    assert r.returncode == 0, r.stderr


def test_file_missing_from_dependency_archive_fails(tmp_path, chart):
    dep = make_tar(tmp_path / "dep-1.0.0.tgz", ["dep/Chart.yaml"])
    tgz = make_tar(tmp_path / "c.tgz", ["chart/charts/dep/Chart.yaml", "chart/charts/dep/notes.txt"])
    r = run("--root", str(chart / "chart"), "--dependency", dep, tgz)
    assert r.returncode == 1
    assert "chart/charts/dep/notes.txt" in r.stderr
    assert "chart/charts/dep/Chart.yaml" not in r.stderr


def test_archive_with_repeated_file_fails(tmp_path, chart):
    names = ["chart/Chart.yaml", "chart/values.yaml", "chart/values.yaml"]
    r = run("--root", str(chart / "chart"), make_tar(tmp_path / "c.tgz", names))
    assert r.returncode == 1
    assert "holds files more than once" in r.stderr
    assert "chart/values.yaml" in r.stderr
    assert "chart/Chart.yaml" not in r.stderr
    assert "does not track" not in r.stderr


def test_repeated_file_is_found_after_normalising_names(tmp_path, chart):
    names = ["chart/values.yaml", "chart/./values.yaml", "chart/notes.txt"]
    r = run("--root", str(chart / "chart"), make_tar(tmp_path / "c.tgz", names))
    assert r.returncode == 1
    assert "holds files more than once" in r.stderr
    assert "does not track" in r.stderr and "chart/notes.txt" in r.stderr


def test_dependency_folder_next_to_its_archive_fails(tmp_path, chart):
    dep = make_tar(tmp_path / "dep-1.0.0.tgz", ["dep/Chart.yaml"])
    names = ["chart/Chart.yaml", "chart/charts/dep/Chart.yaml", "chart/charts/dep/Chart.yaml"]
    r = run("--root", str(chart / "chart"), "--dependency", dep, make_tar(tmp_path / "c.tgz", names))
    assert r.returncode == 1
    assert "chart/charts/dep/Chart.yaml" in r.stderr
    assert "every file is tracked" not in r.stdout


def test_unreadable_dependency_archive_is_an_error(tmp_path, chart):
    junk = tmp_path / "dep.tgz"
    junk.write_bytes(b"not an archive")
    tgz = make_tar(tmp_path / "c.tgz", ["chart/Chart.yaml"])
    r = run("--root", str(chart / "chart"), "--dependency", str(junk), tgz)
    assert r.returncode == 2
    assert "dependency archive" in r.stderr


def test_wheel_from_src_layout_needs_strip(tmp_path):
    repo = git_repo(tmp_path, ["src/pkg/__init__.py", "src/pkg/a.py"])
    whl = make_zip(
        tmp_path / "pkg-1.0-py3-none-any.whl",
        ["pkg/__init__.py", "pkg/a.py", "pkg-1.0.dist-info/METADATA", "pkg-1.0.dist-info/RECORD"],
        dirs=["pkg/"],
    )
    assert run("--root", str(repo), whl).returncode == 1
    r = run("--root", str(repo), "--strip", "src/", whl)
    assert r.returncode == 0, r.stderr


def test_wheel_with_stray_files_fails(tmp_path):
    repo = git_repo(tmp_path, ["pkg/__init__.py"])
    whl = make_zip(
        tmp_path / "pkg.whl",
        ["pkg/__init__.py", "pkg/__pycache__/a.cpython-311.pyc", "pkg/b.py.bak"],
    )
    r = run("--root", str(repo), whl)
    assert r.returncode == 1
    assert "pkg/__pycache__/a.cpython-311.pyc" in r.stderr
    assert "pkg/b.py.bak" in r.stderr


def test_dist_info_only_accepted_at_top_level_of_wheel(tmp_path):
    repo = git_repo(tmp_path, ["pkg/__init__.py"])
    whl = make_zip(tmp_path / "pkg.whl", ["pkg/x.dist-info/secret"])
    assert run("--root", str(repo), whl).returncode == 1


def test_dist_info_named_file_is_not_generated(tmp_path):
    repo = git_repo(tmp_path, ["pkg/__init__.py"])
    whl = make_zip(tmp_path / "pkg.whl", ["pkg/__init__.py", "pkg-1.0.dist-info"])
    r = run("--root", str(repo), whl)
    assert r.returncode == 1
    assert "pkg-1.0.dist-info" in r.stderr


def test_sdist_generated_files_accepted(tmp_path):
    repo = git_repo(tmp_path, ["pyproject.toml", "README.md", "pkg/__init__.py"])
    sdist = make_tar(
        tmp_path / "pkg-1.0.tar.gz",
        [
            "pkg-1.0/pyproject.toml",
            "pkg-1.0/README.md",
            "pkg-1.0/pkg/__init__.py",
            "pkg-1.0/PKG-INFO",
            "pkg-1.0/setup.py",
        ],
    )
    r = run("--root", str(repo), sdist)
    assert r.returncode == 0, r.stderr


def test_chart_with_sdist_file_names_fails(tmp_path, chart):
    tgz = make_tar(tmp_path / "c.tgz", ["chart/Chart.yaml", "chart/PKG-INFO", "chart/setup.py"])
    r = run("--root", str(chart / "chart"), tgz)
    assert r.returncode == 1
    assert "chart/PKG-INFO" in r.stderr and "chart/setup.py" in r.stderr


def test_sdist_pkg_info_in_subfolder_is_not_generated(tmp_path):
    repo = git_repo(tmp_path, ["pkg/__init__.py"])
    sdist = make_tar(tmp_path / "s.tar.gz", ["pkg-1.0/pkg/PKG-INFO"])
    assert run("--root", str(repo), sdist).returncode == 1


def test_dot_slash_member_names_are_normalised(tmp_path):
    repo = git_repo(tmp_path, ["pkg/__init__.py"])
    whl = make_zip(tmp_path / "pkg.whl", ["./pkg/__init__.py"])
    assert run("--root", str(repo), whl).returncode == 0


def test_tar_member_without_folder_is_reported(tmp_path):
    repo = git_repo(tmp_path, ["a.txt"])
    tgz = make_tar(tmp_path / "c.tgz", ["stray.txt"])
    r = run("--root", str(repo), tgz)
    assert r.returncode == 1
    assert "stray.txt" in r.stderr


def test_any_bad_archive_fails_the_run(tmp_path):
    repo = git_repo(tmp_path, ["pkg/__init__.py"])
    good = make_zip(tmp_path / "good.whl", ["pkg/__init__.py"])
    bad = make_zip(tmp_path / "bad.whl", ["pkg/.env"])
    r = run("--root", str(repo), good, bad)
    assert r.returncode == 1
    assert "good.whl: every file is tracked" in r.stdout
    assert "pkg/.env" in r.stderr


def test_empty_archive_fails(tmp_path):
    repo = git_repo(tmp_path, ["a"])
    tgz = make_tar(tmp_path / "e.tgz", [], dirs=["chart"])
    r = run("--root", str(repo), tgz)
    assert r.returncode == 1
    assert "holds no files" in r.stderr


def test_unreadable_archive_fails(tmp_path):
    repo = git_repo(tmp_path, ["a"])
    junk = tmp_path / "junk.tgz"
    junk.write_bytes(b"not an archive")
    r = run("--root", str(repo), str(junk))
    assert r.returncode == 1
    assert "cannot read" in r.stderr


def test_missing_archive_fails(tmp_path):
    repo = git_repo(tmp_path, ["a"])
    r = run("--root", str(repo), str(tmp_path / "nope.tgz"))
    assert r.returncode == 1
    assert "cannot read" in r.stderr


def test_root_outside_git_fails_closed(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    whl = make_zip(tmp_path / "pkg.whl", ["pkg/__init__.py"])
    r = run("--root", str(plain), whl)
    assert r.returncode == 2
    assert "cannot list" in r.stderr


def test_root_with_no_tracked_files_fails_closed(tmp_path):
    repo = git_repo(tmp_path, [])
    whl = make_zip(tmp_path / "pkg.whl", ["pkg/__init__.py"])
    r = run("--root", str(repo), whl)
    assert r.returncode == 2
    assert "tracks no files" in r.stderr


def test_main_in_process(tmp_path, chart, capsys, monkeypatch):
    tgz = make_tar(tmp_path / "c.tgz", ["chart/Chart.yaml", "chart/x.local.yaml"])
    assert cpf.main(["--root", str(chart / "chart"), tgz]) == 1
    assert "chart/x.local.yaml" in capsys.readouterr().err
    tgz2 = make_tar(tmp_path / "d.tgz", ["chart/Chart.yaml"])
    assert cpf.main(["--root", str(chart / "chart"), tgz2]) == 0
    monkeypatch.setattr(cpf.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("no git")))
    assert cpf.main(["--root", str(chart), tgz2]) == 2


def test_no_archives_is_a_usage_error():
    assert run().returncode == 2


def test_cli_entrypoint(tmp_path, chart):
    tgz = make_tar(tmp_path / "c.tgz", ["chart/Chart.yaml", "chart/.env"])
    r = run_cli("--root", str(chart / "chart"), tgz)
    assert r.returncode == 1
    assert "chart/.env" in r.stderr
