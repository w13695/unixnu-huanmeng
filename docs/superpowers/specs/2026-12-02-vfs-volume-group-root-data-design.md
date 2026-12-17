# 设计文档：macOS 27.3 独立 APFS 容器下的 VFS 系统/数据卷组根治方案（方向 B）

日期：2026-12-02（实机勘误与方案 B 实施落地：2026-12-17）
状态：**方案 B 已实现主机侧补丁与单测（默认 `owner-vg-vfs=0`，待单变量 RAM 启动上机验收）**——App Store 已装识别此前先以方向 A（`appstoreagent` 8 字节 `text_fixups`）快速止血，本文为内核 VFS 层根治“System 与 Data 分属独立 APFS 容器、未形成原生 VFS 卷组”的完整架构设计与验收规范。
关联记录：[`HANDOFF.md`](../../../HANDOFF.md)（第 16 条）、[`2026-11-26-complete-system-disk-design-draft.md`](2026-11-26-complete-system-disk-design-draft.md)

---

## 0. 2026-12-17 实机核实勘误（修正下文 4 处初始设计假设）

在落地 [`macos-owner-volume-group-vfs.patch`](../../../UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-owner-volume-group-vfs.patch) 前，经真机 Apple Silicon macOS 与在线平板逐字段实测，发现下文 §4.1–§4.3 初始草稿中有 **4 处关键细节**须按实测结果修正（实际补丁与单测均以此处勘误为准）：

1. **`sys_base`（`Macintosh HD`）在磁盘上原生已带 `0x0FFFFFFF` 前缀，实际与 `data_mp` 撞号的是上层 `sys_top`（`SystemCryptex`）**：
   - 平板实测 `Macintosh HD`（`sys_base`）非根 inode 原生即为 `0x0fffffff...`（如 `/System/Applications` = `0x0fffffff00000019`、`/usr/bin/true` = `0x0fffffff000b512c`，采样 1,351 条全部如此），而上层 `sys_top`（`SystemCryptex`）原始 inode 为 `0x10..`。
   - 因此实际编码规则调整为（取代 §4.1 原始分配）：
     - `sys_base` 非根：原生 `0x0FFFFFFF...`（除 `0x0FFFFFFF00000002` 外）**原样保留**，反查直接 `VFS_VGET(sys_base, objid)`；罕见低 32 位条目兜底映射到 `0x0FFFFFFD00000000ULL | low`；
     - `sys_top` 非根：映射到 `0x0FFFFFFE00000000ULL | low`；
     - `data_mp` 根（`2`）：映射到 `0x0FFFFFFF00000002ULL`；`data_mp` 非根原样保留；`/` 根保持 `2`。
   - 由此 `getdirentries64` 仅需对 `sys_top` 做内核态缓冲重写（且限幅 64 KiB 防大缓冲 OOM），`sys_base` 与 `data_mp` 均零开销直通（与真机 Apple Silicon macOS 实测 `__getdirentries64("/System/Volumes/Data")` 保留 `.`/`..` = `2` 一致）。
2. **`VFMLINKTARGET` 父 ID 由 XNU `vattr_get_alt_data()` 自动覆盖，编码函数保持无状态 100% 幂等**：
   - XNU `bsd/vfs/vfs_attrlist.c` 的 `vattr_get_alt_data()` 已内置 `VFMLINKTARGET` 父 ID 覆盖逻辑，触发条件恰好是 `lva.va_fsid == (uint32_t)vp->v_mount->mnt_vfsstat.f_fsid.val[0]`。统一 `vnode_getattr` 的 `va_fsid = data_fsid` 后，所有顶层 firmlink（如 `/Applications` → `parentid = 2`）与嵌套 firmlink（如 `/System/Library/Caches` → `parentid = /System/Library 编码 ID`）自动生效，无需在 `encode_ino` 中引入 `is_parent` 特判。
3. **非 firmlink 的 Data 顶层目录 `parentid` 应为 `0x0FFFFFFF00000002`（Data 根），而非 `2`**：
   - 真机 Apple Silicon macOS 实测 `/System/Volumes/Data/System` 与 `/System/Volumes/Data/usr`（本身不是 firmlink，仅其子目录为 firmlink）的 `parentid` 为 `0x0FFFFFFF00000002`（Data 根），而非 `2`；去掉 §4.1 的 `is_parent` 特判后，`native_vg_encode_ino(DATA, 2) == 0x0FFFFFFF00000002ULL` 精确匹配真机行为。
