# Flutter AI Commit Agent (aicm)

> Tự động đồng bộ remote, dùng AI viết conventional commit rồi commit và push. Tùy chọn chạy analyze/test qua flag. Hỗ trợ GitHub AI và OpenAI.

Flow: **sync remote → add → [--analyze] [--test] → AI commit → commit → sync lại → push**. Mặc định không chạy analyze/test; thêm `--analyze` và/hoặc `--test` nếu cần.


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
python3 aicm.py              # chỉ sync, add, AI commit, push
python3 aicm.py --analyze    # thêm bước flutter analyze
python3 aicm.py --test       # thêm bước flutter test
python3 aicm.py --analyze --test
```

### Gõ `aicm` ở mọi project

Thêm thư mục `bin` của repo vào PATH để gõ `aicm` từ bất kỳ đâu:

```bash
# Trong ~/.zshrc (hoặc ~/.bashrc). Thay /đường/dẫn/repo bằng thư mục bạn clone repo về.
export PATH="/đường/dẫn/repo/bin:$PATH"
```

Ví dụ: clone về `~/projects/stupid_aiagent` → `export PATH="$HOME/projects/stupid_aiagent/bin:$PATH"`.

Mở lại terminal (hoặc `source ~/.zshrc`), sau đó trong bất kỳ project Flutter nào:

```bash
cd /đường/dẫn/project-flutter
aicm
aicm --analyze --test   # bật analyze + test
```

### Tùy chọn

**Flag (sau lệnh):**

| Flag | Mô tả |
|------|--------|
| `--analyze` | Chạy `flutter analyze` trước khi commit |
| `--test` | Chạy `flutter test` trước khi commit |

Xem thêm: `aicm --help`

**Biến môi trường:**

| Biến | Mô tả |
|------|--------|
| `GITHUB_AI_API_KEY` / `AICM_AI_API_KEY` | API key GitHub AI |
| `OPENAI_API_KEY` | API key OpenAI |
| `AICM_AI_ENDPOINT` | Endpoint (mặc định GitHub AI) |
| `AICM_AI_MODEL` | Model (vd. openai/gpt-4o, gpt-4o-mini) |
| `AICM_PULL_STRATEGY` | `rebase` hoặc `merge` (mặc định rebase) |
| `AICM_DRY_RUN=1` | Chạy thử, không push |
