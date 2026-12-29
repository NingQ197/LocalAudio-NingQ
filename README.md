<p align="center">
  <img src="docs/assets/cover.svg" width="100%" alt="LocalAudio NingQ — TeamSpeak 屏幕共享中继服务端">
</p>

<p align="center">
  <strong>为 LocalAudio 屏幕共享提供自己的中继服务器。</strong><br>
  TeamSpeak 3 · WebRTC · coturn · Debian / Docker<br>
  <sub>Design by ningq</sub>
</p>

<p align="center">
  <a href="https://github.com/NingQ197/LocalAudio-NingQ/releases/tag/v2.2.0">下载服务端</a>
  &nbsp;·&nbsp; <a href="offline/README.md">Linux 部署</a>
  &nbsp;·&nbsp; <a href="docs/TROUBLESHOOTING.md">常见问题</a>
  &nbsp;·&nbsp; <a href="https://github.com/NingQ197/LocalAudio-Plugin">LocalAudio 插件</a>
</p>

## 屏幕共享中继

LocalAudio 优先使用 P2P 直连。直连困难时，中继服务器负责转发画面和共享音轨。媒体通过 WebRTC 传输，TS 负责频道和身份信息。

**v2.2.0 支持通过 ServerQuery 自动授权。** 管理员部署一次，支持 SQ 自动授权的屏幕版插件首次连接时即可获取个人中继账号。用户无需输入账号密码或导入配置，凭据保存在本机，无需定期续签。无需额外的语音客户端或 Bot。

## 快速部署

适用于 Debian 12 / 13 amd64。从 [v2.2.0 发布页](https://github.com/NingQ197/LocalAudio-NingQ/releases/tag/v2.2.0) 下载 [LocalAudio-Server.tar.gz](https://github.com/NingQ197/LocalAudio-NingQ/releases/download/v2.2.0/LocalAudio-Server.tar.gz) 和 [SHA256SUMS.txt](https://github.com/NingQ197/LocalAudio-NingQ/releases/download/v2.2.0/SHA256SUMS.txt)，放在服务器的同一空目录内。离线包已包含 Docker 镜像。

```bash
sha256sum -c SHA256SUMS.txt &&
tar -xzf LocalAudio-Server.tar.gz &&
cd LocalAudio-Server &&
sudo bash install.sh
```

按提示输入 **SQ 地址、端口、用户名和密码**。同机默认使用 `127.0.0.1` 和 `10011`。请通过本机、受保护的内网或安全隧道访问原始 SQ。公网保留 TS 语音端口、`21113 TCP/UDP` 和中继端口段（默认 `49160–49200 UDP`）。自动授权无需 HTTPS 证书。

### 从旧版升级

先备份原部署目录。解压后，**将上面最后一条命令替换为** `sudo bash install.sh /原部署目录`，以便读取原静态账号和密钥。旧客户端仍使用原有固定账号。全新安装无法恢复已经丢失的旧密码。

- [SQ 权限、地址检测、升级与撤销](offline/README.md)
- [使用 Compose 从源码部署 SQ 服务](ENROLL.md)
- [经典版部署指南](docs/DEPLOYMENT.md)（双栈、IPv6-only 和可选 TURN TLS）

## 文档

| 文档 | 内容 |
| --- | --- |
| [Linux 部署](docs/DEPLOYMENT.md) | 离线镜像、源码构建、IPv6、TLS、更新与备份 |
| [常见问题](docs/TROUBLESHOOTING.md) | 486、401、端口、IPv6 和连接问题 |
| [安全机制与验证](docs/AUDIT.md) | 鉴权、网络策略与测试范围 |
| [安全说明](SECURITY.md) | 权限边界与漏洞反馈 |
| [更新记录](CHANGELOG.md) | 版本变化 |

## 开发

```sh
python3 tools/check_publish.py &&
python3 -m unittest discover -s tests -p 'test_*.py' -v &&
docker build -t localaudio-ningq:test ./server &&
LOCAL_AUDIO_TEST_IMAGE=localaudio-ningq:test python3 tools/run_container_checks.py
```

CI 包含配置测试、真实容器鉴权和媒体中继测试，以及最终镜像依赖扫描。容器测试覆盖本地协议路径；云防火墙、运营商网络和客户端公网连接需要在实际部署后验证。

项目源码使用 [MIT 许可证](LICENSE)，创作者图片不包含在代码许可证内。coturn 与 Debian 组件见[第三方声明](server/THIRD_PARTY_NOTICES.txt)。

## 爱发电

<img src="docs/assets/creator-card.jpg" width="320" alt="宁清的爱发电">
