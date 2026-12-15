# Mac USB Link · Mac 上网

用一根 USB 数据线，让 Android 手机借用 Mac 的网络。手机可以关闭 Wi-Fi 和移动数据，无需 root，也无需打开 macOS 的「互联网共享」。

**首次使用只下载一个文件 `MacUSBLink-setup.sh`。** 它包含手机 APK 和 Mac 助手，免 DMG。助手负责从 Mac 发出网络请求，单装 APK 无法完成转发。当前版本仅支持 macOS 和 Android。

## 第一次连接

1. 在一台已联网的 Mac 上，从 [Releases](https://github.com/XiaoYiWeio/mac-usb-link/releases/latest) 下载 `MacUSBLink-setup.sh` 到「下载」文件夹。运行前可对照同页的 `SHA256SUMS` 核对文件。
2. 在 Android 10 或更高版本的手机上切换到主用户，开启「开发者选项 → USB 调试」。仅连接这一台手机，解锁并在手机上允许这台可信 Mac 调试。
3. 打开 Mac 的「终端」，运行下面一行。使用当前桌面用户，无需 sudo。

   ```bash
   bash "$HOME/Downloads/MacUSBLink-setup.sh"
   ```

4. 按提示检查依赖。看到安装应用与配置助手的提示后，输入 `y` 并回车。如手机还有安装提示，在手机上确认。
5. 打开手机上的「Mac 上网」，点「连接 Mac」，阅读并允许 Android 的 VPN 请求。点「测试网络」检查 HTTPS 连接。

想确认流量从哪儿出去，可以暂时关闭手机的 Wi-Fi 和移动数据，再用浏览器打开一个新网页。测试完成后可恢复原设置。

日常让 Mac 保持唤醒、登录和联网。打开「插线自动连接」后，再次插线会尝试自动连接。拔线或点「断开」会结束当前连接，手机可能恢复使用移动数据。关闭自动连接只影响后续接入。

## Mac 需要什么

| 工具 | 用途 |
| --- | --- |
| [Android Platform-Tools](https://developer.android.com/tools/adb) 中的 ADB | 识别 USB 设备、安装 APK 和建立 USB 通道 |
| Python 3.9 或更高版本 | 安装程序和登录后监听 USB 的助手 |
| Java 17 或更高版本 | 配对手机接入时运行网络转发进程 |

安装脚本优先使用已有工具。Mac 已装 [Homebrew](https://brew.sh/) 时，脚本会逐项询问是否安装缺少的依赖。没有 Homebrew 时可自行安装相应工具，确保在终端能找到 `adb`、`python3`，并配置 `JAVA_HOME` 或安装受支持的 JDK。首次安装依赖需要联网和额外磁盘空间。

脚本本身约 106 KiB，不包含这些工具。拔线后 Java 转发进程退出，Python 助手与 ADB 仍留在后台等待下次连接。无需一直打开终端。

## 检查、更新和卸载

只检查环境、手机授权和应用安装状态，可执行以下命令。检查会调用 ADB，可能启动本机 ADB 服务，不会安装应用、写入配对信息或更改登录项。

```bash
bash "$HOME/Downloads/MacUSBLink-setup.sh" --check
```

更新时在同一台手机接入的情况下重跑新版安装脚本。若手机厂商限制 USB 安装，可从同一发行版下载 `MacLink.apk`，在手机上手动安装，然后仅配置 Mac 助手。

```bash
bash "$HOME/Downloads/MacUSBLink-setup.sh" --no-apk
```

每个 Mac 用户一次配对一台手机。换手机前，或不想保留后台助手时，运行以下命令并确认。若已删除安装脚本，可重新下载。

```bash
bash "$HOME/Downloads/MacUSBLink-setup.sh" --uninstall
```

卸载会停止助手、移除登录项和配对记录，保留手机应用及共用依赖。手机上的「Mac 上网」可从系统设置卸载。若不再调试，可在开发者选项撤销 USB 调试授权并关闭调试。

## 常见问题

- **手机需打开 USB 调试**　在手机的「开发者选项」中开启「USB 调试」，使用支持数据传输的 USB 线连接 Mac。首次配对时只接这一台手机，解锁后在手机上允许这台 Mac 调试。
- **提示应用安装失败**　检查手机上的安装确认。自行构建的 APK 与发行版使用不同签名，无法互相覆盖。卸载旧应用会清除应用设置。Mac 助手安装失败时会尝试恢复之前的助手文件，已完成的手机应用安装会保留。
- **连上了却打不开网页**　确认 Mac 能直接联网且有 IPv4 DNS，手机没有其他 VPN 占用。Mac 浏览器或系统的 HTTP 代理设置不会自动复制给手机。网络检测仅代表到检测站的访问情况，可再用手机浏览器验证。
- **不能自动重连**　检查 Mac 登录项是否允许后台运行、手机的「插线自动连接」是否已打开，以及系统是否限制了应用后台启动。可手动打开应用，重新拔插后点「连接 Mac」。
- **支持哪些网络**　转发 IPv4 的 TCP 和 UDP。暂不支持 IPv6、ICMP（包括 ping），限制访问回环、常见私网和链路本地地址。部分应用会强制检查真实 Wi-Fi 或移动网络。Android 同一用户的其他 VPN 会与本应用冲突。

## 数据和权限

- 只在允许共享的网络和自己的可信设备上使用。USB 调试赋予电脑较高权限，请核对授权提示。遵守所在组织的网络和设备管理规定。
- 手机上的 Android VPN 接口将流量经 USB 交给 Mac。Mac 通过本地 Unix 套接字接收流量，用新连接生成的随机令牌校验接入。项目没有自建云端 VPN 服务，也不在局域网开放转发端口。
- **日常联网**　Mac 使用当前网络的 IPv4 DNS 解析域名。USB 转发无需 MIUI，也不依赖小米的检测服务。
- **可选的网络检测**　只有点「测试网络」时，应用才会向小米的 `https://connect.rom.miui.com/generate_204` 发送 HTTPS 检测请求。收到 HTTP 204 就表示能访问该站点。检测站可看到此次请求的出口 IP。跳过检测不影响上网。
- Mac 在 `~/Library/Application Support/Mac USB Link/` 下保存助手文件和配对手机序列号，在 `~/Library/LaunchAgents/local.usb.maclink.plist` 注册当前用户的登录项。请勿在公开反馈中泄露设备序列号、令牌或完整 ADB 输出。

## 从源码构建

需要 macOS、Python 3.9+、JDK 17+、Android SDK Platform 35 和 Build Tools 35.0.0。请把 `JAVA_HOME` 指向 JDK。默认 Android SDK 路径为 `$HOME/Library/Android/sdk`，可用 `ANDROID_SDK_ROOT` 指定。

```bash
export PATH="$JAVA_HOME/bin:$PATH"
./scripts/build-host.sh
./scripts/build-android.sh
python3 scripts/package.py
python3 -m unittest discover -s tests -v
```

第一次构建会下载并校验 Gnirehtet v2.5.1 源码。Android 构建脚本首次运行时在项目外的 `~/Library/Application Support/Mac USB Link/signing/` 下创建本地签名文件。可通过 `MACLINK_SIGNING_DIR` 指定独立目录。请妥善保管密钥和密码，切勿提交或分发。

`dist/` 下生成安装脚本、独立 APK 和 SHA-256 校验文件。测试使用临时目录、模拟 USB 事件和实际 Java 转发进程，无需连接手机。真机仍需单独验证 USB 授权、VPN 弹窗和联网。

## 许可和致谢

本项目使用 [Apache License 2.0](LICENSE)。Mac 端基于 [Genymobile 的 Gnirehtet v2.5.1](https://github.com/Genymobile/gnirehtet/tree/v2.5.1) 的 Java 转发代码构建，变更见 [NOTICE](NOTICE) 和 [构建脚本](scripts/prepare-relay.py)。上游项目已停止积极维护。本项目独立开发，与设备厂商和上游项目无隶属关系。
