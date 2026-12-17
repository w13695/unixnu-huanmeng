#!/usr/bin/env python3
"""Read-only live verifier for macOS VFS virtual volume group contract (Plan B, owner-vg-vfs=1).

Runnable with zero external dependencies on both real Apple Silicon macOS (ground-truth baseline)
and UniXNU macOS 27.3 on hardware. Verifies:
  1. Consolidated kernel diagnostic sysctl `vfs.owner_vg_vfs` ("<active> vget=<n> dirent=<n> anom=<n>")
     when present (skipped with INFO on stock Apple Silicon macOS).
  2. statfs64 + volattr (VOL_CAP_FMT_VOL_GROUPS, MNT_EXT_ROOT_DATA_VOL, MNT_DONTBROWSE).
  3. lstat + getattrlist (DEVID, FSID, FILEID, PARENTID, REALDEVID, REALFSID, FSOPT_RETURN_REALDEV).
  4. __getdirentries64 and getattrlistbulk consistency on "/", "/System", "/System/Volumes/Data".
  5. Bidirectional cross-volume fsgetpath and /.vol/<fsid>/<ino> routing.
  6. NSURL (NSURLVolumeURLKey == file:///) and LSApplicationRecord (apps under /Applications/).
  7. Cross-volume clonefile and rename cleanly returning EXDEV (uses only a temp dir under /tmp).
"""
import ctypes
import errno
import os
import re
import struct
import sys
import tempfile

libc = ctypes.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True)

# Mount & volume capability constants
MNT_RDONLY = 0x00000001
MNT_DONTBROWSE = 0x00100000
MNT_EXT_ROOT_DATA_VOL = 0x00000001

ATTR_BIT_MAP_COUNT = 5
ATTR_CMN_NAME = 0x00000001
ATTR_CMN_DEVID = 0x00000002
ATTR_CMN_FSID = 0x00000004
ATTR_CMN_OBJTYPE = 0x00000008
ATTR_CMN_FILEID = 0x02000000
ATTR_CMN_PARENTID = 0x04000000
ATTR_CMN_RETURNED_ATTRS = 0x80000000

ATTR_VOL_CAPABILITIES = 0x00020000
ATTR_VOL_INFO = 0x80000000
VOL_CAP_FMT_VOL_GROUPS = 0x01000000

ATTR_CMNEXT_REALDEVID = 0x00000040
ATTR_CMNEXT_REALFSID = 0x00000080

FSOPT_NOFOLLOW = 0x00000001
FSOPT_ATTR_CMN_EXTENDED = 0x00000020
FSOPT_RETURN_REALDEV = 0x00000200

SYS_HIGH_PREFIXES = (0x0FFFFFFF00000000, 0x0FFFFFFE00000000, 0x0FFFFFFD00000000)
DATA_ROOT_INO = 0x0FFFFFFF00000002
PREFIX_MASK = 0xFFFFFFFF00000000


class AttrList(ctypes.Structure):
    _fields_ = [
        ('bitmapcount', ctypes.c_uint16),
        ('reserved', ctypes.c_uint16),
        ('commonattr', ctypes.c_uint32),
        ('volattr', ctypes.c_uint32),
        ('dirattr', ctypes.c_uint32),
        ('fileattr', ctypes.c_uint32),
        ('forkattr', ctypes.c_uint32),
    ]


class Statfs(ctypes.Structure):
    # macOS 64-bit struct statfs (DARWIN_INODE64)
    _fields_ = [
        ('f_bsize', ctypes.c_uint32),
        ('f_iosize', ctypes.c_int32),
        ('f_blocks', ctypes.c_uint64),
        ('f_bfree', ctypes.c_uint64),
        ('f_bavail', ctypes.c_uint64),
        ('f_files', ctypes.c_uint64),
        ('f_ffree', ctypes.c_uint64),
        ('f_fsid', ctypes.c_int32 * 2),
        ('f_owner', ctypes.c_uint32),
        ('f_type', ctypes.c_uint32),
        ('f_flags', ctypes.c_uint32),
        ('f_fssubtype', ctypes.c_uint32),
        ('f_fstypename', ctypes.c_char * 16),
        ('f_mntonname', ctypes.c_char * 1024),
        ('f_mntfromname', ctypes.c_char * 1024),
        ('f_flags_ext', ctypes.c_uint32),
        ('f_reserved', ctypes.c_uint32 * 7),
    ]


