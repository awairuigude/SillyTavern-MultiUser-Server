# 银月主题与推理前缀的兼容修复

## 适用范围

Myriad Stars 和 Oathbreaker 的部分版本包含【Sanmingyue】预设工具。旧启动器加载的银月 v1.2.0 会在初始化时把推理前缀设成 `[metacognition]`。当实际回复以 `<thinking>` 开头时，酒馆可能把推理块留在正文里，导致选项插件误读格式示例，或让变量更新的等待动画一直显示。

本工具只处理已核实的两版启动器，按完整脚本的 SHA-256 识别。它将原版银月的显示和卸载代码保留在各自的启动器中，移除写入推理设置的函数和调用。月亮样式、其他模块、脚本开关、变量与自定义 CSS 均保留。仅当当前配置中的旧启动器已启用、预设含双标记格式且自动解析仍使用旧前后缀时，才把前缀改为 `<thinking>`。工具不读取聊天记录，不改写历史消息。

仓库不含任何用户预设。仅更新代码不会自动迁移已有账号。重新导入旧预设或旧标签页回写配置后，可以重新运行检查。修改过的未知版本会跳过并计入 `unknown_launchers`，需要人工核对。

## 操作步骤

在 Linux 上使用 Python 3.10 或更高版本。从仓库根目录运行。操作前让受影响的用户保存草稿并关闭旧页面，避免同时写入。选一个只有管理员能访问、位于仓库和网站目录外的工作目录。下面以 root 操作为例。

1. 准备与旧启动器一致的 [银月 v1.2.0 原文件](https://cdn.jsdelivr.net/gh/25guoshamaodiao/-Heart-Sound@v1.2.0/思维链/银月/silver-moon.js)，原样保存为 `/root/silver-moon.js`。工具只读本地文件，校验其 SHA-256 后才处理，不执行下载代码。
2. 先运行只读检查，核对预计修改的文件数。需要写入时，为本次备份指定一个尚不存在的目录。
3. 写入后再检查，预期 `files=0`。用户重新加载酒馆后确认银月可展开，刷新后推理前缀仍为 `<thinking>`。不需要重启酒馆。

```sh
python3 -B tools/test_repair_silver_moon.py
python3 -B tools/repair_silver_moon.py data /root/silver-moon.js
python3 -B tools/repair_silver_moon.py data /root/silver-moon.js --apply /root/silver-before
python3 -B tools/repair_silver_moon.py data /root/silver-moon.js
```

## 备份与回滚

写入前工具在私有目录按相对路径保存原文件，并在 `manifest.json` 记录修改前后的校验值。每个文件单独原子替换。不要把备份、清单、运行中的用户配置或聊天记录上传到 GitHub。

只使用本机本次操作生成的可信备份。以下命令会检查备份及当前文件，遇到后续编辑会停止，需手动合并对应字段。回滚会恢复旧启动器及其覆盖设置的行为。

```sh
python3 -B tools/repair_silver_moon.py data --restore /root/silver-before
```