4. **`ATTR_CMN_DEVID/FSID` 与 `ATTR_CMNEXT_REALDEVID/REALFSID` 分离 + `vn_stat_noauth` 协同**：
   - 真机实测 System 卷对象的 `st_dev` / `ATTR_CMN_DEVID` / `ATTR_CMN_FSID` 为 **Data 卷 `fsid`**，而 `ATTR_CMNEXT_REALDEVID` / `ATTR_CMNEXT_REALFSID` / `getattrlist(..., FSOPT_RETURN_REALDEV)` / `getvolattrlist` / `statfs("/")` / `proc_pidfdinfo.vi_fsid` 保持 **System 真实 `fsid`**。
   - 必须同步调整 `bsd/vfs/vfs_attrlist.c`（`attr_pack_common` 中未带 `FSOPT_RETURN_REALDEV` 时优先打包 `data_fsid`，不被 `union_top` 盖回 `sys_top`）与 `bsd/vfs/vfs_vnops.c`（`vn_stat_noauth` 在 VFS 卷组激活时跳过 `macos-union-one-volume.patch` 把 `sys_base` `st_dev` 改回 `sys_top` 的逻辑）。
   - 此外，为严格满足 `kernel.macho` `__DATA` 余量预算，实现采用单一 `kalloc_data()` 上下文指针（仅占 **8 B `__DATA,__bss`**）与单一合并只读 sysctl `vfs.owner_vg_vfs`（返回 `"<active> vget=<n> dirent=<n> anom=<n>"`），配套在线验收脚本 [`scripts/verify-vg-vfs-live.py`](../../../scripts/verify-vg-vfs-live.py) 与主机 ASan/UBSan 单测 [`UniXNU/tests/macos/test_owner_volume_group_vfs.py`](../../../UniXNU/tests/macos/test_owner_volume_group_vfs.py)。

---

## 1. 背景与问题定义

### 1.1 当前架构缺口

在小米平板 6S Pro（`sheng`）的 UniXNU macOS 27.3（`26C5035r`）布局中，根文件系统实际由 **三个独立 APFS 容器** 拼接而成：

1. **下层只读 `OS` 卷**（`MNT_ROOTFS | MNT_RDONLY`，UFS `vroot` 逐块校验，原始 IPSW 镜像不动）；
2. **上层只读 `SystemOS` 卷**（`MNT_UNION | MNT_RDONLY` 叠加在 `/` 上，经 `macos-union-one-volume.patch` 与下层 `OS` 合并对外呈现为单一根卷 `dev`）；
3. **可写 `Data` 卷**（挂载在 `/System/Volumes/Data`，位于独立 APFS 容器 `NativeRamBlock` + `SHNGDATA` 持久区，经 `macos-owner-data-firmlinks.patch` 手动挂接 `/usr/share/firmlinks`）。

现有补丁 `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-owner-volume-group.patch`（提交 `e99fd55`，见 `UniXNU/tests/macos/test_macos27_system_integration.py`）仅在 **IORegistry** 伪装了 APFS Volume Group 属性（`VolGroupUUID`、`RoleValue=1/64`、双向 `gIOServicePlane` 容器子项链接），并在 `statfs`/`getfsstat`/`getattrlist` 上把 `/` 的容量转报为 Data 容量，但 **刻意未开启 VFS 卷组语义**：

- 未对 Data 卷设置 `MNT_DONTBROWSE` 与 `vfs_setmntsystemdata(data_mount)`（即 `MNTK_SYSTEMDATA` → `statfs.f_flags_ext |= MNT_EXT_ROOT_DATA_VOL`）；
- 未对 System/Data 卷上报 `VOL_CAP_FMT_VOL_GROUPS`；
- 未统一 System 与 Data vnode 的 `st_dev`/`va_fsid`，未隔离两者的 inode 命名空间，也未跨卷路由 `VFS_VGET` / `fsgetpath` / `volfs`。

### 1.2 为何在 `cd19` 被紧急回退

`cd19`（`e00598f` / `e77c6b9`）曾尝试直接开启 `MNT_DONTBROWSE`、`vfs_setmntsystemdata()` 与 `VOL_CAP_FMT_VOL_GROUPS`，上机后 3 分钟内导致 **Finder 崩溃 5 次、Terminal 崩溃 2 次、`osascript` 无法加载脚本组件**，`e99fd55` 随即将其回退。根因是：

