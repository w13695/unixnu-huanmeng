# 小米平板 6S Pro（sheng）macOS 27.3 指纹系统深度集成设计方案

状态：初版设计稿（待后续独立立项实施与细节评审）
日期：2026-12-15
适用平台：`sheng`（SM8550 / FPC1020 + 高通 QSEE `fpcsheng.mbn` + `keymint.mbn`），macOS 27.3（`macos-27.3-26C5035r`）

---

## 1. 目标与范围（已对齐用户需求）

在充分尊重 Apple SEP 硬件边界的前提下，将平板侧边指纹从“独立工具 App + 终端 sudo”升级为更贴近 macOS 原生体验的系统级集成：

1. **移除终端 `sudo` 指纹认证**：
   - 不再通过 PAM（`/etc/pam.d/sudo_local` + `pam_sheng_fp.so`）介入终端 `sudo`；
   - 移除构建/打包产物中的 `pam_sheng_fp.so`、启动引导脚本里对 `sudo_local` 的写入逻辑，以及界面上的 sudo 指纹开关；保留对旧环境历史 `# BEGIN sheng fingerprint` 注释块的清理逻辑。
2. **指纹录入与管理迁入「系统设置」**：
   - 提供标准 `/Library/PreferencePanes/<TBD>.prefPane` 面板，直接出现在 macOS「系统设置」左侧栏底部；
   - **侧边栏显示名称待优化（TBD）**：例如在“指纹与解锁 / 侧边指纹 / 触控指纹”等候选名中结合 macOS 27.3 中文设置风格最终定名（避免与系统只读 SSV 内的“触控 ID 与密码”产生歧义或命名冲突）；
   - 面板内覆盖全部管理能力：已录指纹列表、流式进度录入、重命名、删除，以及锁屏指纹解锁 / 系统管理员弹窗指纹两个总开关。
3. **优化锁屏（Screensaver）指纹解锁体验**：
   - 将当前纯无头的 `FingerprintAuthorization.c`（回落至 `SecurityAgent` 纯黑密码弹窗）升级为带自定义视图的 **`SFAuthorizationPluginView`**；
   - 锁屏界面呈现模糊桌面壁纸、大时钟、用户名/头像、实时侧边指纹触控反馈动效（等待按压 / 采样中 / 识别失败重试 / 通过）以及标准密码输入框兜底；
   - 保持 `k-of-n=1` 安全策略与失败闭环（指纹不可用或超时无缝退回密码），通过官方公开 `AuthorizationPlugin` 接口实现，不修改或注入闭源 `loginwindow`。
4. **新增系统管理员权限弹窗指纹授权**：
   - 面向修改系统设置、软件安装等触发的 `system.privilege.admin`（及后续按需评估的同类 admin 授权右值），接入基于 `AuthorizationPlugin` 的指纹授权机制；
   - 保留原管理员密码验证作为并列/回退分支，确保安全降级。
5. **与低功耗电源管理联动（已实机验证基础能力）**：
   - 配合内核 `kern.unixnu_fp_power=1`（`ldob9` 3.3 V 按需通断电，已在 `cd88cg15-acd-12g` 实机验证通过），确保非认证空闲期传感器零待机供电；
   - 所有授权插件与设置面板遵循“仅在活跃识别/录入窗口持有 `org.unixnu.fingerprint` 控制句柄，结束后立即释放”的生命周期约束。

---

## 2. 硬件与系统硬边界（明确不承诺项）

受限于高通 SM8550 无 Apple SEP（Secure Enclave）芯片及 macOS SSV（Signed System Volume）封印机制，以下能力不纳入本方案：

- **不替换/注入原生「触控 ID 与密码」系统扩展**：`/System/Library/ExtensionKit/Extensions/` 属 Apple 签名只读系统卷且强绑定 `AppleMesa` / `biometrickitd` / SEP；
- **不支持 Apple Pay、App Store、Safari 密码自动填充、第三方 App 原生 `LAContext` (`LocalAuthentication`) Touch ID 弹窗**；
- **不支持首次开机登录、FileVault 解密及登录钥匙串自动解封**（高通 TA 无法派发 macOS 密码派生钥匙串解封密钥，首次开机登录仍需输入密码）；
- **原生 `use-login-window-ui` 壁纸锁屏与锁屏指纹二选一**：开启锁屏指纹后由自定义 `SFAuthorizationPluginView` 接管锁屏界面，关闭开关即立即恢复系统原厂 `["use-login-window-ui"]` 规则。

---

## 3. 架构设计草案

### 3.1 分层组件

```
┌──────────────────────────────────────────────────────────────────────┐
│ System Settings.app                                                  │
│   └─ /Library/PreferencePanes/<TBD>.prefPane  (UI: 录入/管理/开关)     │
├──────────────────────────────────────────────────────────────────────┤
│ SecurityAgent / authorizationhost                                    │
│   ├─ ShengFingerprintAuth.bundle (SFAuthorizationPluginView)         │
│   │    ├─ mechanism "unlock"  -> system.login.screensaver (美化锁屏)  │
│   │    └─ mechanism "admin"   -> system.privilege.admin   (管理员框)  │
├──────────────────────────────────────────────────────────────────────┤
│ Root Privileged Service (launchd: org.unixnu.sheng-fingerprint)      │
│   ├─ sheng-fp-manager (--daemon, Unix Socket + peer UID + flock)     │
│   ├─ sheng-fp-login-policy (安全读写 authorizationdb + 备份/还原)     │
│   └─ sheng-fp-cli (受保护 root CLI，按需打开/关闭 PF_SYSTEM 句柄)     │
├──────────────────────────────────────────────────────────────────────┤
│ XNU Kernel (UniXNU-sheng/package/FingerprintProbe.cpp)               │
│   └─ org.unixnu.fingerprint + ldob9 按需供电 (kern.unixnu_fp_power)   │
└──────────────────────────────────────────────────────────────────────┘
```