libc.statfs.argtypes = [ctypes.c_char_p, ctypes.POINTER(Statfs)]
libc.statfs.restype = ctypes.c_int
libc.getattrlist.argtypes = [
    ctypes.c_char_p,
    ctypes.POINTER(AttrList),
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_uint64,
]
libc.getattrlist.restype = ctypes.c_int
libc.getattrlistbulk.argtypes = [
    ctypes.c_int,
    ctypes.POINTER(AttrList),
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_uint64,
]
libc.getattrlistbulk.restype = ctypes.c_int
libc.fsgetpath.argtypes = [
    ctypes.c_char_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_int32),
    ctypes.c_uint64,
]
libc.fsgetpath.restype = ctypes.c_ssize_t
libc.clonefile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32]
libc.clonefile.restype = ctypes.c_int
libc.sysctlbyname.argtypes = [
    ctypes.c_char_p,
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_size_t),
    ctypes.c_void_p,
    ctypes.c_size_t,
]
libc.sysctlbyname.restype = ctypes.c_int


class Verifier:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, cond, name, detail=''):
        if cond:
            self.passed += 1
            print(f'[PASS] {name}' + (f' ({detail})' if detail else ''))
        else:
            self.failed += 1
            print(f'[FAIL] {name}' + (f' ({detail})' if detail else ''))

    def info(self, msg):
        print(f'[INFO] {msg}')


def sysctl_str(name: str):
    buf = ctypes.create_string_buffer(256)
    size = ctypes.c_size_t(len(buf))
    rc = libc.sysctlbyname(name.encode(), buf, ctypes.byref(size), None, 0)
    if rc != 0:
        return None, ctypes.get_errno()
    return buf.value.decode('utf-8', 'replace'), 0


def parse_owner_vg_vfs_sysctl(value: str):
    m = re.fullmatch(r'(\d+)\s+vget=(\d+)\s+dirent=(\d+)\s+anom=(\d+)', value.strip())
    if not m:
        return None
    return {
        'active': int(m.group(1)),
        'vget': int(m.group(2)),
        'dirent': int(m.group(3)),
        'anom': int(m.group(4)),
    }


def get_statfs(path: str):
    sf = Statfs()
    if libc.statfs(path.encode(), ctypes.byref(sf)) != 0:
        raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), path)
    return {
        'fsid': (int(sf.f_fsid[0]), int(sf.f_fsid[1])),
        'flags': int(sf.f_flags),
        'flags_ext': int(sf.f_flags_ext),
        'fstype': sf.f_fstypename.decode('utf-8', 'replace'),
        'mnton': sf.f_mntonname.decode('utf-8', 'replace'),
    }


def get_vol_caps(path: str):
    al = AttrList(
        ATTR_BIT_MAP_COUNT, 0,
        ATTR_CMN_DEVID | ATTR_CMN_FSID,
        ATTR_VOL_INFO | ATTR_VOL_CAPABILITIES,
        0, 0, 0,
    )
    buf = ctypes.create_string_buffer(256)
    if libc.getattrlist(path.encode(), ctypes.byref(al), buf, len(buf), FSOPT_NOFOLLOW) != 0:
        raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), path)
    _, devid, f0, f1 = struct.unpack_from('<IIii', buf.raw, 0)
    caps = struct.unpack_from('<8I', buf.raw, 16)
    return {
        'devid': devid,
        'fsid': (f0, f1),
        'vol_groups': bool((caps[0] & VOL_CAP_FMT_VOL_GROUPS) and (caps[4] & VOL_CAP_FMT_VOL_GROUPS)),
    }


def get_obj_attrs(path: str, realdev: bool = False):
    al = AttrList(
        ATTR_BIT_MAP_COUNT, 0,
        ATTR_CMN_DEVID | ATTR_CMN_FSID | ATTR_CMN_FILEID | ATTR_CMN_PARENTID,
        0, 0, 0,
        ATTR_CMNEXT_REALDEVID | ATTR_CMNEXT_REALFSID,
    )
    opts = FSOPT_NOFOLLOW | FSOPT_ATTR_CMN_EXTENDED | (FSOPT_RETURN_REALDEV if realdev else 0)
    buf = ctypes.create_string_buffer(256)
    if libc.getattrlist(path.encode(), ctypes.byref(al), buf, len(buf), opts) != 0:
        raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), path)
    _, devid, f0, f1, fid, pid, rdev, rf0, rf1 = struct.unpack_from('<IIiiQQIii', buf.raw, 0)
    return {
        'devid': devid,
        'fsid': (f0, f1),
        'fileid': fid,
        'parentid': pid,
        'realdev': rdev,
        'realfsid': (rf0, rf1),
    }


