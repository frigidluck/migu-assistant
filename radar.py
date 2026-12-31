#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
米谷助手 —— 星布谷地生物雷达（外部只读，不注入）
监控场景里 Cre_* 对象的出现/消失，用小窗口显示中文名 + 稀有度。

用法（管理员）：radar.bat
"""
import ctypes, ctypes.wintypes as wt, struct, sys, time, collections, re, json, os
import threading
import math

try:
    import hub_reader as hubr
except Exception:
    hubr = None

_log = None

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_VM_READ = 0x0010
MEM_COMMIT = 0x1000
MEM_IMAGE = 0x1000000
PAGE_GUARD = 0x100
PAGE_NOACCESS = 0x01
LIST_MODULES_ALL = 0x03
READABLE = {0x02, 0x04, 0x20, 0x40, 0x08, 0x80}
CHUNK = 32 << 20
NAME_OFF = 0x50
ACTIVE_OFF = 0x46
LIMIT = 0x7FFFFFFFFFFF
if getattr(sys, 'frozen', False):
    HERE = os.path.dirname(sys.executable)          # exe 同级：用户可改
    RES = getattr(sys, '_MEIPASS', HERE)            # 打包资源
else:
    HERE = RES = os.path.dirname(os.path.abspath(__file__))

# windowed 模式下 stdout/stderr 为 None，print 会崩 → 重定向到日志
if sys.stdout is None or sys.stderr is None:
    try:
        _log = open(os.path.join(HERE, 'radar.log'), 'w', encoding='utf-8', buffering=1)
    except Exception:
        _log = open(os.devnull, 'w', encoding='utf-8')
    if sys.stdout is None:
        sys.stdout = _log
    if sys.stderr is None:
        sys.stderr = _log


def data_path(name):
    """优先用 exe 同级目录的同名文件（可编辑），否则用打包内置"""
    p = os.path.join(HERE, name)
    if os.path.exists(p):
        return p
    p2 = os.path.join(RES, name)
    return p2 if os.path.exists(p2) else p

# ---------- 中文名映射（生物 ID 是拼音，直接对照） ----------
CN = {
    'aolongxia': '澳洲龙虾', 'aoxia': '螯虾', 'beilei': '贝类', 'fangxie': '方蟹',
    'haidan': '海胆', 'haihudie': '海蝴蝶', 'haixing': '海星', 'jijuxie': '寄居蟹',
    'longxia': '龙虾', 'luo': '螺', 'pangxie': '螃蟹', 'pipixia': '皮皮虾',
    'ruantidongwu': '软体动物', 'shenshuishi': '深海石', 'xia': '虾',
    'smallshadow': '小鱼影', 'mediumshadow': '中型鱼影', 'bigshadow': '大型鱼影',
    'hugeshadow': '巨型鱼影', 'specialshadow': '特殊鱼影', 'mediumshadowfin': '中型鱼影·鳍',
    'cebianxing': '侧扁型鱼', 'changshexing': '长蛇型鱼', 'fangchuixing': '纺锤型鱼',
    'jinqiangyu': '金枪鱼', 'longyuxing': '龙鱼型', 'pingbianxing': '平扁型鱼',
    'pingyuxing': '平鱼型', 'xiangqiuxing': '箱球型鱼', 'yueliangyu': '月亮鱼',
    'bihu': '壁虎', 'bufeijiachong': '不飞甲虫', 'dafeie': '大飞蛾', 'dahudie': '大蝴蝶',
    'feixingjiachong': '飞行甲虫', 'huangchong': '蝗虫', 'hudie': '蝴蝶', 'mifeng': '蜜蜂',
    'qiaopitanglang': '俏皮螳螂', 'qingting': '蜻蜓', 'shufu': '鼠妇', 'tanglang': '螳螂',
    'woniu': '蜗牛', 'xiaofeie': '小飞蛾', 'xiaohudie': '小蝴蝶',
    'xuechong': '血虫', 'hubandie': '虎斑蝶', 'huwenjianweifengdie': '虎纹间尾凤蝶',
    'miguanyi': '米罐蚁', 'heilichiqing': '黑丽翅蜻', 'bujiachong': '步甲虫',
    'heifeng': '黑蜂', 'huangqing': '黄蜻', 'muxingshufu': '木星鼠妇',
    'xiaochoushufu': '小丑鼠妇', 'xuerenshufu': '雪人鼠妇',
    'lujiaohuashanhu': '鹿角花珊瑚', 'shenshuilujiaoshanhu': '深水鹿角珊瑚',
    'lvyuanbianjiaoyejia': '绿缘边郊野甲', 'muxingshufu': '木星鼠妇', 'xiongfeng': '熊蜂',
    'zhengzhiaijiexie': '正直爱洁蟹', 'jinxiulongxia': '锦绣龙虾', 'zhubei': '珠贝',
    'huwenduixia': '虎纹对虾', 'jijuxie': '寄居蟹', 'bowenlongxia': '波纹龙虾',
    'shenshuilujiaoshanhu': '深水鹿角珊瑚', 'lujiaohuashanhu': '鹿角花珊瑚',
    'haiouge': '海鸥蛤', 'maozhuage': '猫爪蛤', 'ziluo': '紫螺', 'caoyu': '草鱼',
    'shiwenyu': '石纹鱼', 'luofeiyu': '罗非鱼', 'makouyu': '马口鱼', 'caishipangpi': '彩色胖皮',
    'feicuibanmayu': '翡翠斑马鱼', 'lantangwangyu': '蓝唐王鱼', 'landaihebaoyu': '蓝带荷包鱼',
    'qingzhuyu': '青竹鱼',
}

RCOLOR = {'白': '#f1f5f9', '绿': '#4ade80', '紫': '#c084fc', '金': '#fbbf24',
          '炫彩': '#f472b6', '?': '#4d5563'}

# 浅色背景下的稀有度配色（白色必须压深，否则看不见）
RCOLOR_LIGHT = {'白': '#475569', '绿': '#15803d', '紫': '#7c3aed', '金': '#b45309',
                '炫彩': '#be185d', '?': '#94a3b8'}


def rcol(rank, theme='dark'):
    """按主题返回稀有度颜色"""
    if theme == 'light':
        return RCOLOR_LIGHT.get(rank, '#94a3b8')
    return RCOLOR.get(rank, '#4d5563')


class MODULEINFO(ctypes.Structure):
    _fields_ = [("lpBaseOfDll", ctypes.c_void_p),
                ("SizeOfImage", wt.DWORD),
                ("EntryPoint", ctypes.c_void_p)]


class MBI64(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_ulonglong),
                ("AllocationBase", ctypes.c_ulonglong),
                ("AllocationProtect", wt.DWORD),
                ("__a1", wt.DWORD),
                ("RegionSize", ctypes.c_ulonglong),
                ("State", wt.DWORD),
                ("Protect", wt.DWORD),
                ("Type", wt.DWORD),
                ("__a2", wt.DWORD)]


k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]; k32.OpenProcess.restype = wt.HANDLE
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.ReadProcessMemory.restype = wt.BOOL
k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(MBI64), ctypes.c_size_t]
k32.VirtualQueryEx.restype = ctypes.c_size_t
psapi.EnumProcessModulesEx.argtypes = [wt.HANDLE, ctypes.POINTER(wt.HMODULE), wt.DWORD,
                                       ctypes.POINTER(wt.DWORD), wt.DWORD]
psapi.GetModuleInformation.argtypes = [wt.HANDLE, wt.HMODULE, ctypes.POINTER(MODULEINFO), wt.DWORD]
psapi.GetModuleBaseNameW.argtypes = [wt.HANDLE, wt.HMODULE, wt.LPWSTR, wt.DWORD]


def read_mem(h, addr, size):
    if not addr or size <= 0:
        return None
    buf = ctypes.create_string_buffer(size)
    got = ctypes.c_size_t(0)
    if not k32.ReadProcessMemory(ctypes.c_void_p(h), ctypes.c_void_p(addr), buf,
                                 ctypes.c_size_t(size), ctypes.byref(got)):
        return None
    return buf.raw[:got.value]


def enum_modules(h):
    arr = (wt.HMODULE * 1024)(); needed = wt.DWORD(0)
    if not psapi.EnumProcessModulesEx(ctypes.c_void_p(h), arr, ctypes.sizeof(arr),
                                      ctypes.byref(needed), LIST_MODULES_ALL):
        return []
    out = []
    for i in range(needed.value // ctypes.sizeof(wt.HMODULE)):
        mi = MODULEINFO()
        if psapi.GetModuleInformation(ctypes.c_void_p(h), arr[i], ctypes.byref(mi), ctypes.sizeof(mi)):
            nm = ctypes.create_unicode_buffer(260)
            psapi.GetModuleBaseNameW(ctypes.c_void_p(h), arr[i], nm, 260)
            out.append((nm.value, mi.lpBaseOfDll or 0, mi.SizeOfImage))
    return out


def pe_sections(h, base):
    hdr = read_mem(h, base, 0x1000)
    if not hdr or hdr[:2] != b'MZ':
        return []
    e = struct.unpack_from('<I', hdr, 0x3C)[0]
    if hdr[e:e + 4] != b'PE\0\0':
        return []
    n = struct.unpack_from('<H', hdr, e + 6)[0]
    opt = struct.unpack_from('<H', hdr, e + 20)[0]
    off = e + 24 + opt
    out = []
    for i in range(n):
        o = off + i * 40
        nm = hdr[o:o + 8].rstrip(b'\0').decode('ascii', 'replace')
        vs = struct.unpack_from('<I', hdr, o + 8)[0]
        va = struct.unpack_from('<I', hdr, o + 12)[0]
        out.append((nm, base + va, vs))
    return out


# ---------- 批量内存读取（性能核心）----------
_NAME_CACHE = {}          # GameObject 地址 -> (名称指针, 名称字符串)


def _read_block(h, addr, size):
    """读一块内存，失败返回 None"""
    if size <= 0 or size > (8 << 20):
        return None
    buf = ctypes.create_string_buffer(size)
    got = ctypes.c_size_t(0)
    ok = k32.ReadProcessMemory(ctypes.c_void_p(h), ctypes.c_void_p(addr), buf,
                               ctypes.c_size_t(size), ctypes.byref(got))
    if not ok:
        return None
    return buf.raw[:got.value]


def batch_name_ptrs(h, addrs, chunk=256 << 10):
    """批量读取所有 GameObject 的 +0x50 名称指针，返回 {addr: ptr}"""
    out = {}
    arr = sorted(addrs)
    n = len(arr)
    i = 0
    while i < n:
        lo = arr[i]
        j = i + 1
        while j < n and arr[j] - lo < chunk:
            j += 1
        hi = arr[j - 1]
        span = hi - lo + NAME_OFF + 8
        blob = _read_block(h, lo, span)
        if blob is not None:
            m = len(blob)
            for k in range(i, j):
                off = arr[k] - lo
                if off + NAME_OFF + 8 <= m:
                    out[arr[k]] = struct.unpack_from('<Q', blob, off + NAME_OFF)[0]
        else:
            for k in range(i, j):
                b = read_mem(h, arr[k], NAME_OFF + 8)
                if b and len(b) >= NAME_OFF + 8:
                    out[arr[k]] = struct.unpack_from('<Q', b, NAME_OFF)[0]
        i = j
    return out


def batch_names(h, addrs):
    """返回 {addr: name}，指针没变就复用缓存"""
    ptrs = batch_name_ptrs(h, addrs)
    want = {}
    for a, pt in ptrs.items():
        if pt < 0x10000 or (pt & 7):
            continue
        c = _NAME_CACHE.get(a)
        if c and c[0] == pt:
            continue
        want.setdefault(pt, []).append(a)

    if want:
        sarr = sorted(want)
        n = len(sarr)
        i = 0
        chunk = 512 << 10
        while i < n:
            lo = sarr[i]
            j = i + 1
            while j < n and sarr[j] - lo < chunk:
                j += 1
            hi = sarr[j - 1]
            blob = _read_block(h, lo, hi - lo + 96)
            if blob is not None:
                m = len(blob)
                for k in range(i, j):
                    off = sarr[k] - lo
                    if off >= m:
                        continue
                    end = blob.find(b'\x00', off, min(off + 96, m))
                    if end <= off:
                        continue
                    try:
                        txt = blob[off:end].decode('utf-8')
                    except UnicodeDecodeError:
                        continue
                    if not txt:
                        continue
                    for a in want[sarr[k]]:
                        _NAME_CACHE[a] = (sarr[k], txt)
            else:
                for k in range(i, j):
                    txt = cstr(h, sarr[k], 96)
                    if txt:
                        for a in want[sarr[k]]:
                            _NAME_CACHE[a] = (sarr[k], txt)
            i = j

    out = {}
    for a, pt in ptrs.items():
        c = _NAME_CACHE.get(a)
        if c and c[0] == pt:
            out[a] = c[1]
    return out


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [('dwSize', wt.DWORD), ('cntUsage', wt.DWORD), ('th32ProcessID', wt.DWORD),
                ('th32DefaultHeapID', ctypes.c_void_p), ('th32ModuleID', wt.DWORD),
                ('cntThreads', wt.DWORD), ('th32ParentProcessID', wt.DWORD),
                ('pcPriClassBase', ctypes.c_long), ('dwFlags', wt.DWORD),
                ('szExeFile', wt.WCHAR * 260)]

k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.Process32FirstW.restype = wt.BOOL
k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.Process32NextW.restype = wt.BOOL
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.CloseHandle.restype = wt.BOOL


def find_pid(hint='PetitPlanet'):
    # Toolhelp 快照枚举进程（毫秒级），避免每次启动 spawn tasklist
    try:
        snap = k32.CreateToolhelp32Snapshot(0x2, 0)
        if snap and snap != ctypes.c_void_p(-1).value:
            pe = PROCESSENTRY32W(); pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(pe))
            found = None
            while ok:
                if pe.szExeFile.lower().startswith(hint.lower()):
                    found = int(pe.th32ProcessID)
                    break
                ok = k32.Process32NextW(snap, ctypes.byref(pe))
            k32.CloseHandle(snap)
            if found:
                return found
    except Exception:
        pass
    # 兜底：tasklist
    import subprocess
    out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True,
                         text=True, encoding='gbk', errors='replace').stdout
    for line in out.splitlines():
        p = [x.strip('"') for x in line.split('","')]
        if p and p[0].lower().startswith(hint.lower()):
            return int(p[1])
    return None


def iter_regions(h):
    addr = 0x10000
    while addr < 0x7FFFFFFFFFFF:
        mbi = MBI64()
        if not k32.VirtualQueryEx(ctypes.c_void_p(h), ctypes.c_void_p(addr),
                                  ctypes.byref(mbi), ctypes.sizeof(mbi)):
            break
        yield mbi
        nxt = mbi.BaseAddress + mbi.RegionSize
        if nxt <= addr:
            break
        addr = nxt


def build_vtable_set(h, up_base):
    import numpy as np
    secs = pe_sections(h, up_base)
    text = next((s for s in secs if s[0] == '.text'), None)
    rdata = [s for s in secs if 'rdata' in s[0].lower()]
    if not text or not rdata:
        return None
    t_lo, t_hi = text[1], text[1] + text[2]
    vt = []
    for name, va, size in rdata:
        blob = read_mem(h, va, size)
        if not blob:
            continue
        m = len(blob) // 8 * 8
        a = np.frombuffer(blob[:m], dtype=np.uint64)
        for i in np.flatnonzero((a >= t_lo) & (a < t_hi)):
            vt.append(va + int(i) * 8)
    return np.array(sorted(set(vt)), dtype=np.uint64)


def scan_objects(h, vt_set):
    import numpy as np
    vt_sorted = np.sort(vt_set)
    lo, hi = int(vt_sorted[0]), int(vt_sorted[-1]) + 8
    found = collections.defaultdict(list)
    for mbi in iter_regions(h):
        if mbi.State != MEM_COMMIT or (mbi.Protect & (PAGE_GUARD | PAGE_NOACCESS)):
            continue
        if (mbi.Protect & 0xFF) not in READABLE or mbi.Type == MEM_IMAGE:
            continue
        base, size = mbi.BaseAddress, mbi.RegionSize
        off = 0
        while off < size:
            n = min(CHUNK, size - off)
            blob = read_mem(h, base + off, n)
            if not blob:
                off += n
                continue
            m = len(blob) // 8 * 8
            if m >= 8:
                a = np.frombuffer(blob[:m], dtype=np.uint64)
                idx = np.flatnonzero((a >= lo) & (a < hi))
                if idx.size:
                    ok = np.isin(a[idx], vt_set)
                    for j in np.flatnonzero(ok):
                        pos = int(idx[j])
                        found[int(a[pos])].append(base + off + pos * 8)
            off += n
    return found


def cstr(h, addr, maxlen=96):
    b = read_mem(h, addr, maxlen)
    if not b:
        return None
    e = b.find(b'\x00')
    if e < 1:
        return None
    try:
        return b[:e].decode('utf-8') or None
    except UnicodeDecodeError:
        return None


def get_name(h, go_addr):
    b = read_mem(h, go_addr, NAME_OFF + 8)
    if not b or len(b) < NAME_OFF + 8:
        return None
    return cstr(h, struct.unpack_from('<Q', b, NAME_OFF)[0])


def parse_cre(name):
    """Cre_2biobeach_mifeng_lod0(Clone) / 4insect_heifeng -> (group, key, raw)"""
    n = re.sub(r'\(Clone\)$', '', name)
    n = re.sub(r'_(lod0|lodroot|body|normalwing|effwing|wing|Simplified)\b.*$', '', n, flags=re.I)
    m = re.match(r'^(?:\d+_)?Cre_(\d_?[a-z]+)_(.+)$', n, re.I)
    if m:
        return (m.group(1).lower().replace('_', ''), m.group(2).lower(), n)
    m = re.match(r'^(\d_?[a-z]+)_(.+)$', n, re.I)          # 4insect_heifeng / 4_insect_xxx
    if m:
        return (m.group(1).lower().replace('_', ''), m.group(2).lower(), n)
    m = re.match(r'^(?:\d+_)?Cre_(.+)$', n, re.I)
    if m:
        return ('', m.group(1).lower(), n)
    return None


# 精确映射（来自图鉴，优先生效）
ID2CN = {}
try:
    _p = data_path('id2cn.json')
    if os.path.exists(_p):
        ID2CN = json.load(open(_p, encoding='utf-8'))
except Exception:
    ID2CN = {}

CODEX = []
try:
    _p = data_path('codex.json')
    if os.path.exists(_p):
        CODEX = json.load(open(_p, encoding='utf-8'))
except Exception:
    CODEX = []
# 稀有度以游戏内图鉴（codex.json 的 稀有度 列）为准
CODEX_RANK = {r.get('id'): r.get('rank') for r in CODEX if r.get('id') and r.get('rank')}

ICON_DIR = os.path.join(HERE, 'icons')
if not os.path.isdir(ICON_DIR):
    ICON_DIR = os.path.join(RES, 'icons')
ICONS = {}
try:
    _p = os.path.join(ICON_DIR, 'index.json')
    if os.path.exists(_p):
        ICONS = json.load(open(_p, encoding='utf-8'))
except Exception:
    ICONS = {}

ID2AREA = {}
try:
    _p = data_path('id2area.json')
    if os.path.exists(_p):
        ID2AREA = json.load(open(_p, encoding='utf-8'))
except Exception:
    ID2AREA = {}


def display_name(grp, key, raw):
    if key in ID2CN:
        return ID2CN[key]
    if key in CATEGORY_CN:
        return CATEGORY_CN[key]
    gname = {'2biobeach': '海滩', '3fish': '鱼类', '4insect': '昆虫', '2mol': '软体'}.get(grp, '')
    cn = None
    for k, v in CN.items():
        if key == k:
            cn = v
            break
    if cn is None:
        for k, v in CN.items():
            if len(k) >= 4 and key.endswith(k):
                cn = v
                break
    label = cn or key
    return f'{label}' + (f'·{gname}' if gname else '')


# 类别级 ID（图鉴里是具体物种，这些是通用容器名，直接给常见档）
CATEGORY_IDS = {
    'xia': '白', 'shufu': '白', 'luo': '白', 'bei': '白', 'haixing': '白',
    'haidan': '白', 'pangxie': '白', 'jijuxie': '白', 'longxia': '金',
    'smallshadow': '白', 'mediumshadow': '白', 'bigshadow': '紫',
    'hugeshadow': '金', 'specialshadow': '金',
    'xuechong': '白', 'mifeng': '紫', 'hudie': '紫', 'qingting': '紫',
    'huangchong': '白', 'woniu': '白', 'tanglang': '紫', 'bihu': '白',
}

# 类别级中文名
CATEGORY_CN = {
    'xia': '虾', 'shufu': '鼠妇', 'luo': '螺', 'bei': '贝', 'haixing': '海星',
    'haidan': '海胆', 'pangxie': '螃蟹', 'jijuxie': '寄居蟹', 'longxia': '龙虾',
    'smallshadow': '小鱼影', 'mediumshadow': '中鱼影', 'bigshadow': '大鱼影',
    'hugeshadow': '巨鱼影', 'specialshadow': '特殊鱼影',
    'xuechong': '雪虫', 'mifeng': '蜜蜂', 'hudie': '蝴蝶', 'qingting': '蜻蜓',
    'huangchong': '蝗虫', 'woniu': '蜗牛', 'tanglang': '螳螂', 'bihu': '壁虎',
}


def rarity_of(key):
    """稀有度以游戏内图鉴数据（codex.json）为准"""
    if not key:
        return '?'
    k = str(key).lower()
    v = CODEX_RANK.get(k)
    if v:
        return v
    return '?'


# ==================== 配置 ====================
CFG_FILE = os.path.join(HERE, 'config.json')
DEFAULT_CFG = {
    'theme': 'dark',            # dark / light / clear
    'alpha': 0.96,
    'hotkey_enabled': True,
    'hotkey': {'type': 'key', 'vk': 0x2D, 'mods': 0},   # 默认 Insert
    'region': '全部',
    'tray': True,
    'admin': True,
    'pos': None,
    'size': None,
}

CFG = dict(DEFAULT_CFG)


def load_cfg():
    global CFG
    try:
        if os.path.exists(CFG_FILE):
            d = json.load(open(CFG_FILE, encoding='utf-8'))
            for k, v in d.items():
                if not k.startswith('_'):
                    CFG[k] = v
    except Exception:
        pass


def save_cfg():
    try:
        json.dump(CFG, open(CFG_FILE, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    except Exception:
        pass


load_cfg()


# ==================== 主题 ====================
THEMES = {
    'dark': {
        'bg': '#0d0f14', 'card': '#161a22', 'input': '#1c212b', 'line': '#252b36',
        'text': '#e6e9ef', 'muted': '#7a8494', 'dim': '#4d5563',
        'ok': '#34d399', 'bad': '#f87171', 'accent': '#a78bfa', 'accent_bg': '#2a2438', 'border': '#3a4252',
        'rowbg': '#0d0f14', 'title': '米谷助手',
    },
    'light': {
        'bg': '#f4f5f7', 'card': '#ffffff', 'input': '#eceef2', 'line': '#dfe3ea',
        'text': '#1a1d23', 'muted': '#6b7280', 'dim': '#9aa3b2',
        'ok': '#059669', 'bad': '#dc2626', 'accent': '#7c3aed', 'accent_bg': '#ede9fe', 'border': '#d3d8e2',
        'rowbg': '#f4f5f7', 'title': '米谷助手',
    },
    'clear': {
        'bg': '#0a0c11', 'card': '#12141b', 'input': '#0e1015', 'line': '#23242c',
        'text': '#f5f5fa', 'muted': '#a8a8b8', 'dim': '#6a6a7a',
        'ok': '#4ade80', 'bad': '#fb7185', 'accent': '#c4b5fd', 'accent_bg': '#2e2a3d', 'border': '#4a4a58',
        'rowbg': '#0e1015', 'title': '米谷助手',
    },
}
# 透明主题用颜色键透明：背景色像素完全透视，文字与卡片保持不透明
TRANS_KEY = '#010203'


# ==================== 历史记录 ====================
HIST_FILE = os.path.join(HERE, 'history.json')


class History:
    """记录每个物种的出现/消失事件"""

    def __init__(self, cap=800):
        self.cap = cap
        self.events = []          # [{t, name, rank, act, cnt}]
        self.stats = {}           # name -> {first, last, peak, rank, seen}
        self.dirty = False
        self.load()

    def load(self):
        try:
            if os.path.exists(HIST_FILE):
                d = json.load(open(HIST_FILE, encoding='utf-8'))
                self.events = d.get('events', [])[:self.cap]
                self.stats = d.get('stats', {})
        except Exception:
            pass

    def save(self):
        try:
            json.dump({'events': self.events[:self.cap], 'stats': self.stats},
                      open(HIST_FILE, 'w', encoding='utf-8'),
                      ensure_ascii=False, indent=1)
            self.dirty = False
        except Exception:
            pass

    def push(self, name, rank, act, cnt):
        now = time.time()
        ts = time.strftime('%H:%M:%S', time.localtime(now))
        self.events.insert(0, {'t': ts, 'ts': now, 'name': name, 'rank': rank,
                               'act': act, 'cnt': cnt})
        if len(self.events) > self.cap:
            del self.events[self.cap:]
        st = self.stats.setdefault(name, {'first': ts, 'last': ts, 'peak': 0,
                                          'rank': rank, 'seen': 0})
        st['last'] = ts
        st['rank'] = rank
        st['peak'] = max(st['peak'], cnt)
        st['seen'] = st.get('seen', 0) + 1
        self.dirty = True

    def top(self, n=60):
        """按出现次数排序的物种统计"""
        items = sorted(self.stats.items(), key=lambda kv: -kv[1].get('seen', 0))
        return items[:n]


# ==================== 全局热键 ====================
WM_HOTKEY = 0x0312
WM_XBUTTONDOWN = 0x020B
WH_MOUSE_LL = 14
XBUTTON1 = 0x0001
XBUTTON2 = 0x0002
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x1, 0x2, 0x4, 0x8
PM_REMOVE = 0x0001

# 常用键名 -> 虚拟键码
VK_NAMES = {
    'Insert': 0x2D, 'Delete': 0x2E, 'Home': 0x24, 'End': 0x23,
    'PageUp': 0x21, 'PageDown': 0x22, 'Pause': 0x13, 'ScrollLock': 0x91,
    'NumLock': 0x90, 'CapsLock': 0x14, 'Tab': 0x09, 'Space': 0x20,
    '`': 0xC0, '-': 0xBD, '=': 0xBB, '[': 0xDB, ']': 0xDD, '\\': 0xDC,
    ';': 0xBA, "'": 0xDE, ',': 0xBC, '.': 0xBE, '/': 0xBF,
}
for _i in range(1, 13):
    VK_NAMES['F%d' % _i] = 0x6F + _i
for _c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
    VK_NAMES[_c] = ord(_c)
for _d in '0123456789':
    VK_NAMES[_d] = ord(_d)

VK2NAME = {v: k for k, v in VK_NAMES.items()}


class MSG(ctypes.Structure):
    _fields_ = [('hwnd', ctypes.c_void_p), ('message', wt.UINT),
                ('wParam', ctypes.c_size_t), ('lParam', ctypes.c_ssize_t),
                ('time', wt.DWORD), ('pt_x', wt.LONG), ('pt_y', wt.LONG),
                ('lPrivate', wt.DWORD)]


class POINT(ctypes.Structure):
    _fields_ = [('x', wt.LONG), ('y', wt.LONG)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [('pt', POINT), ('mouseData', wt.DWORD), ('flags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


_HK = {'id': None, 'hook': None, 'thread': None, 'proc': None, 'btn': None}


def _unregister_hotkey():
    try:
        if _HK.get('stop'):
            _HK['stop'].set()
    except Exception:
        pass
    try:
        if _HK.get('id') is not None:
            ctypes.windll.user32.UnregisterHotKey(None, _HK['id'])
    except Exception:
        pass
    _HK['id'] = None
    try:
        if _HK.get('hook'):
            ctypes.windll.user32.UnhookWindowsHookEx(_HK['hook'])
    except Exception:
        pass
    _HK['hook'] = None


def register_hotkey(spec, callback):
    """spec: {'type':'key','vk':45,'mods':0} 或 {'type':'mouse','button':'x1'}
    键盘热键在独立线程注册，用 GetMessage 接收（主线程的消息会被 tk 吃掉）"""
    _unregister_hotkey()
    if not spec:
        return False
    t = spec.get('type')
    if t == 'key':
        vk = int(spec.get('vk') or 0)
        mods = int(spec.get('mods') or 0)
        if not vk:
            return False
        _HK['spec'] = spec

        if _HK.get('stop'):
            try:
                _HK['stop'].set()
            except Exception:
                pass
        _HK['stop'] = threading.Event()
        stop_ev = _HK['stop']

        def run():
            u = ctypes.windll.user32
            u.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
            u.RegisterHotKey.restype = wt.BOOL
            ok = u.RegisterHotKey(None, 1, mods, vk)
            _HK['ok'] = bool(ok)
            if not ok:
                return
            _HK['id'] = 1
            msg = MSG()
            while not stop_ev.is_set():
                # 用 PeekMessage 轮询，避免 GetMessage 阻塞无法退出
                got = u.PeekMessageW(ctypes.byref(msg), None,
                                     WM_HOTKEY, WM_HOTKEY, PM_REMOVE)
                if got:
                    if msg.message == WM_HOTKEY and msg.wParam == 1:
                        try:
                            callback()
                        except Exception:
                            pass
                else:
                    time.sleep(0.03)
            u.UnregisterHotKey(None, 1)
            _HK['id'] = None

        th = threading.Thread(target=run, daemon=True)
        th.start()
        _HK['thread'] = th
        time.sleep(0.12)
        return bool(_HK.get('ok'))
    if t == 'mouse':
        btn = spec.get('button', 'x1')
        _HK['btn'] = btn
        return _start_mouse_hook(btn, callback)
    return False


def _start_mouse_hook(btn, callback):
    import threading
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                  ctypes.c_size_t, ctypes.c_ssize_t)
    want = XBUTTON1 if btn == 'x1' else XBUTTON2

    def proc(nCode, wParam, lParam):
        if nCode == 0 and wParam == WM_XBUTTONDOWN:
            try:
                info = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                if (info.mouseData >> 16) & 0xFFFF == want:
                    callback()
            except Exception:
                pass
        return u.CallNextHookEx(None, nCode, wParam, lParam)

    def run():
        p = HOOKPROC(proc)
        _HK['proc'] = p
        h = u.SetWindowsHookExW(WH_MOUSE_LL, p, None, 0)
        if not h:
            return
        _HK['hook'] = h
        msg = MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))
        u.UnhookWindowsHookEx(h)
        _HK['hook'] = None

    th = threading.Thread(target=run, daemon=True)
    th.start()
    _HK['thread'] = th
    return True


def poll_hotkey():
    """只取 WM_HOTKEY 消息，绝不碰其他消息（否则 tk 事件循环会卡死）"""
    hit = 0
    try:
        u = ctypes.windll.user32
        msg = MSG()
        # 限定消息范围：只收 WM_HOTKEY
        while u.PeekMessageW(ctypes.byref(msg), None,
                             WM_HOTKEY, WM_HOTKEY, PM_REMOVE):
            if msg.wParam == 1:
                hit += 1
    except Exception:
        pass
    return hit


def hotkey_label(spec):
    if not spec:
        return '未设置'
    if spec.get('type') == 'mouse':
        return '鼠标侧键1' if spec.get('button') == 'x1' else '鼠标侧键2'
    vk = int(spec.get('vk') or 0)
    return VK2NAME.get(vk, 'VK_%d' % vk)


# ==================== 窗口工具 ====================
def get_hwnd(tk_root):
    try:
        return ctypes.windll.user32.GetParent(tk_root.winfo_id()) or tk_root.winfo_id()
    except Exception:
        return tk_root.winfo_id()


def ensure_admin():
    """默认以管理员启动；非管理员时自提升"""
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return True
    except Exception:
        return True
    if '--no-elevate' in sys.argv:
        return False
    try:
        params = ' '.join(f'"{a}"' for a in sys.argv[1:] if a != '--no-elevate')
        exe = sys.executable
        script = os.path.abspath(__file__)
        if getattr(sys, 'frozen', False):
            ret = ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, params, None, 1)
        else:
            ret = ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe,
                                                     f'"{script}" {params}', None, 1)
        return ret > 32
    except Exception:
        return False


def main():
    preview = '--preview' in sys.argv
    selftest = '--selftest' in sys.argv
    state = {'known': None, 'events': [], 'go_vt': None, 'last': 0, 'after': None,
             'scroll_live': 0, 'scroll_hist': 0, 'codex_scroll': 0,
             'meta': (0, 0, 0), 'prev_render': None}

    # 管理员自提升（默认开启）
    if CFG.get('admin', True) and not preview and not selftest:
        try:
            is_adm = ctypes.windll.shell32.IsUserAnAdmin()
        except Exception:
            is_adm = True
        if not is_adm and '--no-elevate' not in sys.argv:
            if ensure_admin():
                return 0          # 已在新进程里重启
            # 提升被拒绝 → 以普通权限继续，后面 OpenProcess 会提示

    pid = find_pid()
    if pid is None and not preview:
        print("找不到 PetitPlanet.exe")
        return 1
    h = None
    vt = None
    if not preview:
        print(f"[1] PID={pid}")
        h = k32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            print("    [!] 需要管理员")
            return 2
        # vtable 只在 Hub 读取失败时兜底用，延迟到需要时再建

    # Hub 数据后台预加载：与 Tk 界面构建并行，窗口出现时数据基本就绪
    if not preview and hubr is not None:
        state['hub_loading'] = True
        _ht0 = time.time()

        def _hub_preload():
            try:
                g = hubr.Game(pid)
                state['hub'] = g
                state['gcodex'] = g.codex
                state['hub_err'] = None
                try:
                    print('[hub] loaded in %.2fs' % (time.time() - _ht0), flush=True)
                except Exception:
                    pass
                state['codex_refresh_pending'] = True
            except Exception as e:
                state['hub_err'] = repr(e)
                state['hub_dead'] = True
                try:
                    print('[hub] failed: %r' % (e,), flush=True)
                except Exception:
                    pass
            finally:
                state['hub_loading'] = False

        threading.Thread(target=_hub_preload, daemon=True).start()

    import tkinter as tk
    from tkinter import ttk

    # ttk 深色适配（每次 rebuild 都会重配）
    def style_ttk(t):
        st = ttk.Style()
        try:
            st.theme_use('clam')
        except Exception:
            pass
        st.configure('TCombobox',
                     fieldbackground=t['card'], background=t['card'],
                     foreground=t['text'], arrowcolor=t['muted'],
                     bordercolor=t['border'], lightcolor=t['border'],
                     darkcolor=t['border'], insertcolor=t['text'],
                     selectbackground=t['card'], selectforeground=t['text'],
                     relief='flat', borderwidth=1, padding=2)
        st.map('TCombobox',
               fieldbackground=[('readonly', t['card']), ('active', t['card'])],
               background=[('readonly', t['card']), ('active', t['card'])],
               foreground=[('readonly', t['text'])],
               bordercolor=[('focus', t['accent']), ('!focus', t['border'])],
               lightcolor=[('focus', t['accent']), ('!focus', t['border'])],
               darkcolor=[('focus', t['accent']), ('!focus', t['border'])],
               arrowcolor=[('active', t['accent']), ('!active', t['muted'])])
        for opt, val in (
            ('*TCombobox*Listbox.background', t['card']),
            ('*TCombobox*Listbox.foreground', t['text']),
            ('*TCombobox*Listbox.selectBackground', t['accent_bg']),
            ('*TCombobox*Listbox.selectForeground', t['accent']),
            ('*TCombobox*Listbox.borderWidth', 0),
        ):
            try:
                root.option_add(opt, val)
            except Exception:
                pass

    print(f"[3] 稀有度 {len(CODEX_RANK)} 条 / 中文名 {len(ID2CN)} 条 / 地区 {len(ID2AREA)} 条")
    if not CODEX_RANK:
        print("    [!] codex.json 未加载或为空")

    HIST = History()

    root = tk.Tk()
    root.title("米谷助手")
    root.attributes('-topmost', True)
    root.overrideredirect(True)
    W, H = 430, 660
    if CFG.get('size'):
        try:
            W, H = int(CFG['size'][0]), int(CFG['size'][1])
            W = max(340, W)
            H = max(320, H)
        except Exception:
            W, H = 430, 660
    if CFG.get('pos'):
        px, py = CFG['pos']
    else:
        px, py = max(0, root.winfo_screenwidth() - W - 60), 80
    root.geometry(f"{W}x{H}+{px}+{py}")

    # 全局去掉默认边框（Label 默认 bd=2，会画白边）
    for _pat in ('*Label.borderWidth', '*Label.highlightThickness',
                 '*Checkbutton.borderWidth', '*Checkbutton.highlightThickness',
                 '*Radiobutton.borderWidth', '*Radiobutton.highlightThickness',
                 '*Scale.borderWidth', '*Scale.highlightThickness',
                 '*Frame.borderWidth', '*Frame.highlightThickness',
                 '*Canvas.borderWidth', '*Entry.borderWidth',
                 '*Combobox.borderWidth'):
        try:
            root.option_add(_pat, 0)
        except Exception:
            pass

    U = {}                      # 控件引用
    T = {}                      # 当前主题
    # ---------- 圆角 ----------
    def apply_round(radius=14):
        try:
            root.update_idletasks()
            hwnd = get_hwnd(root)
            ww, hh = root.winfo_width(), root.winfo_height()
            r = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, ww + 1, hh + 1, radius, radius)
            ctypes.windll.user32.SetWindowRgn(hwnd, r, True)
        except Exception:
            pass

    # ---------- 拖动 ----------
    def start_move(e):
        root._dx, root._dy = e.x_root - root.winfo_x(), e.y_root - root.winfo_y()

    def do_move(e):
        nx, ny = e.x_root - root._dx, e.y_root - root._dy
        root.geometry(f"+{nx}+{ny}")
        CFG['pos'] = [nx, ny]

    def on_release(e):
        save_cfg()

    # ---------- 主题 ----------
    def _hex2rgb(h):
        h = h.lstrip('#')
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

    def _mix(c1, c2, t):
        """c1 为基础（黑），c2 为目标，t=0→c1, t=1→c2"""
        t = max(0.0, min(1.0, t))
        r1, g1, b1 = _hex2rgb(c1)
        r2, g2, b2 = _hex2rgb(c2)
        return '#%02x%02x%02x' % (int(r1 + (r2 - r1) * t),
                                  int(g1 + (g2 - g1) * t),
                                  int(b1 + (b2 - b1) * t))

    def theme():
        return dict(THEMES.get(CFG.get('theme', 'dark'), THEMES['dark']))

    def apply_alpha():
        """整窗半透明（回到稳定版本，不做颜色键透视）"""
        try:
            root.attributes('-transparentcolor', '')
        except Exception:
            pass
        a = CFG.get('alpha', 0.96)
        if CFG.get('theme') == 'clear':
            a = min(a, 0.72)
        try:
            root.attributes('-alpha', a)
        except Exception:
            pass

    # ---------- 构建/重建 UI ----------
    def rebuild():
        cur_tab = U.get('tab', 'live')
        # 停掉旧的刷新循环，避免重复调度
        if state.get('after'):
            try:
                root.after_cancel(state['after'])
            except Exception:
                pass
            state['after'] = None
        for w in root.winfo_children():
            w.destroy()
        U.clear()
        T.clear()
        T.update(theme())
        root.configure(bg=T['bg'], bd=0, highlightthickness=0)
        style_ttk(T)
        apply_alpha()
        build_ui()
        apply_round()
        show_tab(cur_tab)
        # 立即用上次数据重绘，避免切换主题时列表空白
        if state.get('known') is not None:
            _m = state.get('meta', (0, 0, 0))
            render_list(state['known'], sum(state['known'].values()),
                        _m[0], _m[1], _m[2], state.get('prev_render'))
        state['after'] = root.after(700, tick)

    # ---------- 页签切换 ----------
    def _ensure_page(name):
        """按需构建页签内容（首次进入才建）"""
        built = U.get('page_built')
        if built is None or name in built:
            return
        fn = (U.get('page_builders') or {}).get(name)
        page = (U.get('pages') or {}).get(name)
        if fn is None or page is None:
            return
        built.add(name)
        fn(page)

    def show_tab(name):
        U['tab'] = name
        _ensure_page(name)
        for k, f in U['pages'].items():
            if k == name:
                f.pack(fill='both', expand=True, padx=12, pady=(6, 2))
            else:
                f.pack_forget()
        for k, b in U['tabbtns'].items():
            on = (k == name)
            b.config(bg=T['accent_bg'] if on else T['bg'],
                     fg=T['accent'] if on else T['muted'])
        if name == 'hist':
            refresh_hist()
        elif name == 'codex':
            refresh_codex()

    def refresh_hist():
        if 'hist_box' not in U:
            return
        box = U['hist_box']
        for w in box.winfo_children():
            w.destroy()
        flt = U['hist_filter'].get()
        rows = [ev for ev in HIST.events
                if flt == '全部' or ev.get('rank') == flt]
        total = len(rows)
        per = 16
        off = min(state.get('scroll_hist', 0), max(0, total - per))
        state['scroll_hist'] = max(0, off)
        for ev in rows[off:off + per]:
            row = tk.Frame(box, bg=T['rowbg'])
            row.pack(fill='x')
            col = rcol(ev.get('rank'), CFG.get('theme', 'dark'))
            up_ = ev['act'] == '＋'
            tk.Label(row, text=ev['t'], bg=T['rowbg'], fg=T['dim'],
                     font=('Consolas', 8)).pack(side='left')
            tk.Label(row, text=ev['act'], bg=T['rowbg'],
                     fg=T['ok'] if up_ else T['bad'],
                     font=('Microsoft YaHei', 8, 'bold')).pack(side='left', padx=(6, 4))
            tk.Label(row, text=ev['name'], bg=T['rowbg'], fg=col,
                     font=('Microsoft YaHei', 9), anchor='w').pack(side='left', fill='x', expand=True)
            tk.Label(row, text=ev.get('rank', ''), bg=T['rowbg'], fg=col,
                     font=('Microsoft YaHei', 8, 'bold')).pack(side='right')
            tk.Label(row, text=f"×{ev.get('cnt', 0)}", bg=T['rowbg'], fg=T['muted'],
                     font=('Consolas', 8)).pack(side='right', padx=(0, 6))
        if not total:
            tk.Label(box, text='暂无记录', bg=T['bg'], fg=T['dim'],
                     font=('Microsoft YaHei', 9)).pack(pady=30)
        elif 'hist_pos' in U:
            U['hist_pos'].config(text=f'{off + 1}-{min(off + per, total)} / {total}')

    # ---------- 构建主体 ----------
    def build_ui():
        # 铺满的底层背景（防止 Tk 默认浅灰透出）
        bgf = tk.Frame(root, bg=T['bg'], bd=0, highlightthickness=0)
        bgf.place(x=0, y=0, relwidth=1, relheight=1)
        bgf.lower()
        U['bgframe'] = bgf

        # 标题栏
        tbar = tk.Frame(root, bg=T['bg'], height=44)
        tbar.pack(fill='x')
        tbar.pack_propagate(False)
        logo = tk.Label(tbar, text='◈', bg=T['bg'], fg=T['accent'],
                        font=('Microsoft YaHei', 13, 'bold'))
        logo.pack(side='left', padx=(14, 6))
        ttl = tk.Label(tbar, text='米谷助手', bg=T['bg'], fg=T['text'],
                       font=('Microsoft YaHei', 11, 'bold'))
        ttl.pack(side='left')

        # ---- 悬停提示 ----
        tip = {'win': None}

        def show_tip(widget, text):
            hide_tip()
            try:
                x = widget.winfo_rootx() - 6
                y = widget.winfo_rooty() + widget.winfo_height() + 4
            except Exception:
                return
            w = tk.Toplevel(root)
            w.overrideredirect(True)
            try:
                w.wm_title('')
            except Exception:
                pass
            try:
                w.wm_attributes('-toolwindow', True)
            except Exception:
                pass
            w.attributes('-topmost', True)
            try:
                w.attributes('-alpha', 0.96)
            except Exception:
                pass
            w.configure(bg=T['border'])
            tk.Label(w, text=text, bg=T['card'], fg=T['text'],
                     font=('Microsoft YaHei', 8), padx=7, pady=3).pack(padx=1, pady=1)
            w.update_idletasks()
            need = w.winfo_width()
            if x + need > root.winfo_screenwidth():
                x = root.winfo_screenwidth() - need - 8
            w.geometry(f'+{max(0, x)}+{y}')
            tip['win'] = w

        def hide_tip(e=None):
            if tip['win'] is not None:
                try:
                    tip['win'].destroy()
                except Exception:
                    pass
                tip['win'] = None

        def bind_tip(widget, text):
            widget.bind('<Enter>', lambda e: show_tip(widget, text), add='+')
            widget.bind('<Leave>', lambda e: hide_tip(), add='+')
            widget.bind('<Button-1>', lambda e: hide_tip(), add='+')

        close = tk.Label(tbar, text='✕', bg=T['bg'], fg=T['dim'],
                         font=('Microsoft YaHei', 11), cursor='hand2', padx=12)
        close.pack(side='right')
        close.bind('<Button-1>', lambda e: on_close())
        close.bind('<Enter>', lambda e: close.config(fg=T['bad']), add='+')
        close.bind('<Leave>', lambda e: close.config(fg=T['dim']), add='+')

        mini = tk.Label(tbar, text='—', bg=T['bg'], fg=T['dim'],
                        font=('Microsoft YaHei', 11), cursor='hand2', padx=8)
        mini.pack(side='right')
        mini.bind('<Button-1>', lambda e: to_tray())
        mini.bind('<Enter>', lambda e: mini.config(fg=T['text']), add='+')
        mini.bind('<Leave>', lambda e: mini.config(fg=T['dim']), add='+')

        pin = tk.Label(tbar, text='◉', bg=T['bg'],
                       fg=T['accent'] if root.attributes('-topmost') else T['dim'],
                       font=('Microsoft YaHei', 9), cursor='hand2', padx=8)
        pin.pack(side='right')

        def toggle_top(e=None):
            v = not bool(root.attributes('-topmost'))
            root.attributes('-topmost', v)
            pin.config(fg=T['accent'] if v else T['dim'])

        pin.bind('<Button-1>', toggle_top)
        pin.bind('<Enter>', lambda e: pin.config(bg=T['card']), add='+')
        pin.bind('<Leave>', lambda e: pin.config(bg=T['bg']), add='+')

        bind_tip(pin, '置顶：让窗口始终显示在游戏画面之上')
        bind_tip(mini, '最小化到托盘')
        bind_tip(close, '关闭')

        for w in (tbar, logo, ttl):
            w.bind('<Button-1>', start_move)
            w.bind('<B1-Motion>', do_move)
            w.bind('<ButtonRelease-1>', on_release)

        # 页签
        tabbar = tk.Frame(root, bg=T['bg'])
        tabbar.pack(fill='x', padx=12, pady=(0, 2))
        U['tabbtns'] = {}
        for key, label in (('live', '实时'), ('hist', '历史'), ('codex', '图鉴'), ('pos', '位置'), ('cfg', '设置')):
            b = tk.Label(tabbar, text=label, bg=T['bg'], fg=T['muted'],
                         font=('Microsoft YaHei', 9), padx=14, pady=4, cursor='hand2')
            b.pack(side='left', padx=(0, 4))
            b.bind('<Button-1>', lambda e, k=key: show_tab(k))
            U['tabbtns'][key] = b

        tk.Frame(root, bg=T['line'], height=1).pack(fill='x', padx=12)

        U['pages'] = {}
        pages = tk.Frame(root, bg=T['bg'])
        pages.pack(fill='both', expand=True)
        for key in ('live', 'hist', 'codex', 'pos', 'cfg'):
            U['pages'][key] = tk.Frame(pages, bg=T['bg'])

        U['page_built'] = set()
        U['page_builders'] = {'live': build_live, 'hist': build_hist, 'codex': build_codex,
                              'pos': build_pos, 'cfg': build_cfg}

        # 底部
        tk.Frame(root, bg=T['line'], height=1).pack(fill='x', padx=12)
        stat = tk.Label(root, text='正在扫描内存…', bg=T['bg'], fg=T['dim'],
                        font=('Microsoft YaHei', 7), anchor='w')
        stat.pack(fill='x', padx=14, pady=(4, 7))
        U['stat'] = stat

        # ---------- 拖动边缘缩放 ----------
        def _rs_press(e, mode):
            try:
                root._rs = (root.winfo_x(), root.winfo_y(), root.winfo_width(), root.winfo_height(),
                            e.x_root, e.y_root, mode)
            except Exception:
                root._rs = None

        def _rs_motion(e):
            st = getattr(root, '_rs', None)
            if not st:
                return
            x, y, w0, h0, mx, my, mode = st
            dx = e.x_root - mx; dy = e.y_root - my
            nw, nh, nx, ny = w0, h0, x, y
            if 'e' in mode:
                nw = min(1600, max(360, w0 + dx))
            if 's' in mode:
                nh = min(1400, max(400, h0 + dy))
            if 'w' in mode:
                nw = min(1600, max(360, w0 - dx)); nx = x + (w0 - nw)
            if 'n' in mode:
                nh = min(1400, max(400, h0 - dy)); ny = y + (h0 - nh)
            try:
                hwnd = get_hwnd(root)
                ctypes.windll.user32.SetWindowPos(hwnd, 0, nx, ny, nw, nh, 0x0004 | 0x0010)
            except Exception:
                pass

        def _rs_release(e):
            if not getattr(root, '_rs', None):
                return
            root._rs = None
            try:
                nw = root.winfo_width(); nh = root.winfo_height()
                CFG['size'] = [nw, nh]
                CFG['pos'] = [root.winfo_x(), root.winfo_y()]
                save_cfg()
                apply_round()
                if 'sz_w' in U: U['sz_w'].set(str(nw))
                if 'sz_h' in U: U['sz_h'].set(str(nh))
            except Exception:
                pass

        def _mk_edge(kw, mode, cursor):
            try:
                f = tk.Frame(root, bg=T['border'], cursor=cursor, bd=0, highlightthickness=0)
            except Exception:
                f = tk.Frame(root, bg=T['border'], bd=0, highlightthickness=0)
            f.place(**kw)
            f.lift()
            f.bind('<ButtonPress-1>', lambda e: _rs_press(e, mode))
            f.bind('<B1-Motion>', _rs_motion)
            f.bind('<ButtonRelease-1>', _rs_release)
            return f

        _mk_edge(dict(relx=0.0, rely=0.5, anchor='w', width=4, relheight=1.0), 'w', 'size_we')
        _mk_edge(dict(relx=1.0, rely=0.5, anchor='e', width=4, relheight=1.0), 'e', 'size_we')
        _mk_edge(dict(relx=0.5, rely=0.0, anchor='n', relwidth=1.0, height=4), 'n', 'size_ns')
        _mk_edge(dict(relx=0.5, rely=1.0, anchor='s', relwidth=1.0, height=4), 's', 'size_ns')
        _mk_edge(dict(x=0, y=0, anchor='nw', width=10, height=10), 'nw', 'size_nw_se')
        _mk_edge(dict(relx=1.0, y=0, anchor='ne', width=10, height=10), 'ne', 'size_ne_sw')
        _mk_edge(dict(x=0, rely=1.0, anchor='sw', width=10, height=10), 'sw', 'size_ne_sw')
        _mk_edge(dict(relx=1.0, rely=1.0, anchor='se', width=10, height=10), 'se', 'size_nw_se')



    # ---------- 实时页 ----------
    def build_live(p):
        cards = tk.Frame(p, bg=T['bg'])
        cards.pack(fill='x', pady=(2, 8))

        def mk_card(parent, title, color, last=False):
            f = tk.Frame(parent, bg=T['card'], highlightbackground=T['border'],
                         highlightthickness=1)
            f.pack(side='left', fill='x', expand=True,
                   padx=(0, 0 if last else 6))
            val = tk.Label(f, text='—', bg=T['card'], fg=color,
                           font=('Consolas', 16, 'bold'))
            val.pack(anchor='w', padx=10, pady=(6, 0))
            tk.Label(f, text=title, bg=T['card'], fg=T['muted'],
                     font=('Microsoft YaHei', 8)).pack(anchor='w', padx=10, pady=(0, 6))
            return val

        U['v_live'] = mk_card(cards, '在场生物', T['text'])
        U['v_kind'] = mk_card(cards, '物种数', T['accent'])
        U['v_show'] = mk_card(cards, '显示中', T['ok'], last=True)
        # 点一下切换排序方式
        _sort_names = ['稀有度', '数量', '名称']
        U['sort_lbl'] = tk.Label(cards, text='', bg=T['bg'], fg=T['dim'],
                                 font=('Microsoft YaHei', 7))

        def cycle_sort(e=None):
            state['sort_mode'] = (state.get('sort_mode', 0) + 1) % 3
            U['sort_lbl'].config(text='排序：' + _sort_names[state['sort_mode']])
            if state.get('known') is not None:
                _m = state.get('meta', (0, 0, 0))
                render_list(state['known'], sum(state['known'].values()),
                            _m[0], _m[1], _m[2], state.get('prev_render'))

        for _w in (U['v_show'].master, U['v_show']):
            try:
                _w.configure(cursor='hand2')
                _w.bind('<Button-1>', cycle_sort)
            except Exception:
                pass

        # 搜索
        sbar = tk.Frame(p, bg=T['input'], height=32, highlightbackground=T['border'],
                        highlightthickness=1)
        sbar.pack(fill='x')
        sbar.pack_propagate(False)
        tk.Label(sbar, text='⌕', bg=T['input'], fg=T['dim'],
                 font=('Microsoft YaHei', 12)).pack(side='left', padx=(9, 4))
        U['search'] = tk.StringVar()
        e = tk.Entry(sbar, textvariable=U['search'], bg=T['input'], fg=T['text'],
                     insertbackground=T['accent'], relief='flat', bd=0,
                     font=('Microsoft YaHei', 9))
        e.pack(side='left', fill='both', expand=True, pady=6)
        e.bind('<Escape>', lambda ev: U['search'].set(''))
        tk.Label(sbar, text='ESC', bg=T['input'], fg=T['dim'],
                 font=('Microsoft YaHei', 7)).pack(side='right', padx=8)

        # 筛选
        fbar = tk.Frame(p, bg=T['bg'])
        fbar.pack(fill='x', pady=(8, 6))
        U['filter'] = {'rank': '全部'}
        U['buttons'] = []

        def mk_rank_btn(parent, text, val):
            def cmd():
                U['filter']['rank'] = val
                for b, v in U['buttons']:
                    on = (v == val)
                    b.config(bg=T['accent_bg'] if on else T['card'],
                             fg=T['accent'] if on else T['muted'])
            b = tk.Label(parent, text=text, bg=T['card'], fg=T['muted'],
                         font=('Microsoft YaHei', 8), padx=10, pady=3, cursor='hand2',
                         highlightbackground=T['border'], highlightthickness=1)
            b.pack(side='left', padx=(0, 4))
            b.bind('<Button-1>', lambda e: cmd())
            return (b, val)

        for label, val in (('全部', '全部'), ('金', '金'), ('紫', '紫'), ('白', '白')):
            U['buttons'].append(mk_rank_btn(fbar, label, val))
        U['buttons'][0][0].config(bg=T['accent_bg'], fg=T['accent'])

        # 区域下拉
        regions = ['全部'] + sorted({v for v in ID2AREA.values() if v})
        U['region'] = tk.StringVar(value=CFG.get('region', '全部'))
        cb = ttk.Combobox(fbar, textvariable=U['region'], values=regions,
                          width=9, state='readonly', font=('Microsoft YaHei', 8))
        cb.pack(side='right')
        cb.bind('<<ComboboxSelected>>', lambda e: (CFG.update(region=U['region'].get()), save_cfg()))
        cb.bind('<MouseWheel>', lambda e: 'break')

        # 列表
        body = tk.Frame(p, bg=T['rowbg'])
        body.pack(fill='both', expand=True, pady=(0, 2))
        U['live_body'] = body
        U['ROWS'] = []
        def _make_row():
            r = tk.Frame(body, bg=T['rowbg'], height=25)
            r.pack_propagate(False)
            bar = tk.Frame(r, bg=T['dim'], width=2)
            bar.pack(side='left', fill='y', pady=5)
            rar = tk.Label(r, text='', bg=T['rowbg'], fg=T['dim'],
                           font=('Microsoft YaHei', 8, 'bold'), width=2, anchor='w')
            rar.pack(side='left', padx=(7, 0))
            nm = tk.Label(r, text='', bg=T['rowbg'], fg=T['text'],
                          font=('Microsoft YaHei', 9), anchor='w')
            nm.pack(side='left', fill='x', expand=True, padx=(4, 0))
            num = tk.Label(r, text='', bg=T['rowbg'], fg=T['dim'], font=('Consolas', 9))
            num.pack(side='right', padx=(0, 2))
            idx = len(U['ROWS'])
            r.configure(cursor='hand2')
            for _w in (r, bar, rar, nm, num):
                _w.bind('<Button-1>', lambda e, i=idx: jump_to_pos(i))
                _w.bind('<Button-3>', lambda e, i=idx: show_detail(i))
            U['ROWS'].append((r, bar, rar, nm, num))
        U['make_row'] = _make_row
        for _ in range(22):
            _make_row()

    # ---------- 历史页 ----------
    def build_hist(p):
        top = tk.Frame(p, bg=T['bg'])
        top.pack(fill='x', pady=(2, 6))
        U['hist_filter'] = tk.StringVar(value='全部')
        cb = ttk.Combobox(top, textvariable=U['hist_filter'],
                          values=['全部', '金', '紫', '白'], width=6,
                          state='readonly', font=('Microsoft YaHei', 8))
        cb.pack(side='left')
        cb.bind('<<ComboboxSelected>>', lambda e: refresh_hist())

        def clear():
            HIST.events.clear()
            HIST.stats.clear()
            HIST.save()
            refresh_hist()
        cl = tk.Label(top, text='清空', bg=T['card'], fg=T['muted'],
                      font=('Microsoft YaHei', 8), padx=10, pady=3, cursor='hand2',
                      highlightbackground=T['border'], highlightthickness=1)
        cl.pack(side='right')
        cl.bind('<Button-1>', lambda e: clear())

        def export():
            try:
                fn = os.path.join(HERE, time.strftime('history_%Y%m%d_%H%M%S.csv'))
                with open(fn, 'w', encoding='utf-8-sig') as f:
                    f.write('时间,动作,名称,稀有度,数量\n')
                    for ev in HIST.events:
                        f.write(f"{ev['t']},{ev['act']},{ev['name']},"
                                f"{ev.get('rank','')},{ev.get('cnt',0)}\n")
            except Exception:
                pass
        ex = tk.Label(top, text='导出CSV', bg=T['card'], fg=T['muted'],
                      font=('Microsoft YaHei', 8), padx=10, pady=3, cursor='hand2',
                      highlightbackground=T['border'], highlightthickness=1)
        ex.pack(side='right', padx=(0, 6))
        ex.bind('<Button-1>', lambda e: export())

        U['hist_box'] = tk.Frame(p, bg=T['rowbg'])
        U['hist_box'].pack(fill='both', expand=True)

    # ---------- 图鉴页 ----------
    _ICON_CACHE = {}

    def _icon_photo(key, size=84):
        """加载并缓存图标"""
        tag = (key, size)
        if tag in _ICON_CACHE:
            return _ICON_CACHE[tag]
        fn = ICONS.get(key)
        if not fn:
            return None
        path = os.path.join(ICON_DIR, 'Texture2D', fn)
        if not os.path.exists(path):
            path = os.path.join(ICON_DIR, fn)
        if not os.path.exists(path):
            return None
        try:
            from PIL import Image, ImageTk
            im = Image.open(path).convert('RGBA')
            im = im.resize((size, size), Image.LANCZOS)
            ph = ImageTk.PhotoImage(im)
            _ICON_CACHE[tag] = ph
            return ph
        except Exception:
            return None

    _PLACE_CACHE = {}

    def _placeholder_photo(ch, size=84):
        """没有官方图标时，用名字首字生成占位图"""
        tag = (ch, size)
        if tag in _PLACE_CACHE:
            return _PLACE_CACHE[tag]
        try:
            from PIL import Image, ImageDraw, ImageFont
            pad = max(2, size // 24)
            im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle((pad, pad, size - pad, size - pad),
                                radius=max(6, size // 8), outline=(96, 105, 122, 255),
                                width=max(1, size // 42))
            fs = int(size * 0.52)
            font = None
            for fp in (r'C:\Windows\Fonts\msyhbd.ttc', r'C:\Windows\Fonts\msyh.ttc',
                       r'C:\Windows\Fonts\simhei.ttf'):
                try:
                    font = ImageFont.truetype(fp, fs)
                    break
                except Exception:
                    continue
            if font is None:
                font = ImageFont.load_default()
            bb = d.textbbox((0, 0), ch, font=font)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            d.text(((size - tw) / 2 - bb[0], (size - th) / 2 - bb[1]), ch,
                   font=font, fill=(139, 147, 163, 255))
            from PIL import ImageTk
            ph = ImageTk.PhotoImage(im)
            _PLACE_CACHE[tag] = ph
            return ph
        except Exception:
            return None

    def build_codex(p):
        # ── 搜索栏 ──
        sbar = tk.Frame(p, bg=T['input'], height=32,
                        highlightbackground=T['border'], highlightthickness=1)
        sbar.pack(fill='x', pady=(2, 6))
        sbar.pack_propagate(False)
        tk.Label(sbar, text='⌕', bg=T['input'], fg=T['dim'],
                 font=('Microsoft YaHei', 12)).pack(side='left', padx=(9, 4))
        U['codex_search'] = tk.StringVar()
        ent = tk.Entry(sbar, textvariable=U['codex_search'], bg=T['input'], fg=T['text'],
                       insertbackground=T['accent'], relief='flat', bd=0,
                       font=('Microsoft YaHei', 9))
        ent.pack(side='left', fill='both', expand=True, pady=6)
        ent.bind('<KeyRelease>', lambda e: refresh_codex())
        ent.bind('<Escape>', lambda e: (U['codex_search'].set(''), refresh_codex()))

        # ── 解锁筛选 ──
        top = tk.Frame(p, bg=T['bg'])
        top.pack(fill='x', pady=(0, 4))

        tk.Label(top, text='图鉴', bg=T['bg'], fg=T['dim'],
                 font=('Microsoft YaHei', 7)).pack(side='left', padx=(0, 5))
        U['codex_unlock'] = tk.StringVar(value='全部')
        cb = ttk.Combobox(top, textvariable=U['codex_unlock'],
                          values=['全部', '已解锁', '未解锁'],
                          width=8, state='readonly', font=('Microsoft YaHei', 8))
        cb.pack(side='left')
        cb.bind('<<ComboboxSelected>>', lambda e: refresh_codex())
        cb.bind('<MouseWheel>', lambda e: 'break')   # 防止滚轮误改选项

        U['codex_pos'] = tk.Label(top, text='', bg=T['bg'], fg=T['dim'],
                                  font=('Consolas', 7))
        U['codex_pos'].pack(side='right')

        # ── 4 个属性筛选（每个带小标题）──
        frow = tk.Frame(p, bg=T['bg'])
        frow.pack(fill='x', pady=(0, 6))

        def _vals(key):
            vs = sorted({(r.get(key) or '').strip() for r in CODEX if (r.get(key) or '').strip()})
            return ['全部'] + vs

        U['codex_filters'] = {}
        for key, hint in (('region', '地区'), ('season', '季节'),
                          ('time', '时间'), ('weather', '天气')):
            col = tk.Frame(frow, bg=T['bg'])
            col.pack(side='left', fill='x', expand=True, padx=(0, 3))
            tk.Label(col, text=hint, bg=T['bg'], fg=T['dim'],
                     font=('Microsoft YaHei', 7), anchor='w').pack(fill='x')
            var = tk.StringVar(value='全部')
            bx = ttk.Combobox(col, textvariable=var, values=_vals(key),
                              width=6, state='readonly', font=('Microsoft YaHei', 7))
            bx.pack(fill='x')
            bx.bind('<<ComboboxSelected>>', lambda e: refresh_codex())
            bx.bind('<MouseWheel>', lambda e: 'break')   # 防止滚轮误改选项
            U['codex_filters'][key] = var

        # ── Canvas 连续滚动 ──
        wrap = tk.Frame(p, bg=T['bg'])
        wrap.pack(fill='both', expand=True)
        canv = tk.Canvas(wrap, bg=T['bg'], highlightthickness=0, bd=0,
                         yscrollincrement=56)
        canv.pack(fill='both', expand=True)
        inner = tk.Frame(canv, bg=T['bg'])
        win = canv.create_window((0, 0), window=inner, anchor='nw')

        U['codex_canvas'] = canv
        U['codex_inner'] = inner
        U['codex_win'] = win

        def cw(e):
            _codex_wheel(e.delta)
            return 'break'
        canv.bind('<MouseWheel>', cw)
        inner.bind('<MouseWheel>', cw)

        def on_conf(e):
            canv.configure(scrollregion=(0, 0, max(1, canv.winfo_width()),
                                         inner.winfo_reqheight()))
        inner.bind('<Configure>', on_conf)
        canv.bind('<Configure>', lambda e: canv.itemconfig(win, width=e.width))

    def _codex_wheel(delta):
        canv = U.get('codex_canvas')
        if canv is None:
            return
        steps = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
        canv.yview_scroll(steps, 'units')
        try:
            _codex_more()
        except Exception:
            pass

    CODEX_CHUNK = 72

    def _codex_update_pos():
        pos = U.get('codex_pos')
        if pos is None:
            return
        items = state.get('codex_items') or []
        total = len(items)
        if not total:
            pos.config(text='0 / 0')
            return
        gs = state.get('gcodex')
        if gs:
            seen = sum(1 for v in gs.values() if v.get('stars', 0) > 0)
            tip = f'共 {total} 种 · 图鉴已解锁 {seen} / {len(gs)}'
        else:
            _names = set(ID2CN.values())
            seen = len([n for n in HIST.stats if n in _names])
            tip = f'共 {total} 种 · 已发现 {seen}（历史记录）'
        rendered = min(state.get('codex_rendered', 0), total)
        tip += f' · 已加载 {rendered}/{total}'
        pos.config(text=tip)

    def _codex_add(limit=None):
        """往网格里追加下一批格子（滚动到底时懒加载）"""
        inner = U.get('codex_inner')
        if inner is None:
            return
        items = state.get('codex_items') or []
        start = state.get('codex_rendered', 0)
        end = len(items) if limit is None else min(len(items), start + limit)
        if start >= end:
            return
        for c in range(3):
            inner.grid_columnconfigure(c, weight=1, uniform='cell')
        for i in range(start, end):
            r = items[i]
            row_i, col_i = divmod(i, 3)
            col = rcol(r['rank'], CFG.get('theme', 'dark'))

            cell = tk.Frame(inner, bg=T['card'],
                            highlightbackground=T['border'], highlightthickness=1)
            cell.grid(row=row_i, column=col_i, padx=3, pady=3, sticky='nsew')
            state.setdefault('codex_cell_of', {})[r['name']] = cell

            ph = _icon_photo(r.get('id', ''), 84)
            holder = tk.Frame(cell, bg=T['card'], height=88, width=88)
            holder.pack(pady=(7, 3))
            holder.pack_propagate(False)
            if ph:
                lb = tk.Label(holder, image=ph, bg=T['card'])
                lb.pack(fill='both', expand=True)
                U.setdefault('icon_refs', []).append(ph)
            else:
                _phch = _placeholder_photo((r.get('name') or '?')[0], 84)
                if _phch is not None:
                    tk.Label(holder, image=_phch, bg=T['card']).pack(fill='both', expand=True)
                    U.setdefault('icon_refs', []).append(_phch)
                else:
                    tk.Label(holder, text='?', bg=T['card'], fg=T['dim'],
                             font=('Consolas', 18, 'bold')).pack(fill='both', expand=True)

            tk.Label(cell, text=r['name'], bg=T['card'], fg=col,
                     font=('Microsoft YaHei', 10, 'bold'), wraplength=118,
                     justify='center').pack(padx=2, pady=(0, 2))
            gs = state.get('gcodex')
            if gs is not None and hubr is not None:
                gcfg = hubr.KEY2CFG.get(r.get('id'))
                gi = gs.get(gcfg) if gcfg else None
                gst = gi.get('stars', 0) if gi else 0
                tk.Label(cell, text=(('★' * gst) if gst > 0 else '未解锁'), bg=T['card'],
                         fg='#fbbf24' if gst > 0 else T['dim'],
                         font=('Microsoft YaHei', 7)).pack(pady=(0, 3))
            else:
                tk.Label(cell, text='', bg=T['card'], font=('Microsoft YaHei', 7)).pack(pady=(0, 3))

            def _bind_rec(w, rr):
                try:
                    w.configure(cursor='hand2')
                    w.bind('<Button-1>', lambda e, r0=rr: show_codex_detail(r0))
                    w.bind('<MouseWheel>', lambda e: (_codex_wheel(e.delta), 'break')[1])
                except Exception:
                    pass
                for ch in w.winfo_children():
                    _bind_rec(ch, rr)
            _bind_rec(cell, r)

        state['codex_rendered'] = end
        inner.update_idletasks()
        canv = U.get('codex_canvas')
        if canv:
            canv.configure(scrollregion=(0, 0, max(1, canv.winfo_width()),
                                         inner.winfo_reqheight()))
        _codex_update_pos()

    def _codex_more():
        canv = U.get('codex_canvas')
        items = state.get('codex_items') or []
        if canv is None:
            return
        if state.get('codex_rendered', 0) >= len(items):
            return
        try:
            y0, y1 = canv.yview()
        except Exception:
            return
        if y1 >= 0.999:
            _codex_add(CODEX_CHUNK)

    def refresh_codex():
        inner = U.get('codex_inner')
        if inner is None:
            return
        for w in inner.winfo_children():
            w.destroy()
        state['codex_cell_of'] = {}

        q = U['codex_search'].get().strip().lower()
        uf = U['codex_unlock'].get() if 'codex_unlock' in U else '全部'

        items = list(CODEX)
        if uf != '全部':
            gs_u = state.get('gcodex')
            if gs_u and hubr is not None:
                def _is_unc(r):
                    c = hubr.KEY2CFG.get(r.get('id'))
                    gi = gs_u.get(c) if c else None
                    return bool(gi and gi.get('stars', 0) > 0)
                want = (uf == '已解锁')
                items = [r for r in items if _is_unc(r) == want]
        for key, var in (U.get('codex_filters') or {}).items():
            val = var.get()
            if val and val != '全部':
                items = [r for r in items if val in (r.get(key) or '')]
        if q:
            items = [r for r in items
                     if q in r['name'].lower() or q in (r.get('id') or '')
                     or q in (r.get('group') or '').lower()
                     or q in (r.get('region') or '').lower()]

        state['codex_view'] = items
        state['codex_items'] = items
        state['codex_rendered'] = 0

        if not items:
            tk.Label(inner, text='没有匹配的物种', bg=T['bg'], fg=T['dim'],
                     font=('Microsoft YaHei', 9)).grid(row=0, column=0, columnspan=3, pady=40)
            _codex_update_pos()
            return

        _codex_add(CODEX_CHUNK)
        canv = U.get('codex_canvas')
        if canv:
            canv.yview_moveto(0)

    def show_codex_detail(r):
        """详情：左边大图，右边名字 + 出没信息"""
        prev_w = state.get('codex_win')
        if prev_w is not None:
            try:
                prev_w.destroy()
            except Exception:
                pass
            state['codex_win'] = None
        w = tk.Toplevel(root)
        state['codex_win'] = w
        w.overrideredirect(True)
        try:
            w.wm_title('')
            w.wm_attributes('-toolwindow', True)
        except Exception:
            pass
        w.attributes('-topmost', True)
        w.configure(bg=T['border'])

        box = tk.Frame(w, bg=T['card'])
        box.pack(padx=1, pady=1)

        body = tk.Frame(box, bg=T['card'])
        body.pack(padx=18, pady=(18, 8))

        # 左：大图
        left = tk.Frame(body, bg=T['input'], width=136, height=136,
                        highlightbackground=T['border'], highlightthickness=1)
        left.pack(side='left', anchor='n')
        left.pack_propagate(False)
        ph = _icon_photo(r.get('id', ''), 128)
        if ph:
            lb = tk.Label(left, image=ph, bg=T['input'])
            lb.pack(fill='both', expand=True)
            U.setdefault('icon_refs', []).append(ph)
        else:
            _phd = _placeholder_photo((r.get('name') or '?')[0], 128)
            if _phd is not None:
                tk.Label(left, image=_phd, bg=T['input']).pack(fill='both', expand=True)
                U.setdefault('icon_refs', []).append(_phd)
            else:
                tk.Label(left, text='?', bg=T['input'], fg=T['dim'],
                         font=('Consolas', 24, 'bold')).pack(fill='both', expand=True)

        # 右：信息
        right = tk.Frame(body, bg=T['card'])
        right.pack(side='left', fill='both', expand=True, padx=(14, 0))

        col = rcol(r['rank'], CFG.get('theme', 'dark'))
        hrow = tk.Frame(right, bg=T['card'])
        hrow.pack(fill='x')
        tk.Label(hrow, text=r['name'], bg=T['card'], fg=T['text'],
                 font=('Microsoft YaHei', 14, 'bold')).pack(side='left')
        tk.Label(hrow, text=f'  {r["rank"]}  ', bg=T['card'], fg=col,
                 font=('Microsoft YaHei', 10, 'bold')).pack(side='left', padx=(8, 0))

        tk.Frame(right, bg=T['line'], height=1).pack(fill='x', pady=(9, 9))

        info = [
            ('地区', r.get('region', '')),
            ('出没地', r.get('place', '')),
            ('出没时间', r.get('time', '')),
            ('出没季节', r.get('season', '')),
            ('活跃天气', r.get('weather', '')),
        ]
        for lb, vl in info:
            if not vl:
                continue
            rr = tk.Frame(right, bg=T['card'])
            rr.pack(fill='x', pady=2)
            tk.Label(rr, text=lb, bg=T['card'], fg=T['muted'],
                     font=('Microsoft YaHei', 9), width=7, anchor='w').pack(side='left')
            tk.Label(rr, text=vl, bg=T['card'], fg=T['text'],
                     font=('Microsoft YaHei', 9), anchor='w').pack(side='left')

        try:
            gs = state.get('gcodex') or {}
            gcfg = hubr.KEY2CFG.get(r.get('id')) if hubr else None
            gi = gs.get(gcfg) if gcfg else None
            if gi:
                extra = ('图鉴星级 ' + ('★' * gi.get('stars', 0) if gi.get('stars', 0) > 0 else '未解锁'))
                if gi.get('variant'): extra += ' · 炫彩'
                if gi.get('maxsize'): extra += ' · 最大体型'
                tk.Label(right, text=extra, bg=T['card'], fg='#fbbf24',
                         font=('Microsoft YaHei', 8), anchor='w').pack(fill='x', pady=(4, 0))
        except Exception:
            pass
        sub = f"{r.get('kind','')}类 · {r.get('group','')} · 编号 {r.get('no','')}"
        tk.Label(right, text=sub, bg=T['card'], fg=T['dim'],
                 font=('Microsoft YaHei', 8), anchor='w').pack(fill='x', pady=(8, 0))

        # 手动标记
        _found = r['name'] in HIST.stats
        mark = tk.Label(box, text='取消标记' if _found else '标记为已发现',
                        bg=T['input'], fg=T['muted'],
                        font=('Microsoft YaHei', 8), padx=12, pady=4,
                        cursor='hand2', highlightbackground=T['border'],
                        highlightthickness=1)
        mark.pack(pady=(4, 4))

        def do_mark(e=None):
            nm0 = r['name']
            if nm0 in HIST.stats:
                HIST.stats.pop(nm0, None)
            else:
                ts = time.strftime('%H:%M:%S')
                HIST.stats[nm0] = {'first': ts, 'last': ts, 'peak': 1,
                                   'rank': r['rank'], 'seen': 1}
            HIST.save()
            # 只更新该格子的边框色，不重建整个图鉴
            _cell = state.get('codex_cell_of', {}).get(nm0)
            if _cell is not None:
                try:
                    _c = rcol(r['rank'], CFG.get('theme', 'dark'))
                    _cell.configure(highlightbackground=(
                        _c if nm0 in HIST.stats else T['border']))
                except Exception:
                    pass
            try:
                close()
            except Exception:
                pass

        mark.bind('<Button-1>', do_mark)
        for c in (mark,):
            c.bind('<Enter>', lambda e: c.configure(bg=T['card']), add='+')
            c.bind('<Leave>', lambda e: c.configure(bg=T['input']), add='+')

        tk.Label(box, text='点击空白处关闭', bg=T['card'], fg=T['dim'],
                 font=('Microsoft YaHei', 7)).pack(pady=(0, 12))

        w.update_idletasks()
        ww, wh = w.winfo_width(), w.winfo_height()
        x = root.winfo_rootx() + (root.winfo_width() - ww) // 2
        y = root.winfo_rooty() + (root.winfo_height() - wh) // 2
        x = max(8, min(x, w.winfo_screenwidth() - ww - 8))
        y = max(8, min(y, w.winfo_screenheight() - wh - 40))
        w.geometry(f'+{x}+{y}')

        def close(e=None):
            try:
                w.destroy()
            except Exception:
                pass
        for c in (w, box, body):
            c.bind('<Button-1>', close)
        try:
            w.focus_force()
            w.bind('<FocusOut>', lambda e: close())
        except Exception:
            pass
        w.after(20000, close)


    # ---------- 位置页（Hub 合并） ----------
    def build_pos(p):
        U['pos_info'] = tk.Label(p, text='地图：等待读取…', bg=T['bg'], fg=T['muted'],
                                 font=('Microsoft YaHei', 9), anchor='w')
        U['pos_info'].pack(fill='x', pady=(2, 2))
        row = tk.Frame(p, bg=T['bg'])
        row.pack(fill='x', pady=(0, 4))
        U['pos_fish'] = tk.BooleanVar(value=True)
        tk.Checkbutton(row, text='显示鱼类', variable=U['pos_fish'], bg=T['bg'], fg=T['muted'],
                       selectcolor=T['card'], activebackground=T['bg'], activeforeground=T['text'],
                       font=('Microsoft YaHei', 8), highlightthickness=0, bd=0,
                       command=lambda: update_pos()).pack(side='left')
        btn = tk.Label(row, text='刷新图鉴/鱼类', bg=T['card'], fg=T['muted'], font=('Microsoft YaHei', 8),
                       padx=8, pady=2, cursor='hand2', highlightbackground=T['border'], highlightthickness=1)
        btn.pack(side='left', padx=(8, 0))
        btn.bind('<Button-1>', lambda e: pos_rescan())
        back = tk.Label(row, text='回到玩家', bg=T['card'], fg=T['muted'], font=('Microsoft YaHei', 8),
                        padx=8, pady=2, cursor='hand2', highlightbackground=T['border'], highlightthickness=1)
        back.pack(side='left', padx=(8, 0))
        back.bind('<Button-1>', lambda e: pos_reset())
        U['pos_rot'] = tk.BooleanVar(value=bool(CFG.get('pos_rotate', True)))

        def _toggle_rot():
            CFG['pos_rotate'] = bool(U['pos_rot'].get())
            save_cfg()
            try:
                update_pos()
            except Exception:
                pass

        tk.Checkbutton(row, text='随视角旋转', variable=U['pos_rot'], bg=T['bg'], fg=T['muted'],
                       selectcolor=T['card'], activebackground=T['bg'], activeforeground=T['text'],
                       font=('Microsoft YaHei', 8), highlightthickness=0, bd=0,
                       command=_toggle_rot).pack(side='left', padx=(8, 0))
        U['pos_mode_lbl'] = tk.Label(row, text='', bg=T['bg'], fg=T['dim'],
                                     font=('Microsoft YaHei', 7), anchor='e')
        U['pos_mode_lbl'].pack(side='right')

        cv = tk.Canvas(p, bg=T['card'], highlightthickness=0, height=300)
        cv.pack(fill='both', expand=True, pady=(0, 4))
        U['pos_canvas'] = cv

        # ---- 拖动平移 / 双击回到玩家 ----
        def _pos_center():
            snap = state.get('snap') or {}
            ppx = snap.get('px', 0.0); ppz = snap.get('pz', 0.0)
            mode = state.get('pos_mode', 'player')
            if mode == 'free' and state.get('pos_view'):
                return state['pos_view'][0], state['pos_view'][1]
            if mode == 'focus' and state.get('pos_focus'):
                f = state['pos_focus']
                return f.get('x', ppx), f.get('z', ppz)
            return ppx, ppz

        def _pos_press(e):
            cx0, cz0 = _pos_center()
            cvw = max(200, cv.winfo_width()); cvh = max(200, cv.winfo_height())
            ex, ez, ux, uz = pos_axes()
            state['pos_drag'] = (e.x, e.y, cx0, cz0, min(cvw, cvh) / 2 / 48.0, ex, ez, ux, uz)

        def _pos_move(e):
            dg = state.get('pos_drag')
            if not dg:
                return
            x0, y0, cx0, cz0, sc, ex, ez, ux, uz = dg
            mx = (e.x - x0) / sc; my = (e.y - y0) / sc
            state['pos_mode'] = 'free'
            state['pos_view'] = [cx0 - (ex * mx + ux * my), cz0 - (ez * mx + uz * my)]
            update_pos()

        def _pos_release(e):
            state['pos_drag'] = None

        def _pos_dbl(e):
            state['pos_drag'] = None
            pos_reset()

        cv.bind('<ButtonPress-1>', _pos_press)
        cv.bind('<B1-Motion>', _pos_move)
        cv.bind('<ButtonRelease-1>', _pos_release)
        cv.bind('<Double-Button-1>', _pos_dbl)

    def ensure_hub():
        if hubr is None or preview:
            return
        if state.get('hub') is not None or state.get('hub_loading') or state.get('hub_dead'):
            return
        state['hub_loading'] = True
        _ht0 = time.time()
        def _load():
            try:
                g = hubr.Game(pid)
                state['hub'] = g
                state['gcodex'] = g.codex
                state['hub_err'] = None
                try:
                    print('[hub] loaded in %.2fs' % (time.time() - _ht0), flush=True)
                except Exception:
                    pass
                state['codex_refresh_pending'] = True
            except Exception as e:
                state['hub_err'] = repr(e)
                state['hub_dead'] = True
            state['hub_loading'] = False
        threading.Thread(target=_load, daemon=True).start()

    def pos_rescan():
        g = state.get('hub')
        if g is None:
            ensure_hub(); return
        def _work():
            try:
                g.scan_codex()
                g.scan_specials()
                state['gcodex'] = g.codex
            except Exception as e:
                state['hub_err'] = repr(e)
        threading.Thread(target=_work, daemon=True).start()

    def pos_reset():
        state['pos_drag'] = None
        state['pos_mode'] = 'player'
        state['pos_view'] = None
        state['pos_focus'] = None
        try:
            update_pos()
        except Exception:
            pass

    def collect_hub(g):
        try:
            active, tm, rm = g.read_frame()
        except Exception:
            return None
        ppx = py = ppz = 0.0
        tp = tm.get(g.player_guid)
        if tp:
            b = g.rd(tp + 0xE0, 12)
            if b: ppx, py, ppz = struct.unpack('<3f', b)
        creatures = []
        for guid, rptr in rm.items():
            cur = g.ident.get(guid)
            if not cur: continue
            _, asset, cat, cfg = cur
            if cat != 'creature' or 'shadow' in (asset or '').lower(): continue
            tp2 = tm.get(guid)
            if not tp2: continue
            b = g.rd(tp2 + 0xE0, 12)
            if not b: continue
            x, y, z = struct.unpack('<3f', b)
            nm = hubr.species_name(cfg) or ('未知(%d)' % cfg)
            key = hubr.CFG2KEY.get(cfg, '') or nm
            base_rank = hubr.species_rank(cfg)
            rank = base_rank; col = hubr.RANK_COLOR.get(rank, '#f1f5f9')
            star = 0
            ed = g.edata.get(guid)
            if ed:
                star = ed.get('star', 0)
                if ed.get('color', 0) > 0: rank, col = '炫彩', hubr.RANK_COLOR['炫彩']
                elif ed.get('king'): rank, col = '金', hubr.RANK_COLOR['金']
                elif ed.get('level', 0) >= 5: rank, col = '金', hubr.RANK_COLOR['金']
                elif ed.get('level', 0) >= 4: rank, col = '紫', hubr.RANK_COLOR['紫']
            creatures.append(dict(guid=guid, name=nm, key=key, x=x, y=y, z=z, rank=rank, color=col,
                                  base_rank=base_rank,
                                  dist=math.hypot(x - ppx, z - ppz), star=star, fish=False, cfg=cfg))
        show_fish = U.get('pos_fish').get() if 'pos_fish' in U else True
        if show_fish:
            for f in g.fish:
                pa = f.get('pos_addr')
                if not pa: continue
                b = g.rd(pa, 12)
                if not b: continue
                x, y, z = struct.unpack('<3f', b)
                cfg = f['cfg']; nm = hubr.species_name(cfg) or ('鱼(%d)' % cfg)
                key = hubr.CFG2KEY.get(cfg, '') or nm
                base_rank = hubr.species_rank(cfg)
                rank = base_rank; col = hubr.RANK_COLOR.get(rank, '#f1f5f9')
                if f.get('color', 0) > 0: rank, col = '炫彩', hubr.RANK_COLOR['炫彩']
                elif f.get('king'): rank, col = '金', hubr.RANK_COLOR['金']
                creatures.append(dict(guid=f['fid'], name=nm, key=key, x=x, y=y, z=z, rank=rank, color=col,
                                      base_rank=base_rank,
                                      dist=math.hypot(x - ppx, z - ppz), star=f.get('star', 0), fish=True, cfg=cfg))
        creatures.sort(key=lambda c: c['dist'])
        return dict(px=ppx, pz=ppz, list=creatures)

    def pos_axes():
        """屏幕右/下方向对应的世界 (x,z) 单位向量；随视角旋转时镜头前向朝上"""
        try:
            if CFG.get('pos_rotate', True):
                g = state.get('hub')
                if g is not None:
                    cs = g.cam_state()
                    if cs:
                        _, q = cs
                        fx, fy, fz = hubr.qrot(q, (0.0, 0.0, 1.0))
                        l = math.hypot(fx, fz)
                        if l > 1e-6:
                            fx /= l; fz /= l
                            return fz, -fx, -fx, -fz
        except Exception:
            pass
        return 1.0, 0.0, 0.0, 1.0

    def update_pos():
        info = U.get('pos_info'); canv = U.get('pos_canvas')
        if info is None or canv is None: return
        g = state.get('hub')
        if g is None:
            if preview:
                info.config(text='预览模式：无位置数据')
            elif state.get('hub_loading'):
                info.config(text='正在读取游戏数据…')
            elif state.get('hub_err'):
                info.config(text='读取失败: %s' % state['hub_err'])
            else:
                info.config(text='等待读取…')
            return
        snap = state.get('snap')
        if snap is None:
            snap = collect_hub(g)
        if snap is None:
            info.config(text='读取失败'); return
        creatures = snap['list']; ppx = snap['px']; ppz = snap['pz']
        canv.delete('all')
        cvw = max(200, canv.winfo_width()); cvh = max(200, canv.winfo_height())
        cx, cy = cvw / 2, cvh / 2
        scale = min(cvw, cvh) / 2 / 48.0

        mode = state.get('pos_mode', 'player')
        focus = state.get('pos_focus')
        fcur = None; fgone = False
        if focus:
            fguid = focus.get('guid')
            if fguid:
                for c in creatures:
                    if c.get('guid') == fguid:
                        fcur = c
                        break
            if fcur is not None:
                focus['x'] = fcur['x']; focus['z'] = fcur['z']
                focus['color'] = fcur.get('color'); focus['name'] = fcur['name']
                focus['rank'] = fcur.get('rank')
            else:
                fgone = True
        if mode == 'focus' and focus:
            vcx, vcz = focus.get('x', ppx), focus.get('z', ppz)
        elif mode == 'free' and state.get('pos_view'):
            vcx, vcz = state['pos_view'][0], state['pos_view'][1]
        else:
            vcx, vcz = ppx, ppz

        ex, ez, ux, uz = pos_axes()

        def W2S(x, z):
            dxw = x - vcx; dzw = z - vcz
            return cx + (dxw * ex + dzw * ez) * scale, cy + (dxw * ux + dzw * uz) * scale

        psx, psy = W2S(ppx, ppz)
        # 以玩家为圆心的距离环 + 环标
        for rm in (16, 32):
            rpx = rm * scale
            canv.create_oval(psx - rpx, psy - rpx, psx + rpx, psy + rpx, outline=T['line'])
            canv.create_text(psx + rpx - 12, psy - 8, text=str(rm), fill=T['dim'],
                             font=('Consolas', 7), anchor='w')
        # 准星穿过玩家
        canv.create_line(psx, 0, psx, cvh, fill=T['line'], dash=(2, 4))
        canv.create_line(0, psy, cvw, psy, fill=T['line'], dash=(2, 4))

        # 生物点
        for c in creatures:
            if c is fcur:
                continue
            sx, sy = W2S(c['x'], c['z'])
            if not (0 <= sx <= cvw and 0 <= sy <= cvh): continue
            canv.create_oval(sx - 5, sy - 5, sx + 5, sy + 5, fill=c['color'], outline='')
            canv.create_text(sx + 7, sy, text=c['name'], fill=c['color'], anchor='w',
                             font=('Microsoft YaHei', 10, 'bold'))

        # 追踪目标高亮（白环 + 彩色光环）
        if focus:
            fx, fy = W2S(focus.get('x', ppx), focus.get('z', ppz))
            if -20 <= fx <= cvw + 20 and -20 <= fy <= cvh + 20:
                fcol = focus.get('color') or '#ffffff'
                r = 12
                canv.create_oval(fx - r - 4, fy - r - 4, fx + r + 4, fy + r + 4, outline=fcol, width=1)
                canv.create_oval(fx - r, fy - r, fx + r, fy + r, outline='#ffffff', width=2)
                canv.create_oval(fx - 5, fy - 5, fx + 5, fy + 5, fill=fcol, outline='')
                lbl = focus.get('name', '') + ('（已离开）' if fgone else '')
                canv.create_text(fx + 18, fy, text=lbl, fill='#ffffff', anchor='w',
                                 font=('Microsoft YaHei', 10, 'bold'))

        # 玩家朝向箭头（沿镜头前向）
        try:
            cs2 = g.cam_state()
            if cs2:
                _, q2 = cs2
                ffx, ffy, ffz = hubr.qrot(q2, (0.0, 0.0, 1.0))
                ll = math.hypot(ffx, ffz)
                if ll > 1e-6:
                    ffx /= ll; ffz /= ll
                    sdx = ffx * ex + ffz * ez
                    sdy = ffx * ux + ffz * uz
                    canv.create_line(psx, psy, psx + sdx * 30, psy + sdy * 30,
                                     fill=T['accent'], width=2, arrow='last',
                                     arrowshape=(7, 9, 3))
        except Exception:
            pass

        # 玩家标记：最后画，盖在所有生物之上
        canv.create_oval(psx - 13, psy - 13, psx + 13, psy + 13, outline=T['accent'], width=1)
        canv.create_oval(psx - 7, psy - 7, psx + 7, psy + 7, fill=T['accent'], outline='#ffffff', width=2)
        canv.create_text(psx, psy - 19, text='你', fill=T['accent'], anchor='s',
                         font=('Microsoft YaHei', 10, 'bold'))
        # 玩家在画面外：在画布边缘指示方向与距离
        if not (0 <= psx <= cvw and 0 <= psy <= cvh):
            dx = psx - cx; dy = psy - cy
            m = 34
            tt = 1.0
            if dx > 1e-9: tt = min(tt, (cvw - m - cx) / dx)
            elif dx < -1e-9: tt = min(tt, (m - cx) / dx)
            if dy > 1e-9: tt = min(tt, (cvh - m - cy) / dy)
            elif dy < -1e-9: tt = min(tt, (m - cy) / dy)
            ex = cx + dx * tt; ey = cy + dy * tt
            dist = math.hypot(ppx - vcx, ppz - vcz)
            canv.create_oval(ex - 8, ey - 8, ex + 8, ey + 8, fill=T['accent'], outline='#ffffff', width=2)
            canv.create_text(ex, ey, text='你', fill=T['bg'], font=('Microsoft YaHei', 8, 'bold'))
            canv.create_text(ex, ey + 16, text='%.0f' % dist, fill=T['accent'],
                             font=('Consolas', 8, 'bold'))

        # 视角状态提示
        mlbl = U.get('pos_mode_lbl')
        if mlbl is not None:
            if mode == 'focus' and focus:
                fd = math.hypot(focus.get('x', ppx) - ppx, focus.get('z', ppz) - ppz)
                _t = '追踪 %s · 距离 %.0f' % (focus.get('name', ''), fd)
                if fgone: _t = '追踪 %s（已离开）' % focus.get('name', '')
            elif mode == 'free':
                if focus:
                    fd = math.hypot(focus.get('x', ppx) - ppx, focus.get('z', ppz) - ppz)
                    _t = '自由视角 · 标记 %s %.0f' % (focus.get('name', ''), fd)
                else:
                    _t = '自由视角 · 双击复位'
            else:
                _t = '跟随玩家 · 拖动平移'
            try:
                mlbl.config(text=_t)
            except Exception:
                pass

        unlocked = sum(1 for v in g.codex.values() if v.get('stars', 0) > 0)
        info.config(text='玩家 (%.1f, %.1f) · 生物 %d（鱼 %d）· 图鉴 %d/%d' % (
            ppx, ppz, len(creatures), sum(1 for c in creatures if c['fish']), unlocked, len(g.codex)))

    # ---------- 设置页 ----------
    def build_cfg(p):
        canv = tk.Canvas(p, bg=T['bg'], highlightthickness=0)
        canv.pack(fill='both', expand=True)
        inner = tk.Frame(canv, bg=T['bg'])
        canv.create_window((0, 0), window=inner, anchor='nw')

        def on_cfg(e):
            canv.configure(scrollregion=canv.bbox('all'))
        inner.bind('<Configure>', on_cfg)

        def section(title):
            tk.Label(inner, text=title, bg=T['bg'], fg=T['accent'],
                     font=('Microsoft YaHei', 9, 'bold')).pack(anchor='w', pady=(10, 3))

        def chk(text, key, callback=None):
            """点亮式开关：选中 = 实心点 + 高亮底"""
            var = tk.BooleanVar(value=bool(CFG.get(key, False)))
            c = tk.Label(inner, bg=T['card'], fg=T['muted'],
                         font=('Microsoft YaHei', 8), padx=9, pady=4,
                         cursor='hand2', anchor='w',
                         highlightbackground=T['border'], highlightthickness=1)

            def render():
                on = var.get()
                c.config(text=('●  ' if on else '○  ') + text,
                         bg=T['accent_bg'] if on else T['card'],
                         fg=T['accent'] if on else T['muted'])

            def cmd(e=None):
                var.set(not var.get())
                CFG[key] = var.get()
                save_cfg()
                render()
                if callback:
                    callback(var.get())

            c.bind('<Button-1>', cmd)
            c.pack(fill='x', pady=1)
            render()
            return var

        # 外观（点选式：点哪个哪个亮）
        section('外观')
        row = tk.Frame(inner, bg=T['bg'])
        row.pack(anchor='w', pady=2)
        theme_btns = []

        def mk_theme(v, label):
            on = CFG.get('theme') == v
            b = tk.Label(row, text=('●  ' if on else '○  ') + label,
                         bg=T['accent_bg'] if on else T['card'],
                         fg=T['accent'] if on else T['muted'],
                         font=('Microsoft YaHei', 8), padx=11, pady=4, cursor='hand2',
                         highlightbackground=T['border'], highlightthickness=1)
            b.pack(side='left', padx=(0, 6))

            def cmd(e=None):
                if CFG.get('theme') == v:
                    return
                CFG['theme'] = v
                save_cfg()
                rebuild()
            b.bind('<Button-1>', cmd)
            theme_btns.append(b)

        for v, l in (('dark', '深色'), ('light', '浅色'), ('clear', '透明')):
            mk_theme(v, l)

        arow = tk.Frame(inner, bg=T['bg'])
        arow.pack(fill='x', pady=(6, 2))
        tk.Label(arow, text='不透明度', bg=T['bg'], fg=T['muted'],
                 font=('Microsoft YaHei', 8), width=8, anchor='w').pack(side='left')
        aval = tk.Label(arow, text=f"{int(CFG.get('alpha', .96) * 100)}%",
                        bg=T['bg'], fg=T['text'], font=('Consolas', 8), width=4)
        aval.pack(side='right')

        def on_alpha(v):
            CFG['alpha'] = int(v) / 100.0
            aval.config(text=f'{int(v)}%')
            apply_alpha()
            save_cfg()
        sl = tk.Scale(arow, from_=45, to=100, orient='horizontal', showvalue=False,
                      bg=T['bg'], fg=T['text'], troughcolor=T['card'],
                      highlightthickness=0, bd=0, command=on_alpha,
                      sliderrelief='flat', activebackground=T['accent'])
        sl.set(int(CFG.get('alpha', .96) * 100))
        sl.pack(side='left', fill='x', expand=True, padx=6)

        # 热键
        section('全局热键')
        hk_row = tk.Frame(inner, bg=T['bg'])
        hk_row.pack(fill='x', pady=(2, 2))

        hk_btn = tk.Label(hk_row, text='', bg=T['card'], fg=T['text'],
                          font=('Microsoft YaHei', 8), padx=12, pady=4,
                          cursor='hand2', width=12,
                          highlightbackground=T['border'], highlightthickness=1)
        hk_btn.pack(side='left')

        def _refresh_hk_label():
            hk_btn.config(text=hotkey_label(CFG.get('hotkey')))

        def record_hotkey(e=None):
            win = tk.Toplevel(root)
            win.overrideredirect(True)
            try:
                win.wm_title('')
                win.wm_attributes('-toolwindow', True)
            except Exception:
                pass
            win.attributes('-topmost', True)
            win.configure(bg=T['border'])
            box = tk.Frame(win, bg=T['card'])
            box.pack(padx=1, pady=1)
            tk.Label(box, text='请按下要设置的按键', bg=T['card'], fg=T['text'],
                     font=('Microsoft YaHei', 10, 'bold')).pack(padx=24, pady=(14, 4))
            tk.Label(box, text='支持任意键、鼠标侧键  ·  Esc 取消',
                     bg=T['card'], fg=T['dim'],
                     font=('Microsoft YaHei', 7)).pack(padx=24, pady=(0, 12))
            win.update_idletasks()
            x = root.winfo_rootx() + (root.winfo_width() - win.winfo_width()) // 2
            y = root.winfo_rooty() + 200
            win.geometry('+%d+%d' % (max(0, x), max(0, y)))
            win.focus_force()

            import time as _t
            deadline = _t.time() + 8
            user32 = ctypes.windll.user32
            state_r = {'done': False}

            def finish(spec):
                if state_r['done']:
                    return
                state_r['done'] = True
                if spec is not None:
                    CFG['hotkey'] = spec
                    save_cfg()
                    _apply_hotkey()
                    _refresh_hk_label()
                try:
                    win.destroy()
                except Exception:
                    pass

            def scan():
                if state_r['done']:
                    return
                if _t.time() > deadline:
                    finish(None)
                    return
                # Esc 取消
                if user32.GetAsyncKeyState(0x1B) & 0x8000:
                    finish(None)
                    return
                # 鼠标侧键
                if user32.GetAsyncKeyState(0x05) & 0x8000:
                    finish({'type': 'mouse', 'button': 'x1'})
                    return
                if user32.GetAsyncKeyState(0x06) & 0x8000:
                    finish({'type': 'mouse', 'button': 'x2'})
                    return
                # 键盘
                for vk in range(0x08, 0xFF):
                    if vk in (0x1B, 0x0D):
                        continue
                    if user32.GetAsyncKeyState(vk) & 0x8000:
                        finish({'type': 'key', 'vk': vk, 'mods': 0})
                        return
                root.after(40, scan)

            root.after(120, scan)

        hk_btn.bind('<Button-1>', record_hotkey)
        _refresh_hk_label()

        chg = tk.Label(hk_row, text='更改', bg=T['card'], fg=T['muted'],
                       font=('Microsoft YaHei', 8), padx=10, pady=4,
                       cursor='hand2',
                       highlightbackground=T['border'], highlightthickness=1)
        chg.pack(side='left', padx=(6, 0))
        chg.bind('<Button-1>', record_hotkey)

        chk('启用全局热键（显示 / 隐藏窗口）', 'hotkey_enabled')

        # 窗口
        section('窗口')
        sz_row = tk.Frame(inner, bg=T['bg'])
        sz_row.pack(fill='x', pady=(3, 2))
        tk.Label(sz_row, text='窗口尺寸', bg=T['bg'], fg=T['muted'],
                 font=('Microsoft YaHei', 8), width=8, anchor='w').pack(side='left')
        U['size_btns'] = []

        def set_size(w0, h0):
            CFG['size'] = [w0, h0]
            save_cfg()
            root.geometry('%dx%d' % (w0, h0))
            root.update_idletasks()
            apply_round()
            for bb, (bw, bh) in U['size_btns']:
                on = (bw == w0 and bh == h0)
                bb.config(bg=T['accent_bg'] if on else T['card'],
                          fg=T['accent'] if on else T['muted'])

        _cur_size = CFG.get('size') or [430, 660]
        for lbl, (w0, h0) in (('小', (380, 520)), ('中', (430, 660)),
                              ('大', (520, 780)), ('特大', (620, 900))):
            bb = tk.Label(sz_row, text=lbl, bg=T['card'], fg=T['muted'],
                          font=('Microsoft YaHei', 8), padx=10, pady=3,
                          cursor='hand2',
                          highlightbackground=T['border'], highlightthickness=1)
            bb.pack(side='left', padx=(0, 4))
            if w0 == _cur_size[0] and h0 == _cur_size[1]:
                bb.config(bg=T['accent_bg'], fg=T['accent'])
            bb.bind('<Button-1>', lambda e, a=w0, b=h0: set_size(a, b))
            U['size_btns'].append((bb, (w0, h0)))

        csz = tk.Frame(inner, bg=T['bg'])
        csz.pack(fill='x', pady=(4, 2))
        tk.Label(csz, text='自定义', bg=T['bg'], fg=T['muted'],
                 font=('Microsoft YaHei', 8), width=8, anchor='w').pack(side='left')
        U['sz_w'] = tk.StringVar(value=str(_cur_size[0]))
        U['sz_h'] = tk.StringVar(value=str(_cur_size[1]))
        e1 = tk.Entry(csz, textvariable=U['sz_w'], width=5, bg=T['input'], fg=T['text'],
                      insertbackground=T['accent'], relief='flat', bd=0,
                      font=('Consolas', 9), justify='center')
        e1.pack(side='left', ipady=3)
        tk.Label(csz, text=' × ', bg=T['bg'], fg=T['muted'],
                 font=('Consolas', 9)).pack(side='left')
        e2 = tk.Entry(csz, textvariable=U['sz_h'], width=5, bg=T['input'], fg=T['text'],
                      insertbackground=T['accent'], relief='flat', bd=0,
                      font=('Consolas', 9), justify='center')
        e2.pack(side='left', ipady=3)
        ab = tk.Label(csz, text='应用', bg=T['card'], fg=T['muted'],
                      font=('Microsoft YaHei', 8), padx=8, pady=2, cursor='hand2',
                      highlightbackground=T['border'], highlightthickness=1)
        ab.pack(side='left', padx=(6, 0))

        def apply_custom(e=None):
            try:
                w0 = int(U['sz_w'].get().strip())
                h0 = int(U['sz_h'].get().strip())
            except Exception:
                return
            w0 = max(360, min(1600, w0)); h0 = max(400, min(1400, h0))
            U['sz_w'].set(str(w0)); U['sz_h'].set(str(h0))
            set_size(w0, h0)
        ab.bind('<Button-1>', apply_custom)
        e2.bind('<Return>', apply_custom)

        chk('关闭时最小化到托盘', 'tray')
        chk('管理员权限启动', 'admin')

        def reset_pos():
            CFG['pos'] = None
            save_cfg()
            nx = max(0, root.winfo_screenwidth() - W - 60)
            root.geometry(f"+{nx}+80")
        rb = tk.Label(inner, text='重置窗口位置', bg=T['card'], fg=T['muted'],
                      font=('Microsoft YaHei', 8), padx=10, pady=3, cursor='hand2',
                      highlightbackground=T['border'], highlightthickness=1)
        rb.pack(anchor='w', pady=(8, 4))
        rb.bind('<Button-1>', lambda e: reset_pos())


    # ---------- 托盘 ----------
    TRAY = {'icon': None}

    def to_tray():
        if not CFG.get('tray', True):
            on_close()
            return
        start_tray()
        if TRAY.get('icon') is None:
            # 托盘不可用（权限受限）→ 直接隐藏，用热键或任务栏恢复
            _vis['shown'] = False
            CFG['pos'] = [root.winfo_x(), root.winfo_y()]
            save_cfg()
            root.withdraw()
            return
        _vis['shown'] = False
        root.withdraw()

    def on_close():
        CFG['pos'] = [root.winfo_x(), root.winfo_y()]
        save_cfg()
        HIST.save()
        _unregister_hotkey()
        if TRAY['icon']:
            try:
                TRAY['icon'].stop()
            except Exception:
                pass
        root.destroy()

    def tray_show(icon=None, item=None):
        try:
            root.deiconify()
            root.attributes('-topmost', True)
        except Exception:
            pass

    def tray_quit(icon=None, item=None):
        on_close()

    def start_tray():
        if TRAY['icon']:
            return
        try:
            import pystray
            from PIL import Image, ImageDraw
            img = None
            try:
                _ip = data_path('app.png')
                if os.path.exists(_ip):
                    img = Image.open(_ip).convert('RGBA').resize((64, 64), Image.LANCZOS)
            except Exception:
                img = None
            if img is None:
                img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
                d = ImageDraw.Draw(img)
                d.ellipse((6, 6, 58, 58), fill=(167, 139, 250, 255))
                d.ellipse((22, 22, 42, 42), fill=(13, 15, 20, 255))
            menu = pystray.Menu(
                pystray.MenuItem('显示窗口', tray_show, default=True),
                pystray.MenuItem('退出', tray_quit),
            )
            icon = pystray.Icon('radar', img, '米谷助手', menu)
            TRAY['icon'] = icon
            import threading
            threading.Thread(target=icon.run, daemon=True).start()
        except Exception:
            try:
                root.deiconify()
            except Exception:
                pass

    T.update(theme())
    style_ttk(T)
    build_ui()
    apply_alpha()
    apply_round()

    def _start_tray_later():
        if TRAY['icon'] is None and CFG.get('tray', True):
            start_tray()

    root.after(150, _start_tray_later)
    _start_tab = 'live'
    for _a in sys.argv:
        if _a.startswith('--tab='):
            _start_tab = _a.split('=', 1)[1]
    show_tab(_start_tab if _start_tab in ('live', 'hist', 'codex', 'pos', 'cfg') else 'live')

    # ---------- 鼠标滚轮 ----------
    def _over(widget, xr, yr):
        """判断屏幕坐标是否落在控件上"""
        try:
            x0, y0 = widget.winfo_rootx(), widget.winfo_rooty()
            return (x0 <= xr <= x0 + widget.winfo_width()
                    and y0 <= yr <= y0 + widget.winfo_height())
        except Exception:
            return False

    def on_wheel(e):
        d = -1 if e.delta > 0 else 1
        tab = U.get('tab')
        if tab == 'live':
            state['scroll_live'] = max(0, state.get('scroll_live', 0) + d)
            if state.get('known') is not None:
                _m = state.get('meta', (0, 0, 0))
                render_list(state['known'], sum(state['known'].values()),
                            _m[0], _m[1], _m[2], state.get('prev_render'))
        elif tab == 'hist':
            state['scroll_hist'] = max(0, state.get('scroll_hist', 0) + d)
            refresh_hist()
        # codex 页由画布及格子自身的绑定处理，不走全局

    root.bind_all('<MouseWheel>', on_wheel)

    # ---------- 全局热键 ----------
    _vis = {'shown': True}

    def toggle_window():
        try:
            _vis['shown'] = not _vis['shown']
            if not _vis['shown']:
                CFG['pos'] = [root.winfo_x(), root.winfo_y()]
                save_cfg()
                root.withdraw()
            else:
                if CFG.get('pos'):
                    root.geometry('+%d+%d' % tuple(CFG['pos']))
                root.deiconify()
                root.attributes('-topmost', True)
                root.lift()
        except Exception:
            pass

    def _hk_cb():
        # 子线程回调 → 转主线程操作 tk
        try:
            root.after(0, toggle_window)
        except Exception:
            pass

    def _apply_hotkey():
        if CFG.get('hotkey_enabled') and CFG.get('hotkey'):
            return register_hotkey(CFG['hotkey'], _hk_cb)
        _unregister_hotkey()
        return False

    root.after(60, _apply_hotkey)

    PREVIEW = [
        ('Cre_4insect_muxingshufu(Clone)', 1),
        ('Cre_4insect_xiaochoushufu(Clone)', 1),
        ('Cre_2biobeach_zhengzhiaijiexie(Clone)', 2),
        ('Cre_2biobeach_changmaolongxia(Clone)', 1),
        ('Cre_3fish_yueliangyu(Clone)', 1),
        ('Cre_3fish_jinxiulongxia(Clone)', 2),
        ('Cre_3fish_taiyangyu(Clone)', 4),
        ('Cre_4insect_huangqing(Clone)', 6),
        ('Cre_3fish_caoyu(Clone)', 12),
        ('Cre_3fish_smallshadow(Clone)', 23),
        ('Cre_2biobeach_xia(Clone)', 9),
    ]

    def scan_current():
        """返回 (cur, total, clones, protos, parts)"""
        oc = bool(CFG.get('only_clone', True))
        if preview:
            cur = collections.Counter()
            for nm_, n in PREVIEW:
                p = parse_cre(nm_)
                if p:
                    cur[(p[0], p[1])] += n
            t = sum(cur.values())
            return cur, t, t, 0, 0

        go_list = state['all'].get(state['go_vt'], [])
        cur = collections.Counter()
        total = parts = clones = protos = 0
        names = batch_names(h, go_list) if go_list else {}
        for a in go_list:
            s = names.get(a)
            if not s or not (s.startswith('Cre_') or '_Cre_' in s):
                continue
            if s.startswith(('Audio_', 'Eff_')):
                continue
            is_clone = '(Clone)' in s
            if is_clone:
                clones += 1
            else:
                protos += 1
            if oc and not is_clone:
                continue
            if re.search(r'_(lod\d?|lodroot|body|normalwing|effwing|wing|shadowfin'
                         r'|chibang|dimian|mat|idle|holdshrimp\w*|codex\w*|gallery\w*'
                         r'|simplified|emission|normal|diffuse|mask'
                         r'|struggle|move\w*|reach\w*|stand\w*|attack\w*|swim\w*'
                         r'|wanxiangguan|climb\w*|fly\w*|eat\w*|sleep\w*'
                         r'|hide\w*|fleec\w*|get\w*|show\w*|loop\w*|reach\w*'
                         r'|[bdnse]|[owmcs]_?[dms]?)\b', s, re.I):
                parts += 1
                continue
            head = read_mem(h, a, ACTIVE_OFF + 1)
            if not head or len(head) < ACTIVE_OFF + 1:
                continue
            if head[ACTIVE_OFF] != 1:
                continue
            p = parse_cre(s)
            if p:
                cur[(p[0], p[1])] += 1
                total += 1
        return cur, total, clones, protos, parts

    def jump_to_pos(idx):
        """实时列表单击某一行 → 跳到位置页并锁定最近的同名同稀有度个体"""
        shown = state.get('shown') or []
        if idx >= len(shown):
            return
        nm, cnt, rar = shown[idx]
        g = state.get('hub')
        snap = state.get('snap')
        if snap is None and g is not None and not preview:
            try:
                snap = collect_hub(g)
                state['snap'] = snap
            except Exception:
                snap = None
        target = None
        if snap:
            cands = [c for c in snap['list'] if c['name'] == nm and c.get('rank') == rar]
            if not cands:
                cands = [c for c in snap['list'] if c['name'] == nm]
            if cands:
                target = min(cands, key=lambda c: c.get('dist', 0))
        if target is not None:
            state['pos_mode'] = 'focus'
            state['pos_focus'] = dict(guid=target.get('guid'), name=target['name'],
                                      x=target['x'], z=target['z'], color=target.get('color'),
                                      rank=target.get('rank'))
            state['pos_view'] = None
        show_tab('pos')
        try:
            root.update_idletasks()
        except Exception:
            pass
        update_pos()

    def show_detail(idx):
        """右键列表行 → 弹出该生物详情"""
        shown = state.get('shown') or []
        if idx >= len(shown):
            return
        _pw = state.get('live_win')
        if _pw is not None:
            try:
                _pw.destroy()
            except Exception:
                pass
            state['live_win'] = None
        nm, cnt, rar = shown[idx]
        key = (state.get('merged_key') or {}).get(nm, '')
        st = HIST.stats.get(nm, {})
        area = ID2AREA.get(key, '')
        col = rcol(rar, CFG.get('theme', 'dark'))

        w = tk.Toplevel(root)
        w.overrideredirect(True)
        try:
            w.wm_title('')
            w.wm_attributes('-toolwindow', True)
        except Exception:
            pass
        w.attributes('-topmost', True)
        w.configure(bg=T['border'])

        box = tk.Frame(w, bg=T['card'])
        box.pack(padx=1, pady=1)

        head = tk.Frame(box, bg=T['card'])
        head.pack(fill='x', padx=12, pady=(10, 4))
        tk.Label(head, text='●', bg=T['card'], fg=col,
                 font=('Microsoft YaHei', 10)).pack(side='left')
        tk.Label(head, text=nm, bg=T['card'], fg=T['text'],
                 font=('Microsoft YaHei', 11, 'bold')).pack(side='left', padx=(6, 0))
        tk.Label(head, text=f'  {rar}  ', bg=T['card'], fg=col,
                 font=('Microsoft YaHei', 8, 'bold')).pack(side='right')

        tk.Frame(box, bg=T['line'], height=1).pack(fill='x', padx=12, pady=(0, 6))

        rows_info = [
            ('当前数量', f'{cnt} 只'),
            ('出没地区', area or '未知'),
            ('游戏 ID', key or '—'),
            ('首次发现', st.get('first', '—')),
            ('最近出现', st.get('last', '—')),
            ('累计次数', str(st.get('seen', 0))),
            ('单次峰值', f"{st.get('peak', 0)} 只"),
        ]
        for label, val in rows_info:
            r0 = tk.Frame(box, bg=T['card'])
            r0.pack(fill='x', padx=12, pady=1)
            tk.Label(r0, text=label, bg=T['card'], fg=T['muted'],
                     font=('Microsoft YaHei', 8), width=8, anchor='w').pack(side='left')
            tk.Label(r0, text=val, bg=T['card'], fg=T['text'],
                     font=('Microsoft YaHei', 8), anchor='w').pack(side='left')

        tip = tk.Label(box, text='点击任意处关闭', bg=T['card'], fg=T['dim'],
                       font=('Microsoft YaHei', 7))
        tip.pack(pady=(6, 8))

        w.update_idletasks()
        ww, wh = w.winfo_width(), w.winfo_height()
        # 定位在列表右侧，超出屏幕则往左
        x = root.winfo_rootx() + root.winfo_width() + 8
        y = root.winfo_rooty() + 150 + idx * 25
        if x + ww > w.winfo_screenwidth():
            x = root.winfo_rootx() - ww - 8
        if x < 0:
            x = 8
        if y + wh > w.winfo_screenheight():
            y = w.winfo_screenheight() - wh - 40
        w.geometry(f'+{x}+{y}')

        def close(e=None):
            try:
                w.destroy()
            except Exception:
                pass
        state['live_win'] = w
        for c in (w, box, head):
            c.bind('<Button-1>', close)
        try:
            w.focus_force()
            w.bind('<FocusOut>', lambda e: close())
        except Exception:
            pass
        w.after(12000, close)

    def render_list(cur, total, clones, protos, parts, prev):
        if 'v_live' not in U:
            return
        rank = {'金': 0, '炫彩': 1, '紫': 2, '白': 3, '?': 4}
        # 按中文名合并（不同物种同名时合并计数，取最高稀有度）
        merged = {}
        merged_key = {}
        _lr = state.get('live_rank') or {}
        _info = state.get('live_info') or {}
        for (g, k), cnt in cur.items():
            if k in _info:
                nm, rar = _info[k]
            else:
                nm = display_name(g, k, k)
                rar = _lr.get(k) or rarity_of(k)
            if nm in merged:
                merged[nm][0] += cnt
                if rank.get(rar, 9) < rank.get(merged[nm][1], 9):
                    merged[nm][1] = rar
                    merged_key[nm] = k
            else:
                merged[nm] = [cnt, rar]
                merged_key[nm] = k
        # 应用搜索 + 稀有度 + 区域筛选
        q = U['search'].get().strip().lower()
        fr = U['filter']['rank']
        reg = CFG.get('region', '全部')
        shown = []
        for nm, (cnt, rar) in merged.items():
            if fr != '全部' and rar != fr:
                continue
            if q and q not in nm.lower():
                continue
            if reg != '全部':
                a = ID2AREA.get(merged_key.get(nm, ''), '')
                if not (reg in a or '全地区' in a or not a):
                    continue
            shown.append((nm, cnt, rar))
        _mode = state.get('sort_mode', 0)
        if _mode == 1:      # 数量
            shown.sort(key=lambda x: -x[1])
        elif _mode == 2:    # 名称
            shown.sort(key=lambda x: x[0])
        else:               # 稀有度
            shown.sort(key=lambda x: (rank.get(x[2], 9), -x[1]))
        state['shown'] = shown
        state['merged_key'] = merged_key
        U['v_live'].config(text=str(total))
        U['v_kind'].config(text=str(len(cur)))
        U['v_show'].config(text=str(len(shown)))

        # 滚动窗口
        # 按可视高度算每页行数
        try:
            _bh = U['live_body'].winfo_height()
            per = max(1, _bh // 25) if _bh > 25 else len(U['ROWS'])
        except Exception:
            per = len(U['ROWS'])
        per = min(per, 80)
        while len(U['ROWS']) < per and 'make_row' in U:
            try:
                U['make_row']()
            except Exception:
                break
        per = min(per, len(U['ROWS']))
        state['live_per'] = per
        off = min(state.get('scroll_live', 0), max(0, len(shown) - per))
        state['scroll_live'] = max(0, off)
        view = shown[off:off + per]
        pos = (f'   {off + 1}-{off + len(view)}/{len(shown)}'
               if len(shown) > per else '')
        U['stat'].config(text=f'实例 {clones}   预制体 {protos}   部件 {parts}'
                              f'{pos}   {time.strftime("%H:%M:%S")}')

        # 增量更新预建行（不销毁控件 → 无闪烁）
        for i, (r, bar, rar_l, nm_l, num_l) in enumerate(U['ROWS']):
            if i < min(per, len(view)):
                nm, cnt, rar = view[i]
                delta = ''
                if prev is not None:
                    pv = 0
                    _pinfo = state.get('live_info') or {}
                    for (g0, k0), c0 in prev.items():
                        pn = _pinfo[k0][0] if k0 in _pinfo else display_name(g0, k0, k0)
                        if pn == nm:
                            pv += c0
                    d = cnt - pv
                    if d > 0:
                        delta = f' +{d}'
                    elif d < 0:
                        delta = f' {d}'
                col = rcol(rar, CFG.get('theme', 'dark'))
                bar.config(bg=col)
                rar_l.config(text=rar, fg=col)
                nm_l.config(text=f'{nm}', fg=col)
                num_l.config(
                    text=f'×{cnt}{delta}',
                    fg=T['ok'] if delta.startswith(' +') else
                       (T['bad'] if delta.strip().startswith('-') else T['muted']))
                r.pack(fill='x')
            else:
                r.pack_forget()

    def full_scan():
        nonlocal vt
        if vt is None:
            try:
                mods = enum_modules(h)
                up = next(((b, s) for n, b, s in mods if n.lower() == 'unityplayer.dll'), None)
                if up:
                    vt = build_vtable_set(h, up[0])
            except Exception:
                vt = None
            if vt is None:
                return []
        found = scan_objects(h, vt)
        gv = None
        for v, addrs in sorted(found.items(), key=lambda kv: -len(kv[1]))[:10]:
            ok = sum(1 for a in addrs[:40] if get_name(h, a))
            if ok >= 32 and len(addrs) > 3000:
                gv = v
                break
        state['go_vt'] = gv
        state['all'] = found
        return found.get(gv, [])

    def tick():
        try:
            if not preview:
                ensure_hub()
                if state.get('codex_refresh_pending') and state.get('hub') is not None:
                    state['codex_refresh_pending'] = False
                    if U.get('tab') == 'codex':
                        try:
                            refresh_codex()
                        except Exception:
                            pass
                if state.get('hub') is None and not state.get('hub_dead'):
                    try:
                        U['stat'].config(text='正在读取游戏数据…')
                    except Exception:
                        pass
                    state['after'] = root.after(500, tick)
                    return
            if not preview and state['go_vt'] is None and state.get('hub') is None:
                full_scan()
                root.after(3000, tick)
                return

            g_hub = state.get('hub')
            snap = collect_hub(g_hub) if (g_hub is not None and not preview) else None
            state['snap'] = snap
            if snap is not None:
                _cr = snap['list']
                cur = collections.Counter()
                _lr = {}; _info = {}
                for _c in _cr:
                    _rank = _c.get('rank') or '白'
                    _kid = (_c['key'] or _c['name']) + '|' + _rank
                    cur[(('fish' if _c['fish'] else 'cre'), _kid)] += 1
                    _lr[_kid] = _rank
                    _info[_kid] = (_c['name'], _rank)
                state['live_rank'] = _lr
                state['live_info'] = _info
                total = len(_cr); clones = total; protos = 0; parts = 0
            else:
                cur, total, clones, protos, parts = scan_current()

            _info_now = state.get('live_info') or {}
            def _nm_rk(g, k):
                inf = _info_now.get(k)
                if inf:
                    return inf
                return display_name(g, k, k), rarity_of(k)

            prev = state['known']
            if prev is None:
                # 首次扫描：把当前所有生物记为「发现」
                now = time.strftime('%H:%M:%S')
                for key, n in cur.items():
                    g, k = key
                    nm, rk = _nm_rk(g, k)
                    state['events'].insert(0, (now, '＋', nm, rk, n))
                    if not preview:
                        HIST.push(nm, rk, '＋', n)
            else:
                now = time.strftime('%H:%M:%S')
                for key in cur:
                    if cur[key] > prev.get(key, 0):
                        g, k = key
                        nm, rk = _nm_rk(g, k)
                        state['events'].insert(0, (now, '＋', nm, rk, cur[key]))
                        if not preview:
                            HIST.push(nm, rk, '＋', cur[key])
                for key in prev:
                    if cur.get(key, 0) < prev[key]:
                        g, k = key
                        nm, rk = _nm_rk(g, k)
                        state['events'].insert(0, (now, '－', nm, rk, cur.get(key, 0)))
                        if not preview:
                            HIST.push(nm, rk, '－', cur.get(key, 0))
            state['events'] = state['events'][:22]

            state['known'] = cur
            if HIST.dirty:
                HIST.save()

            state['meta'] = (clones, protos, parts)
            state['prev_render'] = prev
            render_list(cur, total, clones, protos, parts, prev)
            if 'v_live' not in U:
                # 实时页尚未构建（停留在其他页签）时，状态栏也要正常刷新
                try:
                    U['stat'].config(text=f'实例 {clones}   预制体 {protos}   部件 {parts}'
                                          f'   {time.strftime("%H:%M:%S")}')
                except Exception:
                    pass
            if not preview:
                ensure_hub()
            if U.get('tab') == 'pos':
                update_pos()

            state['after'] = root.after(250 if U.get('tab') == 'pos' else 700, tick)
        except Exception as e:
            try:
                U['stat'].config(text=f'错误: {e}')
            except Exception:
                pass
            state['after'] = root.after(2000, tick)

    tick()

    if '--selftest' in sys.argv:
        def _dump():
            print('--- UI 自检 ---')
            print('窗口:', root.winfo_width(), 'x', root.winfo_height())
            print('统计:', U['v_live'].cget('text'), '/', U['v_kind'].cget('text'),
                  '/', U['v_show'].cget('text'))
            print('状态:', U['stat'].cget('text'))
            rows = []
            for i, (r, bar, rar_l, nm_l, num_l) in enumerate(U['ROWS']):
                if nm_l.cget('text'):
                    rows.append(f"  {rar_l.cget('text'):<2} {nm_l.cget('text'):<24} {num_l.cget('text')}")
            print('列表:')
            print('\n'.join(rows[:8]) if rows else '  (空)')

            # 页签
            for tb in ('hist', 'codex', 'pos', 'cfg', 'live'):
                show_tab(tb)
                root.update()
            print('页签切换 OK')

            # 图鉴页检查
            show_tab('codex')
            root.update()
            uf = U['codex_unlock'].get() if 'codex_unlock' in U else '?'
            n_cells = len(state.get('codex_view') or [])
            print(f'图鉴页: 解锁={uf}  条目={n_cells}  位置={U["codex_pos"].cget("text") if "codex_pos" in U else "-"}')
            _fl = U.get('codex_filters') or {}
            print(f'  筛选框: {list(_fl)}')
            for _k, _v in (('region', '禾夏'), ('season', '冬季'), ('time', '夜晚'), ('weather', '雨天')):
                if _k in _fl:
                    _fl[_k].set(_v)
                    refresh_codex()
                    print(f'  {_k}={_v} -> {len(state.get("codex_view") or [])} 条')
                    _fl[_k].set('全部')
            U['codex_unlock'].set('全部')
            refresh_codex()
            print(f'  解锁=全部 -> {len(state.get("codex_view") or [])} 条')
            _cv = U.get('codex_canvas')
            if _cv:
                print(f'  全部时 scrollregion: {_cv.cget("scrollregion")}  可视高: {_cv.winfo_height()}')
            # 只留 2 条，确认不能滚
            U['codex_search'].set('螯龙虾')
            refresh_codex()
            print(f'  搜"螯龙虾" -> {len(state.get("codex_view") or [])} 条')
            if _cv:
                print(f'  少量时 scrollregion: {_cv.cget("scrollregion")}  可视高: {_cv.winfo_height()}')
            U['codex_search'].set('')
            U['codex_unlock'].set(uf)
            refresh_codex()
            _t = CODEX[0] if CODEX else None
            if _t:
                _ph84 = _icon_photo(_t.get('id', ''), 84)
                _ph96 = _icon_photo(_t.get('id', ''), 96)
                print(f'  首条: {_t["name"]} id={_t.get("id")!r} 图84={bool(_ph84)} 图96={bool(_ph96)}')
                print(f'  文件存在: {os.path.exists(os.path.join(ICON_DIR, "Texture2D", ICONS.get(_t.get("id",""), "")))}')
            show_tab('live')
            root.update()

            # 主题
            for th in ('light', 'clear', 'dark'):
                CFG['theme'] = th
                rebuild()
                root.update()
                filled = sum(1 for (r, b, rl, nl, num) in U['ROWS'] if nl.cget('text'))
                cur_tab = U.get('tab')
                print(f'主题 {th} OK  页签={cur_tab}  列表行={filled}')
            print('历史条数:', len(HIST.events))
            sys.stdout.flush()
            if TRAY['icon']:
                try:
                    TRAY['icon'].stop()
                except Exception:
                    pass
            try:
                root.destroy()
            except Exception:
                pass
            os._exit(0)
        root.after(2500, _dump)

    root.mainloop()
    if h:
        k32.CloseHandle(h)
    return 0


if __name__ == '__main__':
    sys.exit(main())
