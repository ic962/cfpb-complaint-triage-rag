# 创建并上传代码仓库（学生操作）

本项目已经在本地初始化为 Git 仓库。**不要上传 `data/`、`artifacts/`、`tools/`、`.venv/` 或批量投诉原始文本**；`.gitignore` 已排除这些目录。报告界面截图中保留了一条已公开脱敏的演示投诉；除此之外仓库不保存原始数据。AI 不能代替学生注册账号、登录或推送；以下步骤由学生本人完成。

## GitHub 方式

1. 登录 <https://github.com>，点击右上角 **New repository**。
2. Repository name 建议：`cfpb-complaint-triage-rag`；选择 Public 或 Private（按课程要求；提交给学委可用 Public 或邀请老师查看）。
3. **不要**勾选“Add a README/.gitignore/License”，避免与本地文件冲突；点击 **Create repository**。
4. 在本项目根目录打开 PowerShell，执行：

```powershell
git status
git remote add origin https://github.com/<你的用户名>/cfpb-complaint-triage-rag.git
git branch -M main
git push -u origin main
```

如果已经配置过 `origin`，用 `git remote set-url origin ...` 替换。推送时可能弹出浏览器登录或要求 Personal Access Token；请使用自己的凭据，不要把 token 写进仓库或聊天记录。

也可以在 PowerShell 中执行下面的辅助脚本，它只负责设置 `origin` 并执行 `git push -u origin main`；GitHub/Gitee 账号登录仍由你本人在浏览器中完成：

```powershell
.\scripts\push_to_remote.ps1 -RepoUrl "https://github.com/<你的用户名>/cfpb-complaint-triage-rag.git"
```

5. 仓库页面能打开后，复制浏览器地址栏 URL，填入 `docs/repo_link.txt`（只写一行 URL），并同步替换 `README.md` 末尾的占位链接。
6. 重新生成报告（含链接）：

```powershell
.\.venv\Scripts\python.exe scripts\build_report.py
```

再用 Word/LibreOffice 将 `reports\大数据应用综合实习II-实践报告.docx` 导出为 PDF（或使用课程允许的转换工具）。

## Gitee 方式

1. 登录 <https://gitee.com>，新建仓库，不要初始化 README。
2. 将下面命令中的地址替换为你的仓库地址：

```powershell
git remote add origin https://gitee.com/<你的用户名>/cfpb-complaint-triage-rag.git
git branch -M main
git push -u origin main
```

3. 同样把真实 URL 填入 `docs/repo_link.txt` 和 README，重新生成报告。

## 推送前检查

```powershell
git status --short
git ls-files | Select-String -Pattern '^data/|^artifacts/|^tools/|^\.venv/'
```

最后一条命令应当**没有输出**；如果有，说明敏感/大文件被误加入，先 `git rm --cached` 并检查 `.gitignore`。`reports/figures/` 与报告可入库；`artifacts/metrics/` 下的汇总 JSON/CSV 是可公开审计的指标，已按 `.gitignore` 例外规则入库；原始文本、完整评估样本、embedding、模型权重、Qdrant 存储和日志不会入库。
