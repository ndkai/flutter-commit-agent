"""
Flutter Agent: sync remote → add → [analyze] → [test] → AI commit → commit → sync lại → push.
Merge/pull cực kỳ quan trọng: luôn đồng bộ với remote trước và trước khi push.
Chạy trong thư mục gốc project Flutter.

Chỉ chạy analyze/test khi bật flag: aicm --analyze --test

Tùy chọn: AICM_AI_ENDPOINT, AICM_AI_MODEL, AICM_PULL_STRATEGY, AICM_DRY_RUN.
"""
import argparse
import os
import subprocess
import sys
from typing import List, Optional, Tuple

from openai import OpenAI

# --- Cấu hình (chỉ env, không hardcode key) ---
_GITHUB_AI_KEY = os.environ.get("GITHUB_AI_API_KEY") or os.environ.get("AICM_AI_API_KEY")
_OPENAI_KEY = os.environ.get("OPENAI_API_KEY")

if _GITHUB_AI_KEY:
    AI_BASE_URL: Optional[str] = os.environ.get("AICM_AI_ENDPOINT", "https://models.github.ai/inference")
    AI_API_KEY = _GITHUB_AI_KEY
    MODEL = os.environ.get("AICM_AI_MODEL", "openai/gpt-4o")
else:
    AI_BASE_URL = None
    AI_API_KEY = _OPENAI_KEY or ""
    MODEL = os.environ.get("AICM_AI_MODEL", "gpt-4o-mini")

SYSTEM_QA = "You are a Senior Flutter QA & Dev. Make decisions based on logs. Reply briefly."
SYSTEM_COMMIT = "You are a Senior Flutter dev. Write ONE concise conventional commit message from the diff. Return ONLY the message, no quotes or explanation."
DIFF_EXCLUDE = "':(exclude)*.g.dart' ':(exclude)*.freezed.dart' ':(exclude)pubspec.lock' ':(exclude)dist/*'"
MAX_DIFF_CHARS = 4000
MAX_TEST_LOG_CHARS = 500
AI_REQUEST_TIMEOUT = 60

PULL_STRATEGY = os.environ.get("AICM_PULL_STRATEGY", "rebase")
REMOTE = "origin"
DRY_RUN = os.environ.get("AICM_DRY_RUN", "").lower() in ("1", "true", "yes")