- 当 VFS 宣告 `MNT_EXT_ROOT_DATA_VOL` + `VOL_CAP_FMT_VOL_GROUPS` 后，`coreservicesd` 中的 CarbonCore `FileIDMap`（以及 `FileIDTree`）会把 `/` 与 `/System/Volumes/Data` **合并到同一个文件 ID 命名空间**；
- 两个独立 APFS 容器的 inode 均从 `2` 开始独立自增，导致大量低位 inode 号冲突（两卷根均为 `2`，普通目录/文件大量重合），且 `st_dev`/`fsgetpath` 不一致，最终导致 `FileIDMap` 树损坏、`coreservicesd` 在零引用条目上死循环并拖垮依赖 CarbonCore 的桌面应用。

### 1.3 未开启 VFS 卷组的已知用户态副作用

1. **App Store 已装识别与更新列表失效（Issue #16，已实机确证）**：
   - LaunchServices 将 `/` 与 `/System/Volumes/Data` 视作两个独立卷；
   - `appstoreagent` 的 `MacLaunchServicesCatalog` 仅枚举 `[LSApplicationRecord enumeratorOnVolumeAtURL:@"/" options:0x10]` + 外置 `installableVolumes`（空），结果 `vol="/"` 返回 `0` 个 Mac App Store 应用（全部装在 `/System/Volumes/Data/Applications/`），导致所有 App Store 软件安装完成后按钮立刻回落为“下载 / 重新下载”而非“打开”，且“更新”页不可见已装 MAS 应用。
2. **其他依赖 `MNT_EXT_ROOT_DATA_VOL` / `VOL_CAP_FMT_VOL_GROUPS` 的子系统潜在偏差**：
   - `NSURLVolumeIsRootFileSystemKey` / `FileIDTreeGetVRefNumForDevice` 对 `/Applications`、`/Users` 下路径的归属判断；
   - 携带 `P_VFS_IOPOLICY_STATFS_NO_DATA_VOLUME` 的进程在 `statfs64`/`fstatfs64` 中无法将 `/System/Volumes/Data` 折叠回 `/`（见 XNU `bsd/vfs/vfs_syscalls.c:3888, 3945`）；
   - Finder / DiskArbitration 侧边栏与桌面仍可见 `/System/Volumes/Data`（因无 `MNT_DONTBROWSE`）；
   - Spotlight、Time Machine 本地快照、`NSFileManager` 跨 firmlink 同卷判定（`st_dev` 不同导致上层误判跨卷、`rename`/原子替换回退复制）。

---

## 2. 真机 Apple Silicon macOS 的 VFS 卷组契约（实测基线）

在真机 Apple Silicon macOS（`27.2.1` `26B131`）上通过 `lstat`、`statfs`、`getattrlist`、`readdir` 与 `fsgetpath` 实测，苹果 `apfs.kext` + XNU 对 System/Data APFS Volume Group 维护了以下 **5 条精确契约**：

### 2.1 `stat` / `statfs` / `getattrlist` 实测对照

| 路径 | `lstat.st_dev` | `getattrlist(FSID)` | `fileid` / `objid` / `st_ino` | `parentid` | `statfs.f_fsid` | `statfs.f_mntonname` | `f_flags_ext` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `/` | `0x0100000e` | `(0x100000e, 26)` | `0x0000000000000002` | `0x0000000000000002` | `(0x1000013, 26)` | `/` | `0x0` |
| `/System` | `0x0100000e` | `(0x100000e, 26)` | `0x0fffffff00000017` | `0x0000000000000002` | `(0x1000013, 26)` | `/` | `0x0` |
| `/System/Applications` | `0x0100000e` | `(0x100000e, 26)` | `0x0fffffff00000019` | `0x0fffffff00000017` | `(0x1000013, 26)` | `/` | `0x0` |
| `/usr/bin/true` | `0x0100000e` | `(0x100000e, 26)` | `0x0fffffff000b32ba` | `0x0fffffff000b2d1b` | `(0x1000013, 26)` | `/` | `0x0` |
| `/System/Volumes/Data` | `0x0100000e` | `(0x100000e, 26)` | `0x0fffffff00000002` | `0x0fffffff00000002` | `(0x100000e, 26)` | `/System/Volumes/Data` | `0x1` (`MNT_EXT_ROOT_DATA_VOL`) |
| `/Applications` | `0x0100000e` | `(0x100000e, 26)` | `0x0000000002192487` | `0x0000000000000002` | `(0x100000e, 26)` | `/System/Volumes/Data` | `0x1` |
| `/Users`（与 `/System/Volumes/Data/Users`） | `0x0100000e` | `(0x100000e, 26)` | `0x0000000000004838` | `0x0000000000000002` | `(0x100000e, 26)` | `/System/Volumes/Data` | `0x1` |

### 2.2 `fsgetpath` 与 `readdir` 实测规律