def read_direntries64(path: str):
    entries = {}
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        buf = ctypes.create_string_buffer(16384)
        pos = ctypes.c_int64(0)
        while True:
            n = libc.__getdirentries64(fd, buf, len(buf), ctypes.byref(pos))
            if n < 0:
                raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), path)
            if n == 0:
                break
            off = 0
            while off < n:
                d_ino, _, d_reclen, d_namlen, d_type = struct.unpack_from('<QQHHB', buf.raw, off)
                if d_reclen == 0:
                    break
                name = buf.raw[off + 21:off + 21 + d_namlen].decode('utf-8', 'replace')
                entries.setdefault(name, (d_ino, d_type))
                off += d_reclen
    finally:
        os.close(fd)
    return entries


def read_bulk_attrs(path: str):
    entries = {}
    al = AttrList(
        ATTR_BIT_MAP_COUNT, 0,
        ATTR_CMN_RETURNED_ATTRS | ATTR_CMN_NAME | ATTR_CMN_DEVID | ATTR_CMN_FSID |
        ATTR_CMN_OBJTYPE | ATTR_CMN_FILEID | ATTR_CMN_PARENTID,
        0, 0, 0, 0,
    )
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        buf = ctypes.create_string_buffer(32768)
        while True:
            cnt = libc.getattrlistbulk(fd, ctypes.byref(al), buf, len(buf), 0)
            if cnt < 0:
                raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), path)
            if cnt == 0:
                break
            off = 0
            for _ in range(cnt):
                reclen = struct.unpack_from('<I', buf.raw, off)[0]
                name_off, name_len = struct.unpack_from('<iI', buf.raw, off + 24)
                name = buf.raw[off + 24 + name_off:off + 24 + name_off + name_len].rstrip(b'\x00').decode('utf-8', 'replace')
                devid, f0, f1, _, fid, pid = struct.unpack_from('<IiiIQQ', buf.raw, off + 32)
                entries.setdefault(name, {
                    'devid': devid,
                    'fsid': (f0, f1),
                    'fileid': fid,
                    'parentid': pid,
                })
                off += reclen
    finally:
        os.close(fd)
    return entries


def fsgetpath_lookup(fsid, objid):
    arr = (ctypes.c_int32 * 2)(fsid[0], fsid[1])
    out = ctypes.create_string_buffer(1024)
    rc = libc.fsgetpath(out, len(out), arr, objid)
    if rc < 0:
        return None, ctypes.get_errno()
    return out.value.decode('utf-8', 'replace'), 0


