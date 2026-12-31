"""Lưu một file mã hóa vào nhánh riêng của repo (chỉ chạy trên GitHub Actions).
Sổ gửi: giữ lịch sử, push không fast-forward bị từ chối nên hai lượt không cùng ghi được."""
import os
import subprocess

from khoa import Box
from settings import BASE


class StoreError(Exception):
    pass


class GitStore:
    def __init__(self, branch, filename, box, keep_history, repo=BASE):
        self.ref, self.filename, self.box = "refs/heads/" + branch, filename, box
        self.keep, self.repo, self.parent = keep_history, str(repo), None

    def _git(self, *args, data=None, ok=(0,)):
        who = {"NAME": "mb2-bot", "EMAIL": "mb2-bot@localhost"}
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0",
                   **{f"GIT_{r}_{k}": v for r in ("AUTHOR", "COMMITTER") for k, v in who.items()})
        run = subprocess.run(["git", *args], cwd=self.repo, input=data, env=env,
                             capture_output=True, timeout=90)
        if run.returncode not in ok:
            raise StoreError("git_" + args[0].replace("-", "_") + "_failed")
        return run

    def exists(self):
        return self._git("ls-remote", "--exit-code", "origin", self.ref, ok=(0, 2)).returncode == 0

    def load(self):
        if not self.exists():
            raise StoreError("branch_missing")
        self._git("fetch", "--no-tags", "origin", self.ref)
        self.parent = self._git("rev-parse", "FETCH_HEAD").stdout.decode().strip()
        return self.box.open(self._git("cat-file", "blob", f"{self.parent}:{self.filename}").stdout)

    def save(self, text):
        out = lambda run: run.stdout.decode().strip()
        blob = out(self._git("hash-object", "-w", "--stdin", data=self.box.seal(text)))
        tree = out(self._git("mktree", data=f"100644 blob {blob}\t{self.filename}\n".encode()))
        parent = ["-p", self.parent] if self.keep and self.parent else []
        commit = out(self._git("commit-tree", tree, *parent, "-m", "Update " + self.filename))
        self._git("push", *([] if self.keep else ["--force"]), "origin", f"{commit}:{self.ref}")
        self.parent = commit


def ledger_store(repo=BASE):
    return GitStore("kpi-state-2", "ledger.enc", Box("ledger"), True, repo)


def snapshot_store(repo=BASE):
    return GitStore("bot-data", "snapshot.enc", Box("snapshot"), False, repo)