### 3.2 各模块关键改动点

1. **移除 `sudo` PAM 链路**
   - 清理 `UniXNU-sheng/scripts/fp/pam_sheng_fp.c`、`build-fingerprint-app.py` 与 `bootstrap.sh` 中的 PAM 编译、签名、CDHash 及 `/etc/pam.d/sudo_local` 注入逻辑；
   - 启动引导时若检测到旧版 `# BEGIN sheng fingerprint ... # END sheng fingerprint` 块，自动安全摘除，不触碰用户其他 PAM 配置。
2. **System Settings `.prefPane` 面板**
   - 继承现有 `XiaomiFingerprint.swift` 与 `FingerprintIPC.swift` 的 Unix Socket 协议（保留 peer UID 校验、root `owner_uid` 校验、无 shell 命令拼接、进度流式回传与 30 s 活跃超时机制）；
   - `Info.plist` 采用待定侧边栏显示名（`NSPrefPaneIconLabel` / `CFBundleDisplayName` 留作 TBD 项，收口前与用户确认）；
   - 新增两个安全策略动作（由 root `sheng-fp-manager` 串行调用 `sheng-fp-login-policy`）：
     - `screensaver-enable` / `screensaver-disable`
     - `admin-enable` / `admin-disable`
   - 明确评估是否退役 `/Applications/Xiaomi Fingerprint.app`（或仅保留轻入口跳转至系统设置面板）。
3. **锁屏美化视图（`SFAuthorizationPluginView`）**
   - 在 `SecurityAgent` 机制中实现 `SFAuthorizationPluginView` 子类：
     - 展示当前桌面壁纸（或安全模糊兜底背景）、实时时间/日期、当前登录用户名；
     - 后台线程通过受保护 `sheng-fp-cli identify`（或带取消通道的 helper IPC）监听侧边指纹，将“请轻触侧边指纹 / 识别中 / 未匹配请重试 / 已解锁”实时反馈到 UI；
     - 用户开始输入密码或点击取消时立即中止指纹等待进程并释放内核控制句柄（确保 `ldob9` 立即断电），无缝走密码提交；
     - 保留严格安全门槛：仅限 `IOConsoleLocked == true`、控制台属主等于 `owner_uid`、已录入 `db.bin` 且未触发 `lockscreen_disabled` 逃生开关。
4. **管理员权限弹窗授权（`system.privilege.admin`）**
   - `sheng-fp-login-policy` 新增 `--enable-admin` / `--disable-admin`：
     - 备份原 `system.privilege.admin` 规则至 `/var/db/sheng-fp/admin-original.plist`（root `0600`）；
     - 写入 `k-of-n = 1` 组合规则：分支 1 为 `ShengFingerprintAuth:admin,privileged`，分支 2 为原 `admin` 密码规则（仅限控制台属主本人在当前解锁图形会话中触发，防止远程 SSH 或非属主越权）；
     - 关闭开关或恢复出厂时按备份原子还原，若备份缺失则回退 macOS 标准 `system.privilege.admin` 规则；
     - 提供 `/var/db/sheng-fp/admin_disabled` 紧急逃生文件，立即短路回密码验证。
5. **打包与信任缓存（Trust Cache）**
   - 更新 `UniXNU-sheng/scripts/build-fingerprint-app.py` 及 `UniXNU` 侧 runtime 打包脚本，将 `.prefPane` 内 Mach-O 与新版 `ShengFingerprintAuth.bundle` 纳入签名与 owner trustcache CDHash 清单，并移除已删除的 `pam_sheng_fp.so` 条目。

---

## 4. 待确认事项（进入实施前）

1. **系统设置侧边栏名称（TBD）**：待确定中英文显示名与图标样式（候选如「指纹解锁」「侧边指纹」「指纹与安全」）。
2. **独立 App 去留**：迁入「系统设置」后，是否完全移除 `/Applications/Xiaomi Fingerprint.app`，还是保留一个指向设置面板的快捷入口？
3. **管理员弹窗覆盖范围**：首期只接 `system.privilege.admin`，还是同时覆盖系统设置偏好解锁常用的 `system.preferences`（可分期验证，避免影响系统关键弹窗）。
4. **`kern.unixnu_fp_power` 默认值**：待深睡唤醒后冷通电复验通过后，评估是否将 `fp-idle-power=1` 纳入默认启动配置。

---

## 5. 建议实施与验证顺序（T2）

1. **阶段 1**：清理 `sudo` PAM 链路 + 主机策略/生命周期单元测试（`check-fingerprint-*.py`）。
2. **阶段 2**：构建 System Settings `.prefPane`（录入/重命名/删除 + 锁屏/管理员开关）并验证在 macOS 27.3「系统设置」中正常加载与 IPC 鉴权。
3. **阶段 3**：实现 `SFAuthorizationPluginView` 锁屏美化视图 + 紧急逃生还原验证（断电/取消/密码兜底/合盖唤醒）。
4. **阶段 4**：接入 `system.privilege.admin` 授权机制并在真机验证常见管理员弹窗、非属主拒绝与一键还原。
