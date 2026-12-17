# LocalAudio Server 2.1.1-preview.1

这是 Linux **amd64** 预览版，不是稳定版。它提供 LocalAudio 屏幕共享所需的 TURN 中继，不包含 TeamSpeak 客户端插件。

- 部署时等待可核验的 STUN 健康响应；双栈模式检查两个地址族。
- 对齐 Compose 暴露端口、coturn 监听配置和工作线程上限。
- IPv6 项目网络需要重建时，先做隔离预检；失败不停止正在运行的实例。
- 未调整默认带宽上限。观察到的分配容量并不等于观看人数。

下载 `LocalAudio-Server.zip` 和 `SHA256SUMS.txt`，校验后解压到新的 `LocalAudio-Server-2.1.1-preview.1` 目录。ZIP 内含 `localaudio-ningq:2.1.1-preview.1` 镜像及部署文件；自动生成的 GitHub Source code 不含镜像。

本次用固定源码离线重编 coturn 4.18.0，沿用 v2.1.0 已校验镜像中的 Debian 运行时依赖，替换程序与预览脚本，并对输出镜像重新验证。这不是把旧镜像原样改名，也不声称运行依赖做了新的漏洞扫描或全部更新。

预览的 Compose 项目名为 `localaudio-ningq-preview`。不要覆盖稳定版目录；同机测试必须改用未占用的入口和中继端口。真实公网、客户端原生 Windows 和中继故障期间已有会话的自动恢复不在离线验证范围内。

[预览部署指南](https://github.com/NingQ197/LocalAudio-NingQ/blob/v2.1.1-preview.1/docs/DEPLOYMENT.md)