def check_foundation_and_ls(v: Verifier):
    objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
    ctypes.CDLL('/System/Library/Frameworks/Foundation.framework/Foundation')
    ctypes.CDLL('/System/Library/Frameworks/CoreServices.framework/CoreServices')

    objc.objc_getClass.argtypes = [ctypes.c_char_p]
    objc.objc_getClass.restype = ctypes.c_void_p
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    objc.sel_registerName.restype = ctypes.c_void_p

    msg_ptr = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(('objc_msgSend', objc))
    msg_ptr_1 = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(('objc_msgSend', objc))
    msg_cstr = ctypes.CFUNCTYPE(ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p)(('objc_msgSend', objc))
    msg_str_init = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)(('objc_msgSend', objc))
    msg_get_rv = ctypes.CFUNCTYPE(
        ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
    )(('objc_msgSend', objc))
    msg_init_url_err = ctypes.CFUNCTYPE(
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
    )(('objc_msgSend', objc))

    NSString = objc.objc_getClass(b'NSString')
    NSURL = objc.objc_getClass(b'NSURL')
    NSAutoreleasePool = objc.objc_getClass(b'NSAutoreleasePool')
    LSApplicationRecord = objc.objc_getClass(b'LSApplicationRecord')

    s_new = objc.sel_registerName(b'new')
    s_drain = objc.sel_registerName(b'drain')
    s_alloc = objc.sel_registerName(b'alloc')
    s_str_utf8 = objc.sel_registerName(b'stringWithUTF8String:')
    s_utf8 = objc.sel_registerName(b'UTF8String')
    s_file_url = objc.sel_registerName(b'fileURLWithPath:')
    s_abs_str = objc.sel_registerName(b'absoluteString')
    s_path = objc.sel_registerName(b'path')
    s_get_rv = objc.sel_registerName(b'getResourceValue:forKey:error:')
    s_init_url = objc.sel_registerName(b'initWithURL:allowPlaceholder:error:')
    s_url = objc.sel_registerName(b'URL')
    s_exec_url = objc.sel_registerName(b'executableURL')

    msg_init_ls = ctypes.CFUNCTYPE(
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_bool, ctypes.POINTER(ctypes.c_void_p),
    )(('objc_msgSend', objc))

    pool = msg_ptr(NSAutoreleasePool, s_new)
    try:
        def nsstr(s: str):
            return msg_str_init(NSString, s_str_utf8, s.encode('utf-8'))

        def to_py(obj):
            if not obj:
                return None
            raw = msg_cstr(obj, s_utf8)
            return raw.decode('utf-8', 'replace') if raw else None

        vol_key = nsstr('NSURLVolumeURLKey')
        for p in ('/Applications', '/Users'):
            url = msg_ptr_1(NSURL, s_file_url, nsstr(p))
            val = ctypes.c_void_p(0)
            err = ctypes.c_void_p(0)
            ok = msg_get_rv(url, s_get_rv, ctypes.byref(val), vol_key, ctypes.byref(err))
            vol_str = to_py(msg_ptr(val.value, s_abs_str)) if ok and val.value else None
            v.check(vol_str == 'file:///', f'NSURL({p}).NSURLVolumeURLKey == file:///', f'got={vol_str}')

        # Inspect Clash Verge if installed, otherwise any third-party app in /Applications.
        app_candidate = None
        if os.path.isdir('/Applications/Clash Verge.app'):
            app_candidate = '/Applications/Clash Verge.app'
        elif os.path.isdir('/Applications'):
            for name in sorted(os.listdir('/Applications')):
                if name.endswith('.app') and not name.startswith('.'):
                    app_candidate = os.path.join('/Applications', name)
                    break

        if app_candidate and LSApplicationRecord:
            url = msg_ptr_1(NSURL, s_file_url, nsstr(app_candidate))
            val = ctypes.c_void_p(0)
            err = ctypes.c_void_p(0)
            ok = msg_get_rv(url, s_get_rv, ctypes.byref(val), vol_key, ctypes.byref(err))
            vol_str = to_py(msg_ptr(val.value, s_abs_str)) if ok and val.value else None
            v.check(vol_str == 'file:///', f'NSURL({app_candidate}).NSURLVolumeURLKey == file:///', f'got={vol_str}')

            ls_err = ctypes.c_void_p(0)
            rec = msg_init_ls(msg_ptr(LSApplicationRecord, s_alloc), s_init_url, url, True, ctypes.byref(ls_err))
            if rec:
                rec_url = to_py(msg_ptr(msg_ptr(rec, s_url), s_path))
                rec_exec = to_py(msg_ptr(msg_ptr(rec, s_exec_url), s_path))
                v.check(
                    rec_url is not None and rec_url.startswith('/Applications/') and
                    not rec_url.startswith('/System/Volumes/Data/'),
                    f'LSApplicationRecord.URL canonical ({os.path.basename(app_candidate)})',
                    f'URL={rec_url}',
                )
                if rec_exec is not None:
                    v.check(
                        rec_exec.startswith('/Applications/') and
                        not rec_exec.startswith('/System/Volumes/Data/'),
                        f'LSApplicationRecord.executableURL canonical ({os.path.basename(app_candidate)})',
                        f'exec={rec_exec}',
                    )
            else:
                v.info(f'LSApplicationRecord unavailable for {app_candidate} (non-fatal on host)')
        else:
            v.info('No /Applications/*.app found for LSApplicationRecord check')
    finally:
        msg_ptr(pool, s_drain)