1. **统一设备号（`st_dev` / `ATTR_CMN_FSID`）**：System 与 Data 两卷上**所有 vnode** 的 `stat.st_dev` 和 `getattrlist(ATTR_CMN_FSID)` 全部统一为 **Data 卷的 `fsid`**（上表 `0x0100000e`），而 `statfs("/")` 保留 System 自身 `f_fsid`（`0x1000013`），`statfs("/System/Volumes/Data")` 保留 Data `f_fsid`（`0x100000e`）并置 `MNT_DONTBROWSE` 与 `MNT_EXT_ROOT_DATA_VOL`。
2. **高 28 位 60-bit 命名空间隔离（前缀 `0x0fffffff00000000ULL`）**：
   - System 根 `/` 保持 `ino = 2`（`fsRtDirID`），`parentid = 2`；
   - System 非根条目全部加前缀 `0x0fffffff00000000ULL | raw_ino`（高位 4 bit 为 `0`，确保有符号 `int64_t` 恒为正）；其 `parentid` 若原为 `2` 则保持 `2`，否则同样加前缀；
   - Data 根 `/System/Volumes/Data` 映射为 `0x0fffffff00000002ULL`（`parentid` 亦为 `0x0fffffff00000002ULL`），避免与 `/` 的 `ino = 2` 冲突；
   - Data 非根条目（`/Applications`、`/Users`、`/private` 等）**完全保留原始 APFS inode 号不动**；其中直接挂在 Data 根下的顶层 firmlink 目标，`parentid` 报告为 `2`（无缝挂接在 `/` 下）。
3. **跨卷 `fsgetpath` / `VFS_VGET` / `volfs` 双向路由**：
   - `fsgetpath(root_fsid 或 data_fsid, 0x2)` → `/`（这正是 XNU `vfs_syscalls.c:4297` 与 `vfs_lookup.c:2536` 在检测到 `VOL_CAP_FMT_VOL_GROUPS` 时对 `ino == 2` 改调 `VFS_VGET(mp, 2)` 而非 `VFS_ROOT(mp)` 的原因）；
   - `fsgetpath(data_fsid, 0x0fffffff00000002)` → `/System/Volumes/Data`；
   - `fsgetpath(root_fsid 或 data_fsid, 0x0fffffff00000017)` → `/System`；
   - `fsgetpath(root_fsid 或 data_fsid, 0x4838)` → `/Users`。
4. **`readdir` `d_ino` 保持一致**：遍历 `/` 时，System 自身目录项（含 firmlink 源占位目录）的 `d_ino` 也带 `0x0fffffff` 前缀；遍历 `/System/Volumes/Data` 时，Data 子项的 `d_ino` 为原始低位 inode。

---

## 3. 候选方案对比

| 维度 | 方案 B1：VFS 层虚拟卷组 + 60-bit inode 前缀重映射（推荐） | 方案 B2：重建 Data 种子抬高 `apfs_next_obj_id` + 轻量 VFS 钩子 | 方案 B3：单 APFS 容器同时承载 System + Data（同原磁盘草稿方案 E） |
| --- | --- | --- | --- |
| **核心思路** | 在 XNU VFS 层完整复刻苹果 `0x0fffffff` 前缀规则（对 UniXNU 双层 union 可分配 `0x0fffffff` 给上层 `SystemOS`、`0x0ffffffe` 给下层 `OS`，Data 非根条目原样保留），统一 `va_fsid` 并双向路由 `VFS_VGET`/`fsgetpath`/`volfs` | 制作 Data 种子时把 APFS superblock `apfs_next_obj_id` 抬高到高段（如 `0x100000000`），企图让两卷物理 inode 不重叠 | 将只读 System 与可写 Data 合并进 UFS 上的同一个 APFS 容器 |
| **是否需要清空现有 210 GiB Data 卷** | **否（零清盘、无缝升级）** | **是**（无法原地重写已分配 inode，且换种子即废掉 `SHNGDATA` 持久区） | **是**（整盘重构） |
| **是否破坏 `vroot` 逐块校验与 IPSW 原样原则** | **否**（`OS`/`SystemOS` 镜像零修改） | **否** | **是**（容器写入必改 `nx_superblock`/omap，逐块校验失效） |
| **是否解决 `ino == 2` 根冲突与 `st_dev` / `VFS_VGET` 路由** | **是（一次性彻底解决）** | **否**（APFS 卷根硬编码 `ino = 2`，仍需 VFS 改写 `2`、`va_fsid` 与跨卷 `VFS_VGET`，复杂度几乎与 B1 持平） | 是（原生 `apfs.kext` 处理） |
| **是否同时消除 `OS` 与 `SystemOS` union 层间 inode 冲突** | **是**（双前缀 `0x0fffffff` / `0x0ffffffe`） | **否** | 是 |
| **可回退性** | **极高**（单 boot-arg 开关 `owner-vg-vfs=0/1`，出问题改参数即回退） | 低（磁盘不可逆） | 极低 |
| **预估工作量与风险** | 中高（XNU VFS 补丁约 400–600 行 + 主机单测；须穷尽所有暴露 `fileid`/`fsid` 的 syscall 路径，遗漏任意路径会导致 `FileIDMap` 异常） | 高且收益低于 B1 | 数周，上游几乎不接受（已在 `2026-11-26-complete-system-disk-design-draft.md` 明确否决） |

