# 迁移已有的多用户酒馆

公开仓库提供程序和工具。原账号、登录信息、聊天、世界书、个人预设和插件配置只随私有加密备份迁移。只克隆仓库无法找回这些内容。恢复整机副本时使用备份里的程序版本，避免代码与数据不匹配。

## 换服务器前

以下脚本适用于 Ubuntu 24.04 x86-64、systemd、Node 安装在 `/opt/sillytavern-runtime`、应用安装在 `/opt/sillytavern`、账号数据在应用内 `data/`、酒馆监听 `127.0.0.1:7893` 的部署。使用 root，先确认数据没有另挂磁盘或通过链接指向外部目录。外置数据库、挂载卷和第三方服务须分别备份。

1. 在低峰期让用户保存对话，关闭酒馆页面。最终迁移时先停止旧机的写入，保留旧机直到验收通过。
2. 从此仓库取出 `tools/backup-server.sh`、`tools/restore-server.sh`。可从其他目录运行，无需把仓库放在应用路径。
3. 运行下列命令，在终端交互输入长随机口令。将口令单独保存在密码管理器，不要将其写入命令或仓库。

```bash
install -d -m 700 /root/st-transfer
file="/root/st-transfer/st-$(date +%Y%m%d-%H%M%S).tar.gz.gpg"
bash tools/backup-server.sh "$file"
bash tools/restore-server.sh "$file"
```

将生成的 `.tar.gz.gpg`、同名 `.sha256` 和恢复脚本复制到旧服务器之外，校验通过后再切换。每次操作只产生一个时间点的副本。日常本地备份不能替代异机备份。若程序在归档时报文件变化，应停止写入后换一个新文件名重试。

包含应用代码、依赖、Node、配置、账号数据库、用户数据、角色广场、扩展和酒馆服务单元。保留已编译的前端资源和 Webpack 缓存，减少首次启动时的内存占用。排除普通缓存、上传临时目录、访问日志、旧备份、缩略图和 Git 元数据。备份含账号及密钥等敏感数据，不能上传到公开仓库。脚本不复制原主机的 TLS 私钥、反向代理、系统账号、定时任务或 DNS 设置。

## 在新服务器恢复

准备干净的 Ubuntu 24.04 x86-64 主机，建议至少 2 GB 内存和 5 GB 空闲磁盘，数据量增加时要预留解密和解包空间。仅恢复自己创建并可信的归档。脚本会安装备份里的程序与服务单元。不要先在 `/opt/sillytavern` 克隆仓库，也不要预建同名服务账号。

把工具和两个备份文件放到仅 root 可读的目录。下例假设当前目录内有 `tools/`，并将文件名换为自己的备份名。

```bash
apt-get update
apt-get install -y gnupg python3 curl ca-certificates
file=/root/st-transfer/example.tar.gz.gpg
bash tools/restore-server.sh "$file"            # 仅检查、解密和试解包
bash tools/restore-server.sh "$file" --install  # 在空主机安装并启动
systemctl status sillytavern --no-pager
curl -fsSL -o /dev/null -w '%{http_code}\n' http://127.0.0.1:7893/
```

默认校验模式不安装服务。安装模式遇到已存在的目录、服务或同名用户和组会停止。失败时先检查 `journalctl -u sillytavern -n 80`，保留已恢复的数据。不要用重复覆盖的办法重试。如果启动耗时较长，先检查服务是否已启动。无需另外运行 `npm ci`。

## 切换域名

先通过 SSH 本地转发或新机内网确认可以登录。检查角色广场、聊天末楼、预设开关和扩展，确认账号和数据齐全后再切换。在新机配置反向代理，代理到 `http://127.0.0.1:7893`，开启 HTTPS。若更换域名，检查 `config.yaml` 中的主机白名单及反代设置，修改后重启酒馆。不要将酒馆端口直接开放到公网。

Nginx 的 HTTPS 站点可以使用这样的代理段。保留真实域名，使用新机证书。根据实际业务调整上传限制。

```nginx
location / {
    proxy_pass http://127.0.0.1:7893;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_buffering off;
    proxy_read_timeout 600s;
    client_max_body_size 512m;
}
```

切换 DNS 后在 HTTPS 站点重新验收，并在新机重新安排定期备份和异机保存。旧机暂停写入，防止两个副本产生不同的聊天历史。若新站验收失败，先保全新写入的数据，再将流量切回旧站。

## 单独迁移明月剧情引导

完整恢复后已有的设置随数据还原，无需重复安装。只有在重新导入旧预设、旧世界书时，才需要使用 `tools/plot_guidance.py`。它复用同目录 `repair_silver_moon.py` 的备份和回滚函数。工具不会下载第三方预设或世界书，不读取聊天，不访问模型。

指定单个账号目录。在 `明月秋青Myriad Stars` 中开启大纲流续写，关闭禁止转述、防抢话和将括号视为场外指令的旧格式规则。添加可开关的剧情引导，按本轮授权将话意写成指定说话人的直接对白，保留纯动作和内心活动。只在当前选中该预设时才同步当前设置。可选的 `--world` 只匹配已知版本苍玄界世界书的两条指令，遇到未知版本会停止。

关闭旧页面，在 Linux 上操作。将账号和文件名换为实际值。无需调整世界书时省略 `--world` 参数。

```bash
account=/opt/sillytavern/data/ACCOUNT
book='你的世界书文件名.json'
python3 -B tools/test_plot_guidance.py
python3 -B tools/plot_guidance.py "$account" --world "$book"
python3 -B tools/plot_guidance.py "$account" --world "$book" --apply /root/plot-before
python3 -B tools/plot_guidance.py "$account" --world "$book"  # 预期 files=0
```

每次写入使用新的私有备份目录。若要回滚同一账号且没有后续编辑，可执行 `python3 -B tools/plot_guidance.py "$account" --restore /root/plot-before`。检测到新编辑会停止，以免覆盖。仅使用自己保管的可信备份。重新打开酒馆查看提示词列表，历史消息保持原样。
