# 贡献指南

## 开始之前

请先阅读 [AGENTS.md](AGENTS.md)，了解 v0.3 架构不变量、分层依赖与最小验证矩阵。
较大功能、Schema 变更或跨模块改动，请先通过 RFC Issue 达成一致再编码；小修复和文档改进可直接提交 PR。

## 保密与安全

切勿在 Issue、PR、测试样例或截图中粘贴未公开的真实在投论文内容、审稿人原文、私有文件路径或 OpenReview / API 凭证。
使用虚构或已公开且可分享的样例，提交前检查日志、命令输出与截图是否已脱敏。

## 本地开发环境

需要 Python 3.11+，在仓库根目录运行：

```sh
python3 - <<'PYTHON'
import subprocess
import sys
from pathlib import Path

python = Path(sys.executable)
framework = Path(sys.base_prefix) / "Resources/Python.app/Contents/MacOS/Python"
if sys.platform == "darwin" and framework.is_file():
    python = framework
subprocess.run([str(python), "-m", "venv", ".venv"], check=True)
PYTHON
. .venv/bin/activate
python -m pip install -e '.[dev]' 'ruff==0.15.7'
```

固定 Ruff 0.15.7 以兼容现有格式基线，避免新版本默认格式化 Markdown 带来无关文档改动。
网络探测与外部 Agent 在单元测试中使用 mock，无需真实凭证或网络请求。

## 提交前验证

按 [AGENTS.md](AGENTS.md) 的最小验证矩阵执行；修改 Python 核心或测试时运行：

```sh
ruff check .
ruff format --check .
mypy src
pytest
```

确保 `state` 与 `controller` 覆盖率达到 90%。涉及 `website/` 时同时运行前端与桥接检查：

```sh
(cd website && npm ci && npm run typecheck && npm run build && npm run test:ui)
ruff check website/bridge
pytest tests/test_v03_inspector.py
```

首次运行 UI 测试前，在 `website/` 运行 `npx playwright install chromium`。
在 PR 中记录运行过的命令与结果，并同步相关规范文档。

### 安装包与 CI 诊断

修改打包配置、随包资源或 CLI 入口时，还需验证正式安装包。以下命令从 sdist 构建 wheel，
在独立环境安装，再从源码目录外检查 CLI、MCP、本机审阅页和离线导出：

```sh
python -m pip install build
python -m build
repo_dir="$PWD"
package_check_dir=$(mktemp -d)
python -m venv "$package_check_dir/venv"
"$package_check_dir/venv/bin/python" -m pip install dist/*.whl
(cd "$package_check_dir" && "$package_check_dir/venv/bin/python" -I "$repo_dir/scripts/ci/verify_installed.py")
```

完成前端构建及 Chromium 安装后，可让浏览器测试使用同一 wheel：

```sh
(cd website && node --test tests/support.test.mjs)
REBUTTAL_BIN="$package_check_dir/venv/bin/rebuttal" \
  UI_ARTIFACT_DIR="$repo_dir/artifacts/ui" npm --prefix website run test:ui
```

CI 的 Python 任务保存 JUnit 与覆盖率 XML，打包任务保存构建和安装验证日志；
浏览器测试失败时保存日志、截图与 Playwright trace。产物可从对应 Actions 运行页下载，保留 7 天。
本地 `artifacts/` 已忽略。浏览器用例仅操作合成或公开样例，不应把真实工作区用于此诊断流程。

## PR 与合并

从最新 `upstream/main` 新建独立分支，完成本地验证后推送到 Fork，再创建 PR。
CI 会在分支推送及 PR 更新时运行。等待 PR 最新提交的 4 个 Python 矩阵任务、Package Installation 与 Website 任务全部通过，
并完成代码审查、解决冲突后再合并；追加提交或更新主分支后，应等待新一轮 CI。
建议维护者为 `main` 配置必须通过 CI 与审查的分支保护，避免提前合并。
已有必需检查列表的仓库应将新增的 `Package Installation` 一并加入。
macOS CI 固定使用 `macos-26-intel`，避免当前 ARM64 托管运行器分配失败；仍执行全部 macOS 测试。
macOS CI 使用 Framework 内实际解释器创建虚拟环境，避免启动器的二次执行被实验沙箱拒绝。

## Commit 与许可证

按单一目的拆分提交，使用无 emoji 的英文 Conventional Commits，例如 `fix(adapters): ...` 或 `chore(ci): ...`。
关联 Issue 时在提交正文注明 `Closes #ID`。
提交贡献即表示同意将该贡献以本项目的 [MIT License](LICENSE) 发布。
