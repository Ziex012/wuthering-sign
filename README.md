# 鸣潮（库街区）每日签到 · GitHub Actions 部署步骤

靠 GitHub 的服务器定时执行签到，本机关机也能跑。全程约 5 分钟，不需要装任何软件。

## 文件说明

```
github-actions-sign/
├── .github/workflows/sign.yml   # 定时配置（每周一到周日 09:00 北京时间）
├── sign.py                      # 签到脚本（从环境变量读取 token）
└── README.md                    # 本说明
```

脚本读取 token 的优先级：**环境变量 `KURO_TOKEN` > 同目录 `config.json`**。云端只用环境变量，token 不会写进仓库文件。

## 部署步骤

### 1. 建仓库
在 GitHub 新建一个仓库，**建议设为 Private（私有）**。仓库名随意，例如 `wuthering-sign`。

### 2. 上传文件
把本目录下这三个文件（含 `.github/workflows/` 子目录）上传到仓库：
- `.github/workflows/sign.yml`
- `sign.py`
- `README.md`（可选）

> 注意：`.github` 是隐藏目录，用网页上传时需要新建路径，或直接把整个文件夹拖进去；用 Git 命令最简单：
> ```bash
> cd github-actions-sign
> git init && git remote add origin https://github.com/<你的用户名>/<仓库名>.git
> git add -A && git commit -m "init" && git push -u origin main
> ```

### 3. 配置 Token（关键）
进入仓库 **Settings → Secrets and variables → Actions → New repository secret**，添加：

| Name | Value | 说明 |
|------|-------|------|
| `KURO_TOKEN` | `eyJ...`（你的完整 token） | 必填。从库街区 APP 抓包获取，ey 开头，整段复制 |
| `KURO_SOURCE` | `android` | 选填。app 抓包填 `android`，网页 h5 抓包填 `h5`，留空默认 `android` |

**不要把 token 直接写进代码或 README，只能放 Secrets。**

### 4. 手动测试
打开仓库 **Actions** 标签 → 左侧选「鸣潮每日签到」→ 右侧 **Run workflow** → 点绿色按钮。

等几秒刷新页面，点进这次运行看日志。看到 `签到成功` 或 `今日已签到` 就配置好了。

### 5. 自动运行
配置成功后，每天北京时间 09:00 自动签到，无需任何操作。

## 常见问题

**Q：定时任务好像没准时跑？**
A：GitHub 定时任务在整点后可能延迟 5–30 分钟，高峰期更久，属正常。想改时间就改 `sign.yml` 里 `cron` 的值——注意那是 **UTC 时间**，北京时间减 8 小时（北京 09:00 = UTC 01:00）。

**Q：token 过期了怎么办？**
A：从库街区 APP 重新抓包，把新 token 更新到仓库的 `KURO_TOKEN` Secret 里即可（Settings → Secrets → 点进去 Update）。脚本会在日志里提示「Token 已失效」。

**Q：仓库显示「Actions 被暂停 / scheduled workflow disabled」？**
A：GitHub 对长期（约 60 天）无提交活动的仓库会暂停定时任务。偶尔 commit 一次任意小改动（或改下 README）即可恢复。

**Q：本地原来的定时任务要不要关掉？**
A：建议关掉，避免两边重复跑。云端签到幂等（同日已签会跳过），但没必要两份。

## 安全提示
- token 等价于账号登录凭证，泄露可能导致账号被他人操作。
- 仓库保持 Private，token 只存 Secrets。
- 如果 token 曾误提交到公开仓库，立即去库街区 APP 重新登录使其失效，再换新的。
