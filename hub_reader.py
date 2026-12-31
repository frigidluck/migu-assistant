# -*- coding: utf-8 -*-
"""米谷位置 Hub — 外部只读实时显示生物位置（管理员运行）

数据来源（全部外部 ReadProcessMemory，只读）:
  EntityManagerCore -> component arrays (Transform 20515 / Root 20733)
  Transform +0xE0 = 世界坐标 xyz
  Root +0x68 = 资产路径, +0x20 = FastData -> +0x20 configId
  lcfish(1466) + lcFishMove(22648) -> 逻辑鱼位置/配置
  EntityData(35044) -> 个体星级(sizeScale_)、colorId_、isFishKing_、level_
  PlayerSyncData -> 玩家 guid -> Transform -> 玩家坐标
  Proto.CodexData -> 图鉴真实进度 (id, maxStars, 炫彩, 最大体型)
  HYGCameraManager(1674) -> 相机位置/四元数 -> 世界坐标转屏幕坐标
"""
import ctypes, ctypes.wintypes as wt, struct, json, os, re, sys, time, math, threading

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------- 本地数据 ----------------
codex_rows = json.load(open(os.path.join(HERE, 'codex.json'), encoding='utf-8'))
KEY2INFO = {r['id']: r for r in codex_rows if r.get('id')}
ID2CN = json.load(open(os.path.join(HERE, 'id2cn.json'), encoding='utf-8'))
ICONS = json.load(open(os.path.join(HERE, 'icons', 'index.json'), encoding='utf-8'))
CFG2KEY = {}
for _k, _fn in ICONS.items():
    _m = re.match(r'^(\d+)_', _fn or '')
    if _m:
        CFG2KEY[int(_m.group(1))] = _k

def species_name(cfg):
    key = CFG2KEY.get(cfg)
    if not key:
        return None
    info = KEY2INFO.get(key)
    if info:
        return info['name']
    return ID2CN.get(key, key)

def species_rank(cfg):
    key = CFG2KEY.get(cfg)
    info = KEY2INFO.get(key) if key else None
    return info['rank'] if info else '白'

RANK_COLOR = {'金': '#fbbf24', '紫': '#c084fc', '白': '#f1f5f9', '炫彩': '#ff56d8'}
KEY2CFG = {}
for _cfg, _key in CFG2KEY.items():
    KEY2CFG.setdefault(_key, _cfg)

# ---------------- Win32 ----------------
k32 = ctypes.WinDLL('kernel32', use_last_error=True)
user32 = ctypes.WinDLL('user32', use_last_error=True)
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]; k32.OpenProcess.restype = wt.HANDLE
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.ReadProcessMemory.restype = wt.BOOL
k32.K32EnumProcessModules.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
k32.K32EnumProcessModules.restype = wt.BOOL
k32.K32GetModuleFileNameExW.argtypes = [wt.HANDLE, wt.HMODULE, wt.LPWSTR, wt.DWORD]
k32.K32GetModuleFileNameExW.restype = wt.DWORD

class MBI(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p), ('AllocationBase', ctypes.c_void_p),
                ('AllocationProtect', wt.DWORD), ('Alignment1', wt.DWORD),
                ('RegionSize', ctypes.c_size_t), ('State', wt.DWORD), ('Protect', wt.DWORD),
                ('Type', wt.DWORD), ('Alignment2', wt.DWORD)]

k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
k32.VirtualQueryEx.restype = ctypes.c_size_t

PTRMASK = (1 << 55) - 1

def find_pid():
    import subprocess
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq PetitPlanet.exe', '/FO', 'CSV', '/NH'],
                         capture_output=True, text=True, errors='replace').stdout
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[0].startswith('PetitPlanet'):
            return int(parts[1])
    return 0

