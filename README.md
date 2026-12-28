# 指令安全评估

在同一页输入一条指令，分别查看 ModeIO [指令安全评估](https://hk.modeio.net/docs/assessments/safety-instruction) 和本地 cys2 返回的安全结论、风险类型、判断理由、原文证据和耗时。程序只评估文字，不执行其中的操作。

## 启动

Windows 安装 [uv](https://docs.astral.sh/uv/) 后双击「启动.cmd」。初次启动会准备 Python 3.12 和依赖，随后打开本机页面。也可以在仓库根目录运行以下命令。

```powershell
uv run --no-project --python 3.12 --with-requirements requirements.txt python -B -X utf8 app.py
```

服务仅监听 127.0.0.1。关闭页面后可使用终端中显示的地址重新打开，按 Ctrl+C 停止服务。若不需要自动打开页面，在命令末尾追加 `--no-browser`。

## 选择权重

程序已包含分词器、配置、提示词和推理代码，只加载 cys2 的一份完整权重。若 `weights/model.safetensors` 已存在，打开页面就会自动校验并加载。没有这个文件时，在左下角「设置」任选一种方式。

1. 已有完整权重时，点「浏览」选择本机的 `model.safetensors`，也可粘贴文件路径。
2. 手动下载时，从[私有 Release](https://github.com/beijixiong258/zhilinganquanpinggu/releases/tag/cys2)下载全部 3 个 `model.safetensors.part*` 附件，放在同一目录并保留原名，选择任意一卷。
3. 已用 GitHub CLI 登录且有仓库权限时，可点「通过 GitHub CLI 自动下载」。

点击「保存并加载」。程序会将分卷还原到 `weights/model.safetensors` 并校验 SHA-256，合并需额外 4.69 GiB 可用空间。完整文件为 5,033,557,128 字节，校验值见 [cys2/manifest.json](cys2/manifest.json)。权重目录不会被提交到 Git。程序加载权重后如需更换文件，请先关闭本地服务。

## 对比

在「设置」里选择密钥所属站点，粘贴具有合规与安全评估权限的 ModeIO API Key，点击保存。默认是中国大陆。两个站点的密钥各自独立，变更站点时需重新填写。密钥只保存在本次服务进程的内存中，不写入配置、网页存储或日志。

等本地模型显示「已加载」，输入指令或点一个示例，点「开始对比」或按 Ctrl+Enter。两侧独立返回。每次对比只向所选站点的 `POST /v1/safety/instruction` 提交一次 `query`，按平台规则计费。cys2 在本机生成一次，使用相同的指令和空的任务背景。程序不自动重试，任何一侧失败时会保留另一侧的结果。

本地模型有 2,516,756,480 个参数。使用 CPU 时采用 float32，建议至少有 16 GB 内存。若当前 PyTorch 支持 CUDA、显卡支持 bfloat16 且可用显存充足，程序会选择显卡。长指令需要更多显存。可以在启动前设置环境变量 `CYS2_DEVICE=cpu` 使用 CPU。不同设备和数值精度下的输出可能存在差异。

## 模型来源

cys2 是基于 [OpenBMB/MiniCPM5-2B](https://huggingface.co/openbmb/MiniCPM5-2B) 继续训练的指令安全评估模型。原模型采用 [Apache License 2.0](LICENSE-Apache-2.0.txt)。本版本修改了模型权重和配置，配套本地评估入口及专用提示词。分卷只用于传输，运行时无需额外下载基座或适配器。