def main():
    v = Verifier()

    # 1. Kernel diagnostic sysctl (UniXNU only; optional on stock macOS host)
    val, serr = sysctl_str('vfs.owner_vg_vfs')
    if serr == 0 and val is not None:
        parsed = parse_owner_vg_vfs_sysctl(val)
        v.check(parsed is not None, 'sysctl vfs.owner_vg_vfs format valid', f'raw={val!r}')
        if parsed is not None:
            v.check(parsed['active'] == 1, 'sysctl vfs.owner_vg_vfs active == 1', f'raw={val!r}')
            v.check(parsed['anom'] == 0, 'sysctl vfs.owner_vg_vfs anom == 0', f'raw={val!r}')
    elif serr == errno.ENOENT:
        v.info('vfs.owner_vg_vfs sysctl absent (stock macOS host); validating full Apple VFS VG contract')
    else:
        v.check(False, 'sysctl vfs.owner_vg_vfs readable', f'errno={serr}')

    # 2. statfs + volattr
    sf_root = get_statfs('/')
    sf_data = get_statfs('/System/Volumes/Data')
    root_fsid = sf_root['fsid']
    data_fsid = sf_data['fsid']
    root_dev = root_fsid[0]
    data_dev = data_fsid[0]

    v.check(sf_root['mnton'] == '/' and (sf_root['flags'] & MNT_RDONLY) != 0,
            'statfs("/") read-only root', f'fsid={root_fsid} flags={sf_root["flags"]:#x}')
    v.check((sf_root['flags_ext'] & MNT_EXT_ROOT_DATA_VOL) == 0,
            'statfs("/").f_flags_ext has no MNT_EXT_ROOT_DATA_VOL', f'flags_ext={sf_root["flags_ext"]:#x}')
    v.check(sf_data['mnton'] == '/System/Volumes/Data' and root_fsid != data_fsid,
            'statfs("/System/Volumes/Data") distinct mount fsid', f'root={root_fsid} data={data_fsid}')
    v.check((sf_data['flags_ext'] & MNT_EXT_ROOT_DATA_VOL) != 0,
            'statfs("/System/Volumes/Data") MNT_EXT_ROOT_DATA_VOL set', f'flags_ext={sf_data["flags_ext"]:#x}')
    v.check((sf_data['flags'] & MNT_DONTBROWSE) != 0,
            'statfs("/System/Volumes/Data") MNT_DONTBROWSE set', f'flags={sf_data["flags"]:#x}')

    vc_root = get_vol_caps('/')
    vc_data = get_vol_caps('/System/Volumes/Data')
    v.check(vc_root['vol_groups'], 'volattr("/") VOL_CAP_FMT_VOL_GROUPS set', f'fsid={vc_root["fsid"]}')
    v.check(vc_data['vol_groups'], 'volattr("/System/Volumes/Data") VOL_CAP_FMT_VOL_GROUPS set', f'fsid={vc_data["fsid"]}')
    v.check(vc_root['fsid'] == root_fsid and vc_data['fsid'] == data_fsid,
            'volattr fsid matches statfs f_fsid', f'root={vc_root["fsid"]} data={vc_data["fsid"]}')

    # 3. lstat + getattrlist (DEVID, FSID, REALDEVID, REALFSID, FILEID, PARENTID)
    def check_path(path, expect_real_fsid, expect_fid=None, expect_pid=None, expect_high_fid=None, expect_high_pid=None):
        st = os.lstat(path)
        a = get_obj_attrs(path, realdev=False)
        ar = get_obj_attrs(path, realdev=True)
        v.check(
            st.st_dev == data_dev and a['devid'] == data_dev and a['fsid'] == data_fsid,
            f'unified st_dev/FSID on {path}',
            f'st_dev={st.st_dev:#x} devid={a["devid"]:#x} fsid={a["fsid"]}',
        )
        v.check(
            a['realdev'] == expect_real_fsid[0] and a['realfsid'] == expect_real_fsid and ar['devid'] == expect_real_fsid[0],
            f'REALDEVID/REALFSID/FSOPT_RETURN_REALDEV on {path}',
            f'rdev={a["realdev"]:#x} rfsid={a["realfsid"]} opt_dev={ar["devid"]:#x}',
        )
        v.check(st.st_ino == a['fileid'] and a['fileid'] < (1 << 63),
                f'st_ino == fileid & positive int64 on {path}', f'ino={a["fileid"]:#018x}')
        if expect_fid is not None:
            v.check(a['fileid'] == expect_fid, f'fileid on {path}', f'got={a["fileid"]:#018x} exp={expect_fid:#018x}')
        if expect_pid is not None:
            v.check(a['parentid'] == expect_pid, f'parentid on {path}', f'got={a["parentid"]:#018x} exp={expect_pid:#018x}')
        if expect_high_fid is True:
            v.check((a['fileid'] & PREFIX_MASK) in SYS_HIGH_PREFIXES,
                    f'high system prefix on {path} fileid', f'fid={a["fileid"]:#018x}')
        elif expect_high_fid is False:
            v.check((a['fileid'] & PREFIX_MASK) == 0 and a['fileid'] != 2,
                    f'low data namespace on {path} fileid', f'fid={a["fileid"]:#018x}')
        if expect_high_pid is True:
            v.check((a['parentid'] & PREFIX_MASK) in SYS_HIGH_PREFIXES,
                    f'high system prefix on {path} parentid', f'pid={a["parentid"]:#018x}')
        return a

    check_path('/', root_fsid, expect_fid=2, expect_pid=2)
    a_sys = check_path('/System', root_fsid, expect_pid=2, expect_high_fid=True)
    a_sys_apps = check_path('/System/Applications', root_fsid, expect_high_fid=True, expect_high_pid=True)
    a_true = check_path('/usr/bin/true', root_fsid, expect_high_fid=True, expect_high_pid=True)
    check_path('/System/Volumes/Data', data_fsid, expect_fid=DATA_ROOT_INO, expect_pid=DATA_ROOT_INO)
    a_apps = check_path('/Applications', data_fsid, expect_pid=2, expect_high_fid=False)
    check_path('/Users', data_fsid, expect_pid=2, expect_high_fid=False)

    if os.path.isdir('/System/Library/Caches'):
        sys_lib_fid = get_obj_attrs('/System/Library')['fileid']
        check_path('/System/Library/Caches', data_fsid, expect_pid=sys_lib_fid, expect_high_fid=False)
    if os.path.isdir('/System/Volumes/Data/System'):
        check_path('/System/Volumes/Data/System', data_fsid, expect_pid=DATA_ROOT_INO, expect_high_fid=False)

    # 4. __getdirentries64 and getattrlistbulk consistency
    dir_root = read_direntries64('/')
    dir_sys = read_direntries64('/System')
    dir_data = read_direntries64('/System/Volumes/Data')

    v.check(dir_root.get('.', (None,))[0] == 2 and dir_root.get('..', (None,))[0] == 2,
            'getdirentries64("/") . and .. == 2')
    v.check(dir_root.get('System', (None,))[0] == a_sys['fileid'],
            'getdirentries64("/") System d_ino == lstat("/System").st_ino',
            f'd_ino={dir_root.get("System", (0,))[0]:#018x} lstat={a_sys["fileid"]:#018x}')
    v.check(dir_sys.get('.', (None,))[0] == a_sys['fileid'] and dir_sys.get('..', (None,))[0] == 2,
            'getdirentries64("/System") . and .. match')
    v.check(dir_sys.get('Applications', (None,))[0] == a_sys_apps['fileid'],
            'getdirentries64("/System") Applications d_ino == lstat("/System/Applications").st_ino',
            f'd_ino={dir_sys.get("Applications", (0,))[0]:#018x} lstat={a_sys_apps["fileid"]:#018x}')
    v.check(dir_data.get('Applications', (None,))[0] == a_apps['fileid'],
            'getdirentries64("/System/Volumes/Data") Applications d_ino == lstat("/Applications").st_ino',
            f'd_ino={dir_data.get("Applications", (0,))[0]:#018x} lstat={a_apps["fileid"]:#018x}')

    bulk_root = read_bulk_attrs('/')
    bulk_sys = read_bulk_attrs('/System')
    bulk_data = read_bulk_attrs('/System/Volumes/Data')
    v.check(
        all(e['devid'] == data_dev and e['fsid'] == data_fsid for e in bulk_root.values()) and
        bulk_root.get('System', {}).get('fileid') == a_sys['fileid'],
        'getattrlistbulk("/") unified dev/fsid and System fileid match',
    )
    v.check(
        all(e['devid'] == data_dev and e['fsid'] == data_fsid for e in bulk_sys.values()) and
        bulk_sys.get('Applications', {}).get('fileid') == a_sys_apps['fileid'],
        'getattrlistbulk("/System") unified dev/fsid and Applications fileid match',
    )
    v.check(
        all(e['devid'] == data_dev and e['fsid'] == data_fsid for e in bulk_data.values()) and
        bulk_data.get('Applications', {}).get('fileid') == a_apps['fileid'],
        'getattrlistbulk("/System/Volumes/Data") unified dev/fsid and Applications fileid match',
    )

    # 5. Bidirectional cross-volume fsgetpath & /.vol/<fsid>/<ino>
    for label, fsid in (('root_fsid', root_fsid), ('data_fsid', data_fsid)):
        p, e = fsgetpath_lookup(fsid, 2)
        v.check(e == 0 and p == '/', f'fsgetpath({label}, 2) == "/"', f'got={p!r} err={e}')
        p, e = fsgetpath_lookup(fsid, a_sys['fileid'])
        v.check(e == 0 and p == '/System', f'fsgetpath({label}, /System) == "/System"', f'got={p!r} err={e}')
        p, e = fsgetpath_lookup(fsid, a_true['fileid'])
        v.check(e == 0 and p == '/usr/bin/true', f'fsgetpath({label}, /usr/bin/true)', f'got={p!r} err={e}')
        p, e = fsgetpath_lookup(fsid, a_apps['fileid'])
        v.check(e == 0 and p == '/Applications', f'fsgetpath({label}, /Applications)', f'got={p!r} err={e}')

    p, e = fsgetpath_lookup(data_fsid, DATA_ROOT_INO)
    v.check(e == 0 and p == '/System/Volumes/Data', 'fsgetpath(data_fsid, DATA_ROOT_INO) == "/System/Volumes/Data"', f'got={p!r} err={e}')
    p, e = fsgetpath_lookup(root_fsid, DATA_ROOT_INO)
    v.check(e == errno.ENOENT, 'fsgetpath(root_fsid, DATA_ROOT_INO) == ENOENT', f'got={p!r} err={e}')

    for name, ino in (('root', 2), ('/System', a_sys['fileid']), ('/Applications', a_apps['fileid']), ('Data root', DATA_ROOT_INO)):
        vp = f'/.vol/{data_dev}/{ino}'
        try:
            st = os.lstat(vp)
            v.check(st.st_dev == data_dev and st.st_ino == ino, f'/.vol/{data_dev}/{ino} ({name})')
        except OSError as exc:
            v.check(False, f'/.vol/{data_dev}/{ino} ({name})', f'errno={exc.errno}')

    # 6. Foundation NSURL & CoreServices LSApplicationRecord
    check_foundation_and_ls(v)

    # 7. Cross-volume clonefile & rename cleanly return EXDEV
    with tempfile.TemporaryDirectory(prefix='vg-vfs-check-') as td:
        clone_dst = os.path.join(td, 'true_clone')
        rc = libc.clonefile(b'/usr/bin/true', clone_dst.encode(), 0)
        cerr = ctypes.get_errno() if rc != 0 else 0
        v.check(rc != 0 and cerr == errno.EXDEV, 'clonefile(/usr/bin/true -> /tmp) returns EXDEV', f'rc={rc} errno={cerr}')

        src_file = os.path.join(td, 'probe_src')
        with open(src_file, 'wb') as f:
            f.write(b'probe')
        rerr = 0
        try:
            os.rename(src_file, '/System/.vg_vfs_probe_nonexistent')
        except OSError as exc:
            rerr = exc.errno
        v.check(rerr == errno.EXDEV, 'rename(/tmp -> /System/...) returns EXDEV', f'errno={rerr}')

    # Re-read vfs.owner_vg_vfs after all probes to verify anom stayed 0 and vget incremented.
    val2, serr2 = sysctl_str('vfs.owner_vg_vfs')
    if serr2 == 0 and val2 is not None:
        parsed2 = parse_owner_vg_vfs_sysctl(val2)
        v.check(parsed2 is not None and parsed2['anom'] == 0 and parsed2['vget'] > 0,
                'post-probe vfs.owner_vg_vfs anom==0 & vget>0', f'raw={val2!r}')

    print(f'\nSummary: {v.passed} passed, {v.failed} failed')
    return 0 if v.failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