**结论**：方向 B 唯一值得推进的路线是 **方案 B1（VFS 层虚拟卷组 + 60-bit inode 前缀重映射）**。它不需要重装数据、不破坏只读镜像校验、与苹果真机语义逐字段对齐，且具备 boot-arg 级即时回退开关。

---

## 4. 方案 B1 详细架构设计

### 4.1 命名空间划分（适配 UniXNU 三卷拓扑）

UniXNU macOS 27.3 存在 3 个 APFS 挂载实例：`sys_top`（上层 `SystemOS` union 挂载）、`sys_base`（下层 `OS` `MNT_ROOTFS` 挂载）与 `data_mp`（`/System/Volumes/Data`）。定义编译期常量：

```c
#define NATIVE_VG_INO_SHIFT          32
#define NATIVE_VG_INO_MASK           0x00000000FFFFFFFFULL
#define NATIVE_VG_PREFIX_MASK        0xFFFFFFFF00000000ULL
#define NATIVE_VG_SYS_TOP_PREFIX     0x0FFFFFFF00000000ULL  /* 上层 SystemOS 非根条目 */
#define NATIVE_VG_SYS_BASE_PREFIX    0x0FFFFFFE00000000ULL  /* 下层 OS 非根条目 */
#define NATIVE_VG_DATA_ROOT_INO      0x0FFFFFFF00000002ULL  /* /System/Volumes/Data 根 */
```

映射函数 `native_vg_encode_ino(mount_t mp, uint64_t raw_ino, bool is_parent)`：

1. **安全上限守卫**：
   - `sys_top` / `sys_base` 均为只读 IPSW 卷，文件数 `< 10^6`，原始 `raw_ino` 严格 `< 2^32`（进核时断言/日志校验）；
   - `data_mp` 原始 APFS inode 自 `2` 起增，若未来出现 `(raw_ino & NATIVE_VG_PREFIX_MASK)` 命中 `0x0FFFFFFE00000000ULL` 或 `0x0FFFFFFF00000000ULL`（需约 $1.15 \times 10^{18}$ 次分配，现实不可达），记录告警并降级直通。
2. **`mp == sys_top`**：
   - `raw_ino == 2` → `2`（`/` 根）；
   - 否则 → `NATIVE_VG_SYS_TOP_PREFIX | (raw_ino & NATIVE_VG_INO_MASK)`。
3. **`mp == sys_base`**：
   - `raw_ino == 2` → `2`（`/` 根，与上层合体）；
   - 否则 → `NATIVE_VG_SYS_BASE_PREFIX | (raw_ino & NATIVE_VG_INO_MASK)`。
4. **`mp == data_mp`**：
   - `raw_ino == 2`：
     - 若 `!is_parent`（vnode 自身是 Data 根）→ `NATIVE_VG_DATA_ROOT_INO`（`0x0FFFFFFF00000002ULL`）；
     - 若 `is_parent` 且目标 vnode 本身是 Data 根 → `NATIVE_VG_DATA_ROOT_INO`；
     - 若 `is_parent` 且目标 vnode 是 Data 根的直接子目录（如 `/Applications`、`/Users`、`/Library`、`/private`）→ `2`（与真机 `getattrlist("/Users").parentid == 2` 一致！）；
   - `raw_ino != 2` → 原样返回 `raw_ino`。

> **注意**：`sys_top` 与 `sys_base` 若因同名目录在 union 中发生目录合并（例如 `/System` 在两层均存在），`readdir` 与 `lookup` 优先命中上层 `sys_top`，其稳定 ID 为 `0x0FFFFFFF...`；仅当下层独有文件被访问时落入 `0x0FFFFFFE...`，两层绝不撞号。

### 4.2 挂载标志与卷能力位

在 `native_owner_macos_data_prepare()` 完成 firmlink 挂接后（受 boot-arg `owner-vg-vfs=1` 门控，初期默认 `0` 灰度验证，验收通过后再改默认 `1`）：