class Game:
    def __init__(self, pid):
        self.pid = pid
        self.h = k32.OpenProcess(0x0410, False, pid)
        if not self.h:
            raise OSError('OpenProcess failed err=%d' % ctypes.get_last_error())
        self._asset_cache = {}
        self._cls_fields_cache = {}
        self._comp_vals = {}
        self._comp_fs = {}
        self.ident = {}
        self.fish = []
        self.edata = {}
        self.codex = {}
        self.core = 0
        self.cam = 0
        self.player_guid = 0
        self._discover()

    def rd(self, a, n):
        buf = ctypes.create_string_buffer(n); got = ctypes.c_size_t(0)
        ok = k32.ReadProcessMemory(self.h, ctypes.c_void_p(a), buf, ctypes.c_size_t(n), ctypes.byref(got))
        if not ok or got.value < n:
            return None
        return buf.raw[:n]
    def rq(self, a):
        b = self.rd(a, 8); return struct.unpack('<Q', b)[0] if b else 0
    def r32(self, a):
        b = self.rd(a, 4); return struct.unpack('<I', b)[0] if b else 0
    def r16(self, a):
        b = self.rd(a, 2); return struct.unpack('<H', b)[0] if b else 0

    def _scan_classes(self, klass_list, limit=20000):
        klasses = [int(k) for k in klass_list if k]
        hits = {k: [] for k in klasses}
        if not klasses:
            return hits
        try:
            import numpy as np
        except Exception:
            np = None
        if np is not None:
            targets = np.array(klasses, dtype=np.uint64)
            tmin = int(targets.min()); tmax = int(targets.max())
        # 1) 先枚举候选内存块（VirtualQueryEx 很快）
        chunks = []
        addr = 0x70000000000
        CH = 4 << 20
        while addr < 0x80000000000:
            mbi = MBI()
            if not k32.VirtualQueryEx(self.h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
                addr += 0x1000; continue
            b0 = mbi.BaseAddress or 0; s0 = mbi.RegionSize
            if mbi.State == 0x1000 and mbi.Type == 0x20000 and (mbi.Protect & 0xFF) in (2, 4, 6, 8):
                off = 0
                while off < s0:
                    chunks.append((b0 + off, min(CH, s0 - off)))
                    off += CH
            nxt = b0 + s0
            addr = nxt if nxt > addr else addr + 0x1000

        # 2) 分块并行扫描（ReadProcessMemory 释放 GIL）
        def scan_part(part, out):
            for a, n in part:
                data = self.rd(a, n)
                if not data:
                    continue
                if np is not None:
                    arr = np.frombuffer(data, dtype='<u8')
                    m = (arr >= tmin) & (arr <= tmax)
                    idxs = np.flatnonzero(m)
                    if len(idxs):
                        vals = arr[idxs]
                        for k in klasses:
                            if len(out[k]) >= limit:
                                continue
                            sel = idxs[vals == k]
                            for i in sel[:limit - len(out[k])]:
                                out[k].append(a + int(i) * 8)
                else:
                    for k in klasses:
                        if len(out[k]) >= limit:
                            continue
                        needle = struct.pack('<Q', k); st = 0
                        while len(out[k]) < limit:
                            i = data.find(needle, st)
                            if i < 0: break
                            if i % 8 == 0: out[k].append(a + i)
                            st = i + 8

        nw = 1
        if np is not None and len(chunks) >= 16:
            nw = min(4, max(1, (os.cpu_count() or 2) - 1))
            if len(chunks) < nw * 4:
                nw = 1
        if nw <= 1:
            scan_part(chunks, hits)
            return hits
        lock = threading.Lock()

        def worker(part):
            local = {k: [] for k in klasses}
            scan_part(part, local)
            with lock:
                for k in klasses:
                    room = limit - len(hits[k])
                    if room > 0 and local[k]:
                        hits[k].extend(local[k][:room])

        ths = [threading.Thread(target=worker, args=(chunks[i::nw],), daemon=True) for i in range(nw)]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        return hits

    def _scan_class(self, klass, limit=4000):
        return self._scan_classes([klass], limit).get(klass, [])

    def _sstr(self, tag):
        if not tag or (tag >> 63):
            return ''
        size = tag >> 55; ptr = tag & PTRMASK
        try:
            d = self.rd(ptr, size if size else 128)
            if not d: return ''
            if not size: d = d.split(b'\0', 1)[0]
            return d.decode('utf-8', 'replace')
        except Exception:
            return ''

    def _cls_fields(self, klass_ptr):
        if klass_ptr in self._cls_fields_cache:
            return self._cls_fields_cache[klass_ptr]
        b = self.rd(klass_ptr, 0x128)
        out = {}
        if b:
            q = lambda o: struct.unpack_from('<Q', b, o)[0]
            fc = struct.unpack_from('<H', b, 0x118)[0]; fp = q(0x68)
            if fp and fc < 3000:
                fb = self.rd(fp, fc * 32)
                if fb:
                    for i in range(fc):
                        rt, parent, nt, off, z = struct.unpack_from('<QQQII', fb, i * 32)
                        name = self._sstr(nt)
                        if name:
                            out[name] = off ^ 0x1eddc48c
        self._cls_fields_cache[klass_ptr] = out
        return out

    def _type_index_of(self, tp_ptr):
        b = self.rd(tp_ptr, 16)
        if not b: return None
        value, attrs, t, mods = struct.unpack('<QHBB', b[:12])
        if t in (0x11, 0x12):
            return (value - self.meta - 0x3251d84) // 92
        return None

    def _dictionary(self, p, stride):
        if not p: return []
        n = self.r32(p + 0x20); a = self.rq(p + 0x18)
        if not a or n > 400000: return []
        raw = self.rd(a + 32, n * stride)
        if not raw: return []
        return [raw[i*stride:(i+1)*stride] for i in range(n) if struct.unpack_from('<i', raw, i*stride)[0] >= 0]

    # ---- 发现 ----
    def _discover(self):
        arr = (wt.HMODULE * 4096)(); need = wt.DWORD(0)
        k32.K32EnumProcessModules(self.h, arr, ctypes.sizeof(arr), ctypes.byref(need))
        base = 0
        for i in range(need.value // 8):
            fp = ctypes.create_unicode_buffer(520)
            k32.K32GetModuleFileNameExW(self.h, arr[i], fp, 520)
            if fp.value.lower().endswith('gameassembly.dll'):
                base = int(arr[i]); break
        self.base = base
        self.meta = self.rq(base + 0x54dad78)
        self.table = self.rq(base + 0x54dada0)
        raw = self.rd(self.table, 0xf156 * 8)
        self.classes = struct.unpack('<%dQ' % 0xf156, raw)
        self.core_klass = self.classes[2436]
        self.codex_klass = self.classes[38755]
        self.codex_creature_klass = self.classes[36663]
        self.sync_klass = self.classes[29948]
        self.cam_klass = self.classes[1674]
        self.fish_klass = self.classes[1466]
        self.move_klass = self.classes[22648]
        self.ed_klass = self.classes[35044]

        hits = self._scan_classes([self.core_klass, self.sync_klass, self.cam_klass,
                                   self.codex_klass, self.fish_klass, self.move_klass, self.ed_klass],
                                  limit=20000)

        # core
        best = (0, 0)
        for p in hits.get(self.core_klass, [])[:64]:
            ad = self.rq(p + 0x100)
            if not ad: continue
            n = self.r32(ad + 0x20)
            if 0 < n < 100000 and n > best[0]:
                best = (n, p)
        if not best[1]:
            raise RuntimeError('EntityManagerCore not found')
        self.core = best[1]
        self._refresh_comp_vals()

        # player
        self.player_sync = self.player_uid = 0
        for p in hits.get(self.sync_klass, [])[:64]:
            uid = self.r32(p + 0x8c); guid = self.rq(p + 0x68)
            if uid >= 1000000 and guid:
                self.player_sync, self.player_uid, self.player_guid = p, uid, guid
                break

        # camera
        self.cam = hits.get(self.cam_klass, [None])[0] or 0

        self.scan_codex(hits.get(self.codex_klass, [])[:8000])
        self.scan_specials(hits)

    def _refresh_comp_vals(self):
        comp_dict = self.rq(self.core + 0x40)
        vals = {}
        for raw in self._dictionary(comp_dict, 24):
            key, val = struct.unpack_from('<QQ', raw, 8)
            if not key or not val: continue
            try:
                idx = self._type_index_of(self.rq(key + 16))
            except Exception:
                idx = None
            if idx in (20515, 20733, 14758):
                vals[idx] = val
        self._comp_vals = vals
        for idx, val in vals.items():
            if val not in self._comp_fs:
                self._comp_fs[val] = self._cls_fields(self.rq(val))

    def _array_map(self, idx):
        val = self._comp_vals.get(idx)
        if not val: return {}
        fs = self._comp_fs.get(val) or self._cls_fields(self.rq(val))
        if not fs: return {}
        count = self.r32(val + fs.get('_count', 0))
        items = self.rq(val + fs.get('_components', 0))
        ids = self.rq(val + fs.get('_indexToId', 0))
        if not count or count > 400000 or not items or not ids: return {}
        gb = self.rd(ids + 32, count * 8)
        if not gb: return {}
        stride = self.r16(self.rq(items) + 0x116)
        if stride != 8: return {}
        vb = self.rd(items + 32, count * 8)
        if not vb: return {}
        gp = struct.unpack('<%dQ' % count, gb)
        vp = struct.unpack('<%dQ' % count, vb)
        return dict(zip(gp, vp))

    def _active_set(self):
        ad = self.rq(self.core + 0x100)
        if not ad: return set()
        out = set()
        for raw in self._dictionary(ad, 32):
            out.add(struct.unpack_from('<Q', raw, 16)[0])
        return out

    # ---- 身份 ----
    def _asset_of(self, ap):
        if not ap: return ''
        if ap in self._asset_cache: return self._asset_cache[ap]
        n = self.r32(ap + 16)
        s = ''
        if 0 < n < 4096:
            b = self.rd(ap + 20, n * 2)
            if b: s = b.decode('utf-16-le', 'replace')
        self._asset_cache[ap] = s
        return s

    @staticmethod
    def _category_of(asset):
        if not asset: return 'unknown'
        for tag, cat in (('/6_Ore/', 'mineral'), ('/Item/', 'item'), ('/1_Tree/', 'tree'), ('/3_Flower/', 'flower'),
                         ('/2_Bush/', 'bush'), ('/11_Crop/', 'crop'), ('/4_Grass/', 'grass'),
                         ('/7_Mushroom/', 'mushroom'), ('/8_Shell/', 'shell'), ('/12_Reef/', 'reef'),
                         ('/13_Seaplants/', 'seaplant'), ('/5_DuckWeed/', 'duckweed'), ('/9_Building/', 'building'),
                         ('/Furniture/', 'furniture'), ('/GameplayEntity/', 'gameplay'),
                         ('/Creature/', 'creature'), ('/Avatar/', 'avatar'), ('/Character/', 'npc')):
            if tag in asset: return cat
        if asset.startswith('Avatar/GoodAvatar'): return 'player'
        if asset.startswith('Scene/'): return 'scene'
        if asset.startswith('Mesh/'): return 'mesh'
        return 'other'

    def refresh_identity(self, rm):
        for guid, root in rm.items():
            cur = self.ident.get(guid)
            if cur and cur[0] == root:
                continue
            blk = self.rd(root + 0x20, 0x50)
            if not blk: continue
            fd = struct.unpack_from('<Q', blk, 0)[0]
            asset_ptr = struct.unpack_from('<Q', blk, 0x48)[0]
            asset = self._asset_of(asset_ptr)
            cfg = self.r32(fd + 0x20) if fd else 0
            self.ident[guid] = (root, asset, self._category_of(asset), cfg)
        for g in list(self.ident):
            if g not in rm:
                self.ident.pop(g, None)

    def scan_codex(self, hits=None):
        if hits is None:
            hits = self._scan_class(self.codex_klass, 8000)
        out = {}
        for obj in hits:
            try:
                detail = self.rq(obj + 0x20)
                if not detail: continue
                if self.rq(detail) != self.codex_creature_klass: continue
                cfg = self.r32(obj + 0x48)
                if cfg < 1000: continue
                stars = self.r32(detail + 0x54)
                flags = self.rd(detail + 0x50, 2)
                var = flags[0] if flags else 0
                mx = flags[1] if flags and len(flags) > 1 else 0
                cur = out.get(cfg)
                if cur is None or stars > cur['stars']:
                    out[cfg] = dict(stars=stars, variant=var, maxsize=mx, obj=obj)
            except Exception:
                continue
        self.codex = out
        return out

    # ---- 鱼类 / 个体 EntityData ----
    def scan_specials(self, hits=None):
        if hits is None:
            hits = self._scan_classes([self.fish_klass, self.move_klass, self.ed_klass], limit=20000)
        moves = {}
        for p in hits.get(self.move_klass, []):
            lf = self.rq(p + 0x60)
            if lf:
                moves.setdefault(lf, p + 0x90)
        fish = []
        for lf in hits.get(self.fish_klass, []):
            try:
                fast_obj = self.rq(lf + 0x20)
                cfg = self.r32(fast_obj + 0x20) if fast_obj else 0
                fid = self.rq(lf + 0x30)
                serial = self.r32(lf + 0x38)
                fish.append(dict(lf=lf, cfg=cfg, fid=fid, serial=serial, pos_addr=moves.get(lf)))
            except Exception:
                continue
        ed = {}
        for p in hits.get(self.ed_klass, []):
            try:
                cfg = self.r32(p + 0x18c)
                if not (40000 <= cfg <= 46000): continue
                guid = self.rq(p + 0x208)
                sb = self.rd(p + 0x1e8, 8)
                scale = struct.unpack('<d', sb)[0] if sb else None
                color = self.r32(p + 0x1d4)
                kb = self.rd(p + 0x1ad, 1); king = kb[0] if kb else 0
                lvl = self.r32(p + 0x250)
                star = 0
                if scale and scale > 0:
                    star = 3 if scale >= 90 else (2 if scale >= 30 else 1)
                rec = dict(scale=scale, star=star, color=color, king=king, level=lvl, cfg=cfg)
                ed[guid] = rec
                ed[(cfg, guid)] = rec
            except Exception:
                continue
        for f in fish:
            e = ed.get((f['cfg'], f['fid']))
            if e:
                f.update(star=e['star'], color=e['color'], king=e['king'], scale=e['scale'])
        self.fish = fish
        self.edata = ed
        return fish

    def cam_state(self):
        if not self.cam:
            return None
        b = self.rd(self.cam + 0x13c, 12)
        q = self.rd(self.cam + 0x110, 16)
        if not b or not q:
            return None
        px, py, pz = struct.unpack('<3f', b)
        qx, qy, qz, qw = struct.unpack('<4f', q)
        return (px, py, pz), (qx, qy, qz, qw)

    def read_frame(self):
        if not self.core or self.rq(self.core) != self.core_klass:
            self._discover()
        active = self._active_set()
        tm = self._array_map(20515)
        rm = self._array_map(20733)
        self.refresh_identity(rm)
        return active, tm, rm


def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return (aw*bx + ax*bw + ay*bz - az*by,
            aw*by - ax*bz + ay*bw + az*bx,
            aw*bz + ax*by - ay*bx + az*bw,
            aw*bw - ax*bx - ay*by - az*bz)

def qrot(q, v):
    vq = (v[0], v[1], v[2], 0.0)
    r = qmul(qmul(q, vq), (-q[0], -q[1], -q[2], q[3]))
    return r[:3]



def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return (aw*bx + ax*bw + ay*bz - az*by,
            aw*by - ax*bz + ay*bw + az*bx,
            aw*bz + ax*by - ay*bx + az*bw,
            aw*bw - ax*bx - ay*by - az*bz)

def qrot(q, v):
    vq = (v[0], v[1], v[2], 0.0)
    r = qmul(qmul(q, vq), (-q[0], -q[1], -q[2], q[3]))
    return r[:3]
