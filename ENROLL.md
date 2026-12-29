# LocalAudio 中继自动授权

适用于同一台 Debian 主机上的 TeamSpeak 3 和 TURN。每个 TS 身份首次使用时验证一次。账号不设到期时间，插件用 Windows DPAPI 保存到当前 Windows 用户下，按 TS 服务器身份、用户身份和目标地址隔离。换电脑或清空缓存后，同一个 TS 身份可自动取回原账号。手动配置的中继继续按原配置工作。

## 从旧版升级

先备份原部署目录。保留旧版 .env、secrets、certs、静态账号、密码、TURN_REALM 及端口映射。不要把旧账号改成个人账号。新部署可复制 .env.example 为 .env，填写 TURN_PUBLIC_IP、TURN_REALM、TURN_USERNAME 并创建 secrets/turn-password（随机强密码，至少 24 位）。使用 TURN_AUTH_MODE=static。REST 过期凭据模式不能同时启用。

1. TS 的原始 ServerQuery 只监听本机，或通过安全隧道映射至本机。创建专用查询账号，允许选择对应虚拟服务器、执行 serverinfo、clientlist -uid 和 clientinfo，并允许定向私信 sendtextmessage targetmode=1。需要能看到目标频道的用户并读取 client_meta_data。把 TS_QUERY_USER、TS_SERVER_ID（默认 1）、TS_QUERY_PORT（默认 10011）写入 .env。查询密码单独保存为 enrollment-secrets/query-password。不要使用管理员账号。查询服务每轮读取在线用户，需允许本机查询频率，勿向公网开放查询接口。
2. 保留 TS 原有语音端口、TURN 21113 UDP/TCP 和原 UDP 中继端口段。签发走 TS 现有连接，不监听任何公网端口，无需申请证书。升级时关闭旧签发容器和旧防火墙规则。保留原 master 和 accounts 目录。若从旧版自动签发服务升级，先备份并移走旧签发证书和私钥，不要把它们挂载给新容器。
3. 在部署目录以 root 执行以下命令。先建目录，再按上两步放入文件。主密钥只生成一次，与 accounts 目录、旧配置一同安全备份。

```sh
install -d -m 700 -o 65534 -g 65534 accounts enrollment-secrets
mkdir -p secrets certs
umask 077
test -s enrollment-secrets/master || openssl rand -hex 32 > enrollment-secrets/master
# 确认已放置查询密码和原有 TURN 密码
chown 65534:65534 enrollment-secrets/{master,query-password} secrets/turn-password
chmod 400 enrollment-secrets/{master,query-password} secrets/turn-password
docker compose -f compose.yaml -f compose.enroll.yaml config --quiet
docker compose -f compose.yaml -f compose.enroll.yaml build
docker compose -f compose.yaml -f compose.enroll.yaml up -d
docker compose -f compose.yaml -f compose.enroll.yaml ps
```

## 使用与撤销

新版屏幕插件连接 TS 后打开共享面板，保持自动地址，凭据栏留空。插件通过 TS 元数据提交一次性 RSA 公钥。服务端核对在线身份后用 RSA-OAEP SHA-256 加密凭据，通过 TS 定向私信回传。插件会拦截对应消息。TS 日志可能记录密文。成功后不会定期请求凭据。签发服务不可用时已缓存用户仍可使用原中继，首次用户仍可尝试 P2P。旧版客户端需已有有效的原静态配置。

在部署目录列出个人账号或禁用指定账号。以下命令使用 Bash。撤销会阻止重新签发和新建分配，已有连接可能持续到分配失效。旧共享账号仍可使用，撤销个人账号不会同时禁用共享账号。

```sh
dc() { docker compose -f compose.yaml -f compose.enroll.yaml "$@"; }
dc exec issuer python3 -c 'import sqlite3; print(*sqlite3.connect("/data/turndb").execute("select name,revoked from enrollment"),sep="\n")'
dc exec issuer python3 /issuer.py revoke la-替换为完整账号
```

账号名为 la- 加 SHA-256(服务器 UID + 英文冒号 + 用户 UID) 的前 40 个十六进制字符。首次授权允许能登录此 TS 的普通客户端，开放服应先设置加入权限。永久凭据泄露后可能被复制使用，需主动撤销。请维护服务器安全更新并限制 ServerQuery 权限。