1. 挂载 `/System/Volumes/Data` 时附带 `MNT_DONTBROWSE`；
2. 调用 `vfs_setmntsystemdata(data_mount)`，使 `vfs_get_statfs64` / `munge_statfs` / `sysctl_vfs_ctlbyfsid` 对 Data 自动上报 `f_flags_ext |= MNT_EXT_ROOT_DATA_VOL`（`bsd/vfs/vfs_subr.c:11426`），同时自动激活 `P_VFS_IOPOLICY_STATFS_NO_DATA_VOLUME` 折叠路径（`bsd/vfs/vfs_syscalls.c:3888, 3945`）；
3. 在 `getvolattrlist`（`bsd/vfs/vfs_attrlist.c:1135`）与 `vfs_getattr` 的 `f_capabilities` 填充路径中，对 `sys_top`、`sys_base` 与 `data_mp` 置位：
   - `capabilities[VOL_CAPABILITIES_FORMAT] |= VOL_CAP_FMT_VOL_GROUPS`
   - `valid[VOL_CAPABILITIES_FORMAT] |= VOL_CAP_FMT_VOL_GROUPS`
   - 同时保留 `VOL_CAP_FMT_2TB_FILESIZE`、`VOL_CAP_FMT_64BIT_OBJECT_IDS` 等原有位。

### 4.3 必须同步覆盖的全部 XNU VFS 出口（防遗漏清单）

任何一条把 `fileid`、`parentid`、`objid` 或 `fsid` 暴露给用户态、或按 `(fsid, objid)` 反查 vnode 的内核路径，若遗漏都将导致 `lstat` / `getattrlist` / `readdir` / `fsgetpath` 四者自相矛盾（这正是 `CarbonCore FileIDMap` 最敏感的不变量）。必须全量覆盖以下 7 类路径：

| # | XNU 位置 | 作用 | B1 改动要点 |
| --- | --- | --- | --- |
| 1 | `bsd/vfs/vfs_vnops.c`（`vn_stat_noauth`）与 `bsd/vfs/vfs_syscalls.c`（`stat`/`lstat`/`fstat`/`fstatat`） | `struct stat{,64}` 的 `st_dev`、`st_ino` | `st_dev` 统一为 `data_mp->mnt_vfsstat.f_fsid.val[0]`；`st_ino = native_vg_encode_ino(mp, va_fileid, false)` |
| 2 | `bsd/vfs/vfs_attrlist.c`（`attrlist_pack_fixed` / `vnode_getattr` 打包出口，涵盖 `getattrlist`、`fgetattrlist`、`getattrlistat`、`getattrlistbulk`、`getdirentriesattr`） | `ATTR_CMN_FSID`、`ATTR_CMN_OBJID`、`ATTR_CMN_OBJPERMANENTID`、`ATTR_CMN_FILEID`、`ATTR_CMN_PARENTID`、`ATTR_CMN_PAROBJID` | `FSID` 统一为 `data_mp->mnt_vfsstat.f_fsid`；`OBJID`/`OBJPERMANENTID`/`FILEID` 经 `encode_ino(..., false)`；`PARENTID`/`PAROBJID` 经 `encode_ino(..., true)`。**尤其注意 `getattrlistbulk`（Finder/CoreServices 高频使用）和 `native-union-getattrlistbulk.patch` 的交互** |
| 3 | `bsd/vfs/vfs_syscalls.c`（`getdirentries64` / `getdirentries` 出口，以及 `native-union-readdir-eof.patch`） | `struct dirent` / `direntry` 的 `d_ino` | 当目录位于 `sys_top` 或 `sys_base` 时，对其产出的非 `.`/`..` 条目（以及按目标重编码后的 `.`/`..`）把 `d_ino` 经 `encode_ino` 重写，确保 `d_ino` 与 `lstat.st_ino` 一致 |
| 4 | `bsd/vfs/vfs_syscalls.c`（`vget_internal` / `fsgetpath_internal` / `fsgetpath_extended`）与 `bsd/vfs/vfs_lookup.c`（`volfs_path_to_vnode`） | `fsgetpath()`、`fsgetpath_ext()`、`/.vol/<fsid>/<ino>`、`openbyid_np()` | 定义 `native_vg_vget(mount_t mp, uint64_t objid, vnode_t *vpp, vfs_context_t ctx)`：当 `mp` 属于卷组（`sys_top` / `sys_base` / `data_mp`）时，按 §4.1 前缀精准解码并分发到对应真实 `mount_t`：`2 → VFS_ROOT(sys_top)`、`0x0FFFFFFF00000002 → VFS_ROOT(data_mp)`、`0x0FFFFFFF... → VFS_VGET(sys_top, raw)`、`0x0FFFFFFE... → VFS_VGET(sys_base, raw)`、其余 → `VFS_VGET(data_mp, objid)` |
| 5 | `bsd/vfs/vfs_syscalls.c`（`vfs_get_statfs64`、`munge_statfs`、`getfsstat`）与 `bsd/vfs/vfs_subr.c`（`sysctl_vfs_ctlbyfsid`、`native_union_identity`） | 挂载表 `f_fsid`、`f_flags`、`f_flags_ext` | 保持 `statfs("/")` 暴露 `sys_top` 自身的 `f_fsid`（不与 Data 冲突，避免 `FileIDTree` 拒绝重复挂载 `fsid`），保持 `statfs("/System/Volumes/Data")` 暴露 `data_mp` 自身的 `f_fsid` + `MNT_DONTBROWSE` + `MNT_EXT_ROOT_DATA_VOL`；同时核验 `fsid` 查询（`vfs_getvfs`）对 `sys_top` 和 `data_mp` 均可路由到 `native_vg_vget` |
| 6 | `bsd/vfs/vfs_syscalls.c`（`rename` / `renameatx_np` / `exchangedata` / `clonefileat`）与 `bsd/vfs/vfs_lookup.c` | 跨卷操作保护 | **极关键**：统一 `st_dev` 后，用户态会认为 `/System/...` 与 `/Applications/...` 在同一文件系统上，可能尝试跨 firmlink 调用 `rename` / `link` / `clonefile`。内核层本身仍比较 `vnode_mount(fvp) != vnode_mount(tvp)`，天然返回 `EXDEV`（不会误越界写只读卷），但需核验 `clonefile` / `rename` 返回 `EXDEV` 而非 `EPERM`/`EROFS`，确保上层工具正确回退为 copy |
| 7 | `bsd/vfs/vfs_fsevents.c`（`fsevents` 事件里的 `dev` / `node_id`） | Spotlight (`mds`)、LaunchServices (`lsd`)、App Store (`appstoreagent`) 的实时变更监听 | 若 `fsevents` 发送 Data 卷变更事件，其 `dev` 已天然是 `data_mp` 的 `f_fsid`，`node_id` 已是 Data 原始 inode（无需修改！）；仅需核验 `fsevents` 订阅 `/` 时能否收到 Data 卷事件或是否已分别订阅 |

