"""Prove from the git history that the benchmark rule was fixed before the first run.

    python -m src.benchmark.check_order [RUNS_DIR]

RUNS_DIR is store/benchmark (the default) or the directory of another round. RULES gives the rule file of each one.

The rule is the section "## Rule" of this file, up to the next heading of its level. Only the text of this section
counts, because the section "Result" of the same file is written after the runs. A run is any file under RUNS_DIR. The
order is right when all of these are true:

- every commit that changed the section comes before (is an ancestor of) every commit that added a run file
- the section at each of these run commits is the section of today
- the section and every file under RUNS_DIR are committed

Ancestry is used and not dates, because a date can be wrong or set by hand. A merge commit changes the section, or
adds a file, only when the result is in none of its parents. A run file that was deleted later still counts, and so
does a change of the section that was taken back.

What this cannot prove: that nobody ran a model outside RUNS_DIR first, or that the history was not rewritten.

Exit code: 0 the order is right or there is no run yet, 1 any problem, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[2]
RUNS_DIR = "store/benchmark"  # round 1
# The runs directory of each round -> its rule file.
RULES = {RUNS_DIR: "docs/BENCHMARK_ROUND1.md", "store/benchmark_1b": "docs/BENCHMARK_ROUND1B.md"}
HEADING = "## Rule"


class GitError(RuntimeError):
    """The history cannot be read, so nothing is proved."""


def runs_dir(directory: Path) -> str:
    """The key of RULES for a directory. ValueError when no round has it."""
    name = "/".join(directory.resolve().parts[-2:])
    if name not in RULES:
        raise ValueError(f"{directory} is not the directory of a round: {' or '.join(RULES)}")
    return name


def rule_section(text: Optional[str]) -> Optional[str]:
    """The text of the section with its heading. None when the file has no such section, or more than 1."""
    if text is None:
        return None
    sections: list[list[str]] = []
    inside = fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        elif not fence and re.match(r"##?\s", line):
            inside = line.rstrip() == HEADING
            if inside:
                sections.append([])
        if inside:
            sections[-1].append(line)
    return "\n".join(sections[0]).rstrip() if len(sections) == 1 else None


class History:
    """The commits that HEAD reaches, and what they hold at the 2 paths."""

    def __init__(self, root: Path, runs: str = RUNS_DIR) -> None:
        self.root, self.runs, self.rule_file = root, runs, RULES[runs]
        try:
            top = self._git("rev-parse", "--show-toplevel").strip()
        except GitError as error:
            raise GitError(f"{root} is not the top of a git repository: {error}") from None
        if Path(top).resolve() != root.resolve():
            raise GitError(f"{root} is not the top of its git repository, which is {top}")
        if self._git("rev-parse", "--is-shallow-repository").strip() != "false":
            raise GitError("this is a shallow clone: the commits that prove the order are missing. "
                           "Run: git fetch --unshallow")
        # Newest first, and a commit never after its parents.
        lines = self._git("rev-list", "--topo-order", "--parents", "HEAD").splitlines()
        self.parents = {commit: parents for commit, *parents in map(str.split, lines)}
        self._objects = self._object_ids()
        self._sections: dict[Optional[str], Optional[str]] = {None: None}
        self._listed: dict[Optional[str], frozenset[str]] = {None: frozenset()}

    def _git(self, *arguments: str, given: Optional[str] = None) -> str:
        # A git hook sets GIT_DIR and others, which would point to another repository. Replaced objects are not the history.
        clean = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        try:
            done = subprocess.run(["git", "--no-replace-objects", *arguments], cwd=self.root, input=given,
                                  capture_output=True, encoding="utf-8", errors="replace", env=clean)
        except OSError as error:
            raise GitError(f"cannot run git: {error}") from None
        if done.returncode != 0:
            raise GitError(done.stderr.strip() or f"git {arguments[0]} failed")
        return done.stdout

    def _object_ids(self) -> dict[tuple[str, str], Optional[str]]:
        """(commit, path) -> the id of the file or directory there. None when the commit does not have it."""
        asked = [(commit, path) for commit in self.parents for path in (self.rule_file, self.runs)]
        answer = self._git("cat-file", "--batch-check=%(objectname)", given="".join(f"{c}:{p}\n" for c, p in asked))
        lines = answer.splitlines()
        if len(lines) != len(asked):
            raise GitError("git cat-file gave another number of answers than questions")
        return {key: None if line.endswith(" missing") else line for key, line in zip(asked, lines)}

    def section(self, commit: str) -> Optional[str]:
        blob = self._objects[commit, self.rule_file]
        if blob not in self._sections:
            self._sections[blob] = rule_section(self._git("cat-file", "blob", blob))
        return self._sections[blob]

    def files(self, commit: str) -> frozenset[str]:
        """The run files of a commit."""
        tree = self._objects[commit, self.runs]
        if tree not in self._listed:
            names = self._git("ls-tree", "-r", "--name-only", "-z", commit, "--", self.runs)
            self._listed[tree] = frozenset(filter(None, names.split("\0")))
        return self._listed[tree]

    def rule_changes(self) -> list[str]:
        """The commits with a section that none of their parents has, newest first."""
        return [commit for commit, parents in self.parents.items()
                if self.section(commit) not in ({self.section(parent) for parent in parents} or {None})]

    def run_commits(self) -> list[str]:
        """The commits with a run file that none of their parents has, newest first."""
        return [commit for commit, parents in self.parents.items()
                if self.files(commit) - frozenset().union(*map(self.files, parents))]

    def before(self, commit: str) -> set[str]:
        """Every ancestor of a commit, without the commit itself."""
        found, waiting = set(), list(self.parents[commit])
        while waiting:
            one = waiting.pop()
            if one not in found:
                found.add(one)
                waiting += self.parents[one]
        return found

    def head(self) -> str:
        return next(iter(self.parents))

    def staged_section(self) -> Optional[str]:
        listed = self._git("ls-files", "--stage", "-z", "--", self.rule_file)
        return rule_section(self._git("cat-file", "blob", listed.split()[1])) if listed else None

    def uncommitted_runs(self) -> list[str]:
        """The run files that are new, changed, deleted or ignored."""
        state = self._git("status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--ignored=matching",
                          "--", self.runs)
        return sorted(entry[3:] for entry in state.split("\0") if entry)

    def name(self, commit: str) -> str:
        return self._git("show", "--no-patch", "--date=short", "--format=%h (%cd, %s)", "--abbrev=10", commit).strip()


def check(root: Path = ROOT, runs_at: str = RUNS_DIR) -> tuple[list[str], str]:
    """(problems, what was found). The order is proved when there is no problem."""
    history, rule_file = History(root, runs_at), RULES[runs_at]
    today, path = history.section(history.head()), root / rule_file
    problems = []
    written = rule_section(path.read_text(encoding="utf-8")) if path.is_file() else None
    if written != today:
        problems.append(f"the Rule section of {rule_file} has a change that is not committed")
    elif today is None:
        problems.append(f'{rule_file} has no section "{HEADING}", or more than 1')
    elif history.staged_section() != today:
        problems.append(f"the Rule section of {rule_file} has a staged change that is not committed")
    problems += [f"not committed: {name}" for name in history.uncommitted_runs()]

    runs, changes = history.run_commits(), history.rule_changes()
    if not runs:
        return problems, f"no run yet: no commit has a file in {runs_at}/"
    late: dict[str, str] = {}  # rule commit -> the oldest run commit that it does not come before
    for run in reversed(runs):
        earlier = history.before(run)
        for change in changes:
            if change not in earlier:
                late.setdefault(change, run)
        if today is not None and history.section(run) != today:
            problems.append(f"the run commit {history.name(run)} has another text of the Rule section than today")
    problems += [f"the Rule section was changed in {history.name(change)}, which is not before the run commit "
                 f"{history.name(run)}" for change, run in late.items()]
    if problems:
        return problems, ""
    return [], f"ok: the Rule section was last changed in {history.name(changes[0])}, before the first run commit {history.name(runs[-1])}"


def main(arguments: Optional[list[str]] = None, *, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.benchmark.check_order", description=__doc__.split("\n")[0])
    parser.add_argument("directory", nargs="?", default=RUNS_DIR, metavar="RUNS_DIR", help=" or ".join(RULES))
    given = parser.parse_args(arguments).directory
    if (name := given.rstrip("/")) not in RULES:
        parser.error(f"{given} is not the directory of a round: {' or '.join(RULES)}")
    try:
        problems, found = check(root, name)
    except GitError as error:
        problems, found = [str(error)], ""
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(found)
    return 0


if __name__ == "__main__":
    sys.exit(main())
