param(
    [string]$RepoUrl = ""
)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $RepoUrl) {
    $RepoUrl = Read-Host "请输入你在 GitHub/Gitee 新建的空仓库 HTTPS URL"
}
$RepoUrl = $RepoUrl.Trim()
if ($RepoUrl -notmatch '^https://(github\.com|gitee\.com)/') {
    Write-Error "URL 应以 https://github.com/ 或 https://gitee.com/ 开头"
    exit 1
}

$existing = git remote get-url origin 2>$null
if ($LASTEXITCODE -eq 0 -and $existing) {
    git remote set-url origin $RepoUrl
} else {
    git remote add origin $RepoUrl
}
git push -u origin main
if ($LASTEXITCODE -eq 0) {
    Write-Host "推送成功。请把仓库 URL 填入 docs/repo_link.txt，并替换 README.md 的仓库链接占位符。"
} else {
    Write-Error "推送失败。请检查仓库是否为空、URL 是否正确，以及本机是否已登录 GitHub/Gitee。"
}