### 4.4 关机与生命周期安全

- 沿用 `macos-owner-volume-group.patch` 的无缓存原则：**绝不在全局裸指针缓存 `data_mount`**（防止关机卸载 Data 时 UAF），所有辅助函数在 `mount_list_lock()` 或 `vfs_busy(dmp, LK_NOWAIT)` 保护下解析 `data_mp`，Data 开始卸载（`MNTK_UNMOUNT` / `MNT_LUNMOUNT`）后立刻回退为非卷组模式；
- 关机阶段 `macos-union-shutdown.patch` 路径保持不变，不引入反向锁序（严格遵守 `mount_list_lock` → `mount_iterref` → unlock → `vfs_busy`）。

### 4.5 与方向 A（`appstoreagent` `text_fixups`）的退场衔接

- 方向 B 通过全部实机验收并默认开启（`owner-vg-vfs=1`）后：
  - LaunchServices `enumeratorOnVolumeAtURL:@"/"` 将原生合并返回 System + Data 全部应用（与真机一致）；
  - 可将 `UniXNU-sheng/board.toml` 中的 `appstoreagent,6d3388,...` 从 `text_fixups` 移除，避免随未来 macOS 小版本升级维护偏移。
- 在方向 B 实机验证期，可用 `make-payload-variant.py` 或临时 ADT 去掉 `appstoreagent` fixup 并加 `--arg owner-vg-vfs=1`，实现零干扰单变量验收。

---

## 5. 已知风险与边界条件

