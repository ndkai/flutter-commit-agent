# Flutter AI Commit Agent (aicm)

> Tự động đồng bộ remote, chạy analyze & test, dùng AI viết conventional commit rồi commit và push. Hỗ trợ GitHub AI và OpenAI.

Tự động: **sync remote → add → analyze → test → AI commit message → commit → sync lại → push** cho project Flutter.

**Yêu cầu:** Python 3.8+, Git, Flutter. API key qua env (GitHub AI hoặc OpenAI).

## Cài đặt

```bash
pip install openai
```

## Cấu hình

```bash
# GitHub AI
export GITHUB_AI_API_KEY="github_pat_..."

# hoặc OpenAI
export OPENAI_API_KEY="sk-..."
```

## Chạy

Trong **thư mục gốc project Flutter** (git repo):

```bash
python3 aicm.py
```

Tùy chọn: `AICM_PULL_STRATEGY=rebase|merge`, `AICM_AI_MODEL`, `AICM_AI_ENDPOINT`.
# flutter-commit-agent
