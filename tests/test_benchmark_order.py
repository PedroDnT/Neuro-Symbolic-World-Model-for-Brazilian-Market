"""The benchmark rule comes before every run, proved from invented git histories. No network."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from src.benchmark.check_order import ROOT, RULES, RUNS_DIR, check, main, rule_section

RULE_FILE, SECOND = RULES[RUNS_DIR], "store/benchmark_1b"

RULE = "# Benchmark\n\nIntro.\n\n## Rule\n\n### Models\n\nThe rule, version 1.\n\n## Result\n\nNot run yet.\n"
CHANGED = RULE.replace("version 1", "version 2")
WITH_RESULT = RULE.replace("Not run yet.", "Model A won.")


class Repo:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("start", {"README.md": "start\n"})

    def git(self, *arguments: str) -> str:
        names = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER")
                 for what, value in (("NAME", "Test"), ("EMAIL", "test@example.com"))}
        clean = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        done = subprocess.run(["git", "-c", "commit.gpgsign=false", *arguments], cwd=self.path, capture_output=True, text=True,
                              env={**clean, **names, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def write(self, name: str, text: str) -> None:
        (self.path / name).parent.mkdir(parents=True, exist_ok=True)
        (self.path / name).write_text(text, encoding="utf-8")

    def commit(self, message: str, files: dict[str, str]) -> str:
        for name, text in files.items():
            self.write(name, text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def rule(self, text: str = RULE) -> str:
        return self.commit("rule", {RULE_FILE: text})

    def run(self, name: str = "a/report.json") -> str:
        return self.commit("run", {f"{RUNS_DIR}/{name}": f"{name}\n"})

    def problems(self) -> str:
        """The problems as 1 text. Empty when the order is right."""
        return "\n".join(check(self.path)[0])


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path / "repo")


def test_the_section_ends_at_the_next_heading_of_its_level():
    section = rule_section(RULE)
    assert section.startswith("## Rule") and section.endswith("The rule, version 1.")
    assert rule_section(WITH_RESULT) == rule_section(RULE.replace("Intro.", "Other.")) == section
    assert rule_section(RULE.replace("\n", "\r\n")) == section


def test_a_heading_inside_a_code_block_does_not_end_the_section():
    text = RULE.replace("### Models", "```\n## not a heading\n```")
    assert "version 1" in rule_section(text)


@pytest.mark.parametrize("text", ["# Benchmark\n", RULE + "\n## Rule\n\nAnother one.\n", None])
def test_no_section_or_2_sections_give_none(text):
    assert rule_section(text) is None


def test_no_run_yet(repo, capsys):
    repo.rule()
    assert main([], root=repo.path) == 0
    assert "no run yet" in capsys.readouterr().out


def test_the_rule_before_the_run_is_right(repo, capsys):
    repo.rule()
    repo.rule(CHANGED)
    repo.run()
    repo.commit("result", {RULE_FILE: CHANGED.replace("Not run yet.", "Model A won.")})
    repo.run("b/report.json")
    assert main([], root=repo.path) == 0
    assert "ok" in capsys.readouterr().out


def test_a_run_before_the_rule_fails(repo, capsys):
    repo.run()
    repo.rule()
    assert main([], root=repo.path) == 1
    assert "not before" in capsys.readouterr().err


def test_the_rule_in_the_same_commit_as_the_run_fails(repo):
    repo.commit("both", {RULE_FILE: RULE, f"{RUNS_DIR}/a.json": "1\n"})
    assert "not before" in repo.problems()


def test_a_change_of_the_rule_after_the_run_fails(repo):
    repo.rule()
    repo.run()
    changed = repo.rule(CHANGED)
    assert changed[:10] in repo.problems()


def test_a_change_that_is_taken_back_still_fails(repo):
    repo.rule()
    repo.run()
    repo.rule(CHANGED)
    repo.rule(RULE)
    assert "not before" in repo.problems()


def test_a_deleted_run_still_counts(repo):
    repo.run()
    repo.git("rm", "-q", "-r", RUNS_DIR)
    repo.git("commit", "-q", "-m", "delete")
    repo.rule()
    assert "not before" in repo.problems()


def test_no_rule_fails_with_and_without_a_run(repo):
    assert "no section" in repo.problems()
    repo.write(RULE_FILE, RULE)
    assert "not committed" in repo.problems()
    (repo.path / RULE_FILE).unlink()
    repo.run()
    assert "no section" in repo.problems()


def test_a_dirty_rule_fails_and_a_dirty_result_does_not(repo):
    repo.rule()
    repo.write(RULE_FILE, WITH_RESULT)
    assert repo.problems() == ""
    repo.write(RULE_FILE, CHANGED)
    assert "not committed" in repo.problems()
    repo.git("add", "-A")
    repo.write(RULE_FILE, RULE)
    assert "staged" in repo.problems()


@pytest.mark.parametrize("ignored", [False, True])
def test_an_uncommitted_run_file_fails(repo, ignored):
    repo.commit("ignore", {".gitignore": "*.json\n" if ignored else "\n"})
    repo.rule()
    repo.write(f"{RUNS_DIR}/a/ledger.json", "{}\n")
    assert "a/ledger.json" in repo.problems()


def test_a_changed_run_file_fails(repo):
    repo.rule()
    repo.run()
    repo.write(f"{RUNS_DIR}/a/report.json", "changed\n")
    assert "a/report.json" in repo.problems()


def test_rule_and_run_that_reach_main_through_merges(repo):
    repo.git("checkout", "-q", "-b", "rule")
    repo.rule()
    repo.git("checkout", "-q", "main")
    repo.commit("other work", {"other.txt": "1\n"})
    repo.git("merge", "-q", "--no-ff", "-m", "merge the rule", "rule")
    repo.git("checkout", "-q", "-b", "runs")
    repo.run()
    repo.git("checkout", "-q", "main")
    repo.commit("more work", {"other.txt": "2\n"})
    repo.git("merge", "-q", "--no-ff", "-m", "merge the runs", "runs")
    assert repo.problems() == ""


def test_a_run_on_a_branch_without_the_rule_fails_after_the_merge(repo):
    """The merge puts the rule first in main, but the run did not have it."""
    repo.git("branch", "runs")
    repo.rule()
    repo.git("checkout", "-q", "runs")
    repo.run()
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "merge the runs", "runs")
    assert "not before" in repo.problems()


def test_a_merge_that_changes_the_rule_after_the_run_fails(repo):
    repo.rule()
    repo.git("branch", "side")
    repo.run()
    repo.git("checkout", "-q", "side")
    repo.commit("other work", {"other.txt": "1\n"})
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "--no-commit", "side")
    merge = repo.rule(CHANGED)
    assert len(repo.git("rev-parse", f"{merge}^@").split()) == 2
    assert merge[:10] in repo.problems()


def test_a_merge_that_brings_back_an_old_rule_after_the_run_fails(repo):
    """No commit writes a new text here: the merge takes the text of the old branch."""
    repo.rule()
    repo.git("branch", "old")
    repo.rule(CHANGED)
    run = repo.run()
    repo.git("checkout", "-q", "old")
    repo.commit("other work", {"other.txt": "1\n"})
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "--no-commit", "old")
    repo.rule(RULE)
    assert run[:10] in repo.problems() and "another text" in repo.problems()


def test_a_run_file_that_only_a_merge_commit_adds_counts(repo):
    repo.git("branch", "side")
    repo.commit("work", {"work.txt": "1\n"})
    repo.git("checkout", "-q", "side")
    repo.commit("other work", {"other.txt": "1\n"})
    repo.git("merge", "-q", "--no-ff", "--no-commit", "main")
    repo.run()
    repo.rule()
    assert "not before" in repo.problems()


def test_a_shallow_clone_fails(repo, tmp_path, capsys):
    repo.rule()
    repo.run()
    repo.git("clone", "-q", "--depth", "1", f"file://{repo.path}", str(tmp_path / "shallow"))
    assert main([], root=tmp_path / "shallow") == 1
    assert "shallow" in capsys.readouterr().err


def test_a_directory_that_is_not_the_top_of_a_repository_fails(repo, tmp_path, capsys):
    (tmp_path / "plain").mkdir()
    assert main([], root=tmp_path / "plain") == 1
    repo.commit("directory", {"sub/a.txt": "1\n"})
    assert main([], root=repo.path / "sub") == 1
    assert "top" in capsys.readouterr().err


def test_each_round_has_its_own_rule_and_its_own_runs(repo, capsys):
    repo.rule()
    repo.run()
    # The rule of the second round comes after the runs of the first one, and before its own.
    repo.commit("rule of round 1b", {RULES[SECOND]: CHANGED})
    assert main([SECOND], root=repo.path) == 0
    assert f"no run yet: no commit has a file in {SECOND}/" in capsys.readouterr().out
    repo.commit("run of round 1b", {f"{SECOND}/a.json": "1\n"})
    assert main([], root=repo.path) == main([f"{SECOND}/"], root=repo.path) == 0
    repo.commit("late rule", {RULES[SECOND]: RULE})
    assert main([RUNS_DIR], root=repo.path) == 0
    assert main([SECOND], root=repo.path) == 1
    assert "not before" in capsys.readouterr().err
    repo.write(f"{SECOND}/b.json", "1\n")
    assert repo.problems() == ""


def test_the_runs_of_a_round_without_its_rule_fail(repo, capsys):
    repo.rule()
    repo.commit("run of round 1b", {f"{SECOND}/a.json": "1\n"})
    assert main([SECOND], root=repo.path) == 1
    assert f"{RULES[SECOND]} has no section" in capsys.readouterr().err


def test_an_unknown_directory_is_a_wrong_argument(repo):
    with pytest.raises(SystemExit) as stop:
        main(["store/other"], root=repo.path)
    assert stop.value.code == 2


def test_the_document_of_this_repository_has_1_rule_and_a_result():
    text = (ROOT / RULE_FILE).read_text(encoding="utf-8")
    assert rule_section(text) is not None
    assert "\n## Result\n" in text