1. **`getattrlistbulk` 与 union 目录的混合层条目**：`native-union-getattrlistbulk.patch` 合并了 `sys_top` 与 `sys_base` 两层目录项，必须按每个条目实际来源的 `mount_t` 选择 `0x0FFFFFFF` 或 `0x0FFFFFFE` 前缀，绝不能统一按顶层挂载编码（否则 `fsgetpath` 回查下层独有文件会返回 `ENOENT`）。
2. **`d_ino` 缓存与 `readdir` 游标**：`libc` 的 `opendir` 在看到 `MNT_UNION` 时会读取两层并按文件名去重；重编码 `d_ino` 发生在内核向用户缓冲拷贝 `dirent` 之后、返回之前，不得修改 APFS 的 `d_seekoff` 游标。
3. **跨 `f_fsid` 的 `openbyid_np` / `fsgetpath` 权限检查**：`fsgetpath_internal` 会调用 `mac_vnode_check_fsgetpath(ctx, vp)`，跨路由取到目标 `vp` 后必须走完原始 MACF 与权限校验路径，不得绕过沙盒检查。
4. **APFS `apfs.kext` 内部硬编码检查**：极少数私有 `fsctl`（如 `APFSIOC_*`）直接进入 `apfs.kext`，仍只看到单个容器，不会受 VFS 编码影响；但 `F_GETPATH` / `F_GETPATH_NOFIRMLINK` 走的是 XNU `vn_getpath`，需核实其与 `vnode_setasfirmlink` 的组合在 `MNTK_SYSTEMDATA` 开启后是否仍返回规范路径（如 `/Applications/...` 而非 `/System/Volumes/Data/Applications/...`）。
5. **与 `2026-11-26-complete-system-disk-design-draft.md`（方案 A+ / D2）的关系**：
   - 本文方案 B1 解决的是 **VFS 卷组语义与命名空间统一**；
   - `2026-11-26` 草稿的方案 A+ / D2 解决的是 **Data 卷里指向只读模板的符号链接**；
   - 二者正交互补，互不阻塞，均不要求迁移到单 APFS 容器（方案 E）。

---

## 6. 实施与验收计划（后续推进路线）

### 阶段 1：主机模型与单元测试（无须上机）
1. 在独立内核补丁 `macos-owner-volume-group-vfs.patch`（排在 `macos-owner-volume-group.patch` 之后，受 `owner-vg-vfs=1` 门控）中实现 `native_vg_encode_ino` / `native_vg_decode_route` 纯 C 核心函数；
2. 新增主机 C/Python 单元测试（编译 `native_vg_encode_ino` / `decode` 逻辑，参考 `tests/codesign/test_text_fixup.py` 风格）：
   - 覆盖 `/`、`sys_top` 非根、`sys_base` 非根、`data_mp` 根、`data_mp` 顶层子项与深层子项的 `(fileid, parentid)` 双向可逆性；
   - 覆盖 `ino == 2`、边界值 `0xFFFFFFFF`、`int64_t` 正号不变量、卸载回退与 `owner-vg-vfs=0` 零侵入；
3. 更新 `UniXNU/tests/macos/test_macos27_system_integration.py` 补丁序列与断言检查，确认 `macos-27.3-26C5035r` 完整内核编译与预链接通过。

### 阶段 2：单变量上机验收（RAM 启动，不覆盖主用镜像）
构建携带 `owner-vg-vfs=1` 且 **移除 `appstoreagent` `text_fixups`** 的单变量 RAM 启动测试镜像，按以下清单逐项实机核验：

| 序号 | 验收项 | 验收标准 |
| --- | --- | --- |
| V1 | `cd19` 回归压力测试（最高优先级） | 登录后持续运行 ≥30 分钟：Finder / Terminal / `coreservicesd` / `lsd` 零崩溃（`.ips = 0`）、`coreservicesd` CPU 正常收敛（无自旋）、`osascript` 正常执行 |
| V2 | 真机契约逐项比对 | 实机运行第 2 节探针脚本：`/`、`/System`、`/usr/bin/true`、`/System/Volumes/Data`、`/Applications`、`/Users` 的 `st_dev`、`fileid`、`parentid`、`statfs.f_flags_ext`、`VOL_CAP_FMT_VOL_GROUPS`、`fsgetpath`（双 `fsid`）全部与真机表格完全一致 |
| V3 | LaunchServices 与 App Store 原生修复（无 `text_fixups`） | `[LSApplicationRecord enumeratorOnVolumeAtURL:@"/" options:0x10]` 原生返回 `/Applications/` 下全部已装 MAS 应用（含 `Shadowrocket`）；App Store 详情页/搜索页直接显示“打开”，点击“打开”正常启动；“更新”标签正常 |
| V4 | Finder 与桌面外观 | 桌面不再出现多余 `Data` 卷图标（`MNT_DONTBROWSE` 生效）；Finder 打开 `/Applications`、`/System/Applications`、用户目录、拖拽/重命名/废纸篓均正常 |
| V5 | 跨 firmlink 边界与关机 | `rename`/`clonefile` 跨 System↔Data 干净返回 `EXDEV` 无 panic；重启/关机正常卸载 Data 与 union 层无卡死 |