class FlutterAgent:
    """Agent tự động: sync → add → analyze → test → AI commit → commit → sync → push."""

    def __init__(self) -> None:
        branch = self._run_sh("git rev-parse --abbrev-ref HEAD")
        if branch.startswith("ERROR:"):
            print(f"❌ Không phải git repo hoặc lỗi: {branch}")
            sys.exit(1)
        self.current_branch = branch
        self._client: Optional[OpenAI] = None

    def _get_client(self) -> Optional[OpenAI]:
        """Lazy init OpenAI client (một lần)."""
        if not AI_API_KEY:
            return None
        if self._client is None:
            kwargs: dict = {"api_key": AI_API_KEY}
            if AI_BASE_URL:
                kwargs["base_url"] = AI_BASE_URL
            self._client = OpenAI(**kwargs)
        return self._client

    def _run_sh(self, cmd: str) -> str:
        try:
            out = subprocess.check_output(
                cmd, shell=True, stderr=subprocess.STDOUT, timeout=300
            )
            return out.decode("utf-8", errors="replace").strip()
        except subprocess.TimeoutExpired:
            return "ERROR: Command timed out (300s)"
        except subprocess.CalledProcessError as e:
            return f"ERROR: {e.output.decode('utf-8', errors='replace').strip()}"

    def _run_git_raw(self, args: List[str], timeout: int = 120) -> Tuple[bool, str]:
        """Chạy git với list args, trả về (thành_công, output)."""
        try:
            out = subprocess.check_output(
                ["git"] + args,
                stderr=subprocess.STDOUT,
                timeout=timeout,
            )
            return True, out.decode("utf-8", errors="replace").strip()
        except subprocess.CalledProcessError as e:
            return False, e.output.decode("utf-8", errors="replace").strip()
        except subprocess.TimeoutExpired:
            return False, "Command timed out"

    def _sync_with_remote(self, step_name: str) -> bool:
        """
        Đồng bộ với remote: fetch rồi pull (rebase hoặc merge).
        Trả về True nếu thành công, False nếu conflict hoặc lỗi.
        """
        print(f"🔄 [Agent] {step_name}: đang fetch & pull từ {REMOTE}...")
        fetch_ok, fetch_out = self._run_git_raw(["fetch", REMOTE], timeout=60)
        if not fetch_ok:
            print(f"⚠️ [Agent] Fetch thất bại (có thể chưa có remote): {fetch_out[:200]}")
            # Vẫn tiếp tục: có thể push lần đầu hoặc làm việc offline

        pull_args = (
            ["pull", "--rebase", REMOTE, self.current_branch]
            if PULL_STRATEGY == "rebase"
            else ["pull", REMOTE, self.current_branch]
        )
        ok, out = self._run_git_raw(pull_args, timeout=120)
        if ok:
            if "Already up to date" in out or not out:
                print(f"✅ [Agent] Đã đồng bộ với remote (đã là mới nhất).")
            else:
                print(f"✅ [Agent] Đã kéo và merge/rebase xong.")
            return True

        out_lower = out.lower()
        # Remote chưa có branch (push lần đầu) → coi như không cần pull, tiếp tục
        if "couldn't find remote ref" in out_lower or "no such ref" in out_lower:
            print(f"✅ [Agent] Remote chưa có branch này, sẽ push lần đầu.")
            return True
        if "conflict" in out_lower or "CONFLICT" in out:
            print("❌ [Agent] Có CONFLICT khi merge/rebase. Không tự động sửa.")
            print(out[:800])
            print("\n💡 Cách xử lý:")
            if PULL_STRATEGY == "rebase":
                print("   1. Sửa conflict trong các file được liệt kê.")
                print("   2. git add . && git rebase --continue")
                print("   3. Hoặc hủy: git rebase --abort")
            else:
                print("   1. Sửa conflict trong các file được liệt kê.")
                print("   2. git add . && git commit (hoặc git merge --continue)")
                print("   3. Hoặc hủy: git merge --abort")
            print("   4. Chạy lại script khi xong.")
            return False
        print(f"❌ [Agent] Pull thất bại: {out[:500]}")
        return False

    def _has_uncommitted_changes(self) -> bool:
        """Có thay đổi chưa commit (working tree hoặc index)."""
        ok, out = self._run_git_raw(["status", "--porcelain"], timeout=10)
        return ok and bool(out and out.strip())

    def _run_git_commit(self, msg: str) -> bool:
        """Commit bằng list args để tránh shell injection."""
        try:
            subprocess.check_output(
                ["git", "commit", "-m", msg],
                stderr=subprocess.STDOUT,
                timeout=60,
            )
            return True
        except subprocess.CalledProcessError as e:
            out = e.output.decode("utf-8", errors="replace")
            print(f"❌ git commit thất bại: {out}")
            return False

    def _think(self, system_prompt: str, user_content: str) -> Optional[str]:
        client = self._get_client()
        if not client:
            print("❌ Thiếu API key. Đặt GITHUB_AI_API_KEY hoặc OPENAI_API_KEY trong env.")
            return None
        try:
            r = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                timeout=AI_REQUEST_TIMEOUT,
            )
            return (r.choices[0].message.content or "").strip()
        except Exception as e:
            print(f"❌ Lỗi AI: {e}")
            return None

    def execute(self, run_analyze: bool = False, run_test: bool = False) -> bool:
        """Chạy toàn bộ flow. run_analyze/run_test: chỉ chạy khi truyền --analyze/--test. Trả về True nếu thành công."""
        print(f"🚀 [Agent] Branch: {self.current_branch}")

        # Bước 0: Nếu có thay đổi chưa commit → stash, pull, rồi stash pop
        stashed = False
        if self._has_uncommitted_changes():
            print("📦 [Agent] Đang tạm cất thay đổi (stash) để pull...")
            ok, out = self._run_git_raw(["stash", "push", "-u", "-m", "aicm: before pull"], timeout=30)
            if not ok:
                print(f"❌ [Agent] Stash thất bại. Không thể pull khi có thay đổi chưa commit.\n{out[:300]}")
                return False
            stashed = True
        if not self._sync_with_remote("Bước 0 – Đồng bộ trước khi làm việc"):
            if stashed:
                self._run_git_raw(["stash", "pop"])  # lấy lại thay đổi dù pull fail
            return False
        if stashed:
            ok, out = self._run_git_raw(["stash", "pop"], timeout=30)
            if not ok:
                print("❌ [Agent] Stash pop thất bại (có thể conflict). Sửa xong chạy: git stash pop hoặc git stash drop")
                print(out[:400])
                return False
            print("📦 [Agent] Đã lấy lại thay đổi (stash pop).")

        # Bước 1: Add
        print("🔍 [Agent] Đang add thay đổi...")
        self._run_sh("git add .")

        # Diff staged (loại file generate)
        diff_cmd = f"git diff --cached -- . {DIFF_EXCLUDE}"
        diff = self._run_sh(diff_cmd)
        if diff.startswith("ERROR:"):
            print(f"❌ [Agent] Lỗi lấy diff: {diff}")
            return False
        if not diff or diff.isspace():
            print("✅ Không có thay đổi staged. Thoát.")
            return True  # không coi là lỗi

        # Bước 2: Flutter analyze (chỉ khi --analyze)
        if run_analyze:
            print("🛡️ [Agent] Đang chạy flutter analyze...")
            analyze_log = self._run_sh("flutter analyze")
            if "error" in analyze_log.lower():
                print("❌ [Agent] Có lỗi analyze. Không push.")
                print(analyze_log)
                return False

        # Bước 3: Flutter test (chỉ khi --test)
        if run_test:
            print("🧪 [Agent] Đang chạy flutter test...")
            test_log = self._run_sh("flutter test")
            if "ERROR" in test_log or "failed" in test_log.lower():
                excerpt = test_log[:MAX_TEST_LOG_CHARS]
                decision = self._think(
                    SYSTEM_QA,
                    f"Unit test fail. Log:\n{excerpt}\n\nCó nên vẫn commit không? Trả lời YES hoặc NO và lý do ngắn.",
                )
                if decision:
                    print(f"🤔 [Agent]: {decision}")
                if not decision or "NO" in decision.upper():
                    print("🛑 Dừng để sửa test.")
                    return False

        # Bước 4: AI viết commit message
        print("🧠 [Agent] Đang soạn commit message...")
        commit_msg = self._think(
            SYSTEM_COMMIT, f"Diff:\n{diff[:MAX_DIFF_CHARS]}"
        )
        if not commit_msg:
            return False
        # Chuẩn hóa: bỏ ngoặc kép thừa, dùng một dòng (git commit -m)
        if len(commit_msg) >= 2 and commit_msg[0] == '"' and commit_msg[-1] == '"':
            commit_msg = commit_msg[1:-1]
        commit_msg = commit_msg.strip().split("\n")[0].strip() or commit_msg.strip()

        # Bước 5: Commit (không qua shell)
        print(f"📝 [Agent] Commit: {commit_msg}")
        if not self._run_git_commit(commit_msg):
            return False

        # Bước 6: Đồng bộ lại trước khi push (stash nếu còn thay đổi chưa commit)
        stashed6 = False
        if self._has_uncommitted_changes():
            ok, _ = self._run_git_raw(["stash", "push", "-u", "-m", "aicm: before push sync"], timeout=30)
            if ok:
                stashed6 = True
        if not self._sync_with_remote("Bước 6 – Đồng bộ trước khi push"):
            if stashed6:
                self._run_git_raw(["stash", "pop"])
            return False
        if stashed6:
            self._run_git_raw(["stash", "pop"])

        # Bước 7: Push (bỏ qua nếu AICM_DRY_RUN=1)
        if DRY_RUN:
            print("🔒 [Agent] DRY RUN: bỏ qua push (AICM_DRY_RUN=1).")
            print("🎉 [Agent] Xong (chưa push).")
            return True

        print("⬆️ [Agent] Đang push...")
        push_log = self._run_sh(f"git push {REMOTE} {self.current_branch}")
        if push_log.startswith("ERROR:"):
            print("⚠️ [Agent] Push thất bại (có thể conflict). Thử: git pull --rebase rồi chạy lại.")
            print(push_log)
            return False
        print("🎉 [Agent] Xong. Code đã lên remote.")
        return True


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Flutter AI Commit Agent: sync → add → [--analyze] [--test] → AI commit → push."
    )
    parser.add_argument(
        "--analyze",
        action="store_true",
        help="Chạy flutter analyze trước khi commit.",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Chạy flutter test trước khi commit.",
    )
    return parser.parse_args()


def main() -> int:
    """Entry point. Trả về 0 thành công, 1 lỗi."""
    try:
        args = _parse_args()
        agent = FlutterAgent()
        ok = agent.execute(run_analyze=args.analyze, run_test=args.test)
        return 0 if ok else 1
    except KeyboardInterrupt:
        print("\n🛑 Đã dừng.")
        return 130
    except Exception as e:
        print(f"❌ Lỗi: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
