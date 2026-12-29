## LocalAudio Server v2.2.0 · SQ 自动授权

新版屏幕插件可通过 TeamSpeak 自动获取个人中继账号，首次验证后本机加密保存，无需续签。保留原固定账号的部署仍支持旧客户端。

### 新安装

下载 **LocalAudio-Server.tar.gz** 和 **SHA256SUMS.txt**。服务端离线包已包含 Debian amd64 Docker 镜像。

```bash
sha256sum -c SHA256SUMS.txt &&
tar -xzf LocalAudio-Server.tar.gz &&
cd LocalAudio-Server &&
sudo bash install.sh
```

按提示填写 SQ 地址、端口、用户名和密码。自动授权使用现有 TS 连接，无需 Bot 或 HTTPS。请勿将原始 SQ 端口直接开放至公网。

### 升级

请先备份原部署目录。升级已有固定账号服务时，将最后一条命令换成 `sudo bash install.sh /原部署目录`。继续使用 21113 TCP/UDP 和现有的 UDP 中继端口范围。旧版限时凭据或特殊网络部署请先查看[部署指南](https://github.com/NingQ197/LocalAudio-NingQ/blob/v2.2.0/offline/README.md)。
