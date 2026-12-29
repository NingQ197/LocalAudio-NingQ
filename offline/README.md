# LocalAudio 屏幕共享中继 · SQ 版

支持 Debian 12/13 amd64。解压到新目录后进入该目录，执行以下命令。

```bash
sudo bash install.sh
```

输入 SQ 地址、端口、用户名和密码。同机通常使用 127.0.0.1 和 10011。这里填写原始 ServerQuery 端口，不是 TS 语音端口或 SSH 端口。密码输入时不回显。安装包包含镜像，不需要从镜像仓库拉取。系统尚未安装 Docker 或 Python 3 时，脚本会通过 Debian 软件源安装。

## 升级

再次执行同一条命令可更新配置，直接回车保留原 SQ 信息。默认数据目录为 /opt/localaudio-sq。已有旧版固定账号的部署，请在新目录解压后指定原部署目录，例如：

```bash
sudo bash install.sh /root/ts3screen
```

请先备份原目录。脚本读取原 .env、secrets 中的 TURN 密码、已有的 enrollment-secrets/master 与 accounts。原目录中的 Compose turn 和 issuer 服务通过项目标签识别。手动 docker run 部署需要先备份配置并停止旧容器，确保端口空闲。旧版客户端继续使用原静态账号。全新部署生成独立的随机静态密码，不能恢复丢失的旧密码。旧版限时 REST 凭据、非默认端口、TLS 或 IPv6 特殊部署请保留原服务，不要直接覆盖。

## 网络与权限

- 客户端自动使用当前 TS 地址的 21113 端口，请把中继部署在该地址指向的主机上。SQ 可以位于另一台主机。入站放行 21113 TCP/UDP 和 UDP 中继端口段（默认 49160–49200），保留 TS 语音端口。脚本不修改防火墙。自动授权不需要 HTTPS 或新增公网签发端口。
- SQ 使用原生文本协议。仅通过本机、受保护的内网或安全隧道连接，勿向公网开放。建议使用专用账号，允许选择虚拟服务器、读取 serverinfo、clientlist -uid、clientinfo 和 client_meta_data，并允许向普通用户发送定向私信。确保能查看相关频道成员且不会触发 SQ 查询频率限制。预检不会向真实用户发送测试消息。
- 多个在线虚拟服务器时可指定 ID，例如 `sudo TS_SERVER_ID=2 bash install.sh`。没有 serverlist 权限时默认尝试 ID 1。
- 自动检测使用默认路由与 STUN。多网卡或公网映射特殊时可在命令中指定 TURN_RELAY_IP（本机网卡地址）和 TURN_PUBLIC_IP（公网地址）。仅内网使用时可指定 TURN_PUBLIC_IP 为本机私网 IPv4 地址。

## 使用与维护

安装屏幕版插件后进入 TS，打开共享面板，保持自动地址且账号栏留空。插件通过 TS 传递临时公钥，SQ 核对在线身份后定向返回加密数据，客户端拦截消息并加密保存凭据。TS 日志可能记录密文。身份和中继目标不变时不需要续签。新账号只能由在线 TS 用户申请。公开允许访客加入的服务器应先设置适当的加入权限。

```bash
sudo docker ps --filter name=localaudio
sudo docker logs --tail 30 localaudio-issuer
sudo docker exec localaudio-issuer python3 -c 'import sqlite3; print(*sqlite3.connect("/data/turndb").execute("select name,revoked from enrollment"),sep="\n")'
sudo docker exec localaudio-issuer python3 -IB /issuer.py revoke la-替换为完整账号
```

禁用个人账号可阻止新建分配和重新签发，现有分配可能持续到失效。共享静态账号不受此操作影响。请妥善保管 sq-current、sq-backup-*、accounts 和原配置，不要公开上传这些目录。容器使用主机网络，以非 root 用户运行。
