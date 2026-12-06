"""PCSX2 の HostFS (`host:`) で起動する出力（ISO の代わり。proto_stage3.py の `--hostfs`）。

出力フォルダ:
    popn14.elf          これを PCSX2 で起動する（ディスクは入れない）
    MODULES/*           起動時に読む IOPRP と IRX
    ICON/*              メモリーカード用アイコン
    IMAGE.DAT, SDP.DAT
    SD/NNNN.{bank,chart,bgm,bin}   SD.DAT の中身を 1 ファイルずつ（NNNN は SD ファイル表の番号）
    hostfs_files.tsv    書き出したファイルの一覧（大きさと、SD は曲のジャンル名）

仕組み（empress-megamix の仮想ディスクと同じ考え方。REPORT.md 10 節）:
  ゲームの LBA の世界はそのままにして、読み込みスレッドが呼ぶ libcdvd の 4 関数
  (sceCdRead / Sync / DiskReady / GetError) の `jal` を拡張セグメント内の自前コードへ向ける。
  区間表 {開始 LBA, セクタ数, パス} で読み先のファイルを決め、ゲームに残っている Sony の
  sceOpen / sceLseek / sceRead / sceClose で読む。区間のないセクタと、ファイルの終わりより後は 0。
  ファイルは 2GB 未満であること（PCSX2 の HostFS の lseek は 32 ビット）。
"""
import hashlib, os, struct

from mips import Asm, jal_word

ELF_OUT = 'popn14.elf'                 # PCSX2 は拡張子 .elf で ELF 起動と判定する
MANIFEST = 'hostfs_files.tsv'

# ---- pop'n 14 ELF (VA)
SCE_OPEN, SCE_CLOSE, SCE_LSEEK, SCE_READ = 0x110bb0, 0x110e40, 0x110fb8, 0x1111f8
PRINTF, MEMSET = 0x10e388, 0x1247d8
CD_CALLBACK = 0x135130                 # sceCdCallback に登録される完了コールバック (a0 = 1: 読み込み完了)
# (jal のある VA, 元の呼び先, 差し替え先ラベル)
HOOKS = [(0x1352d4, 0x11a7f0, 'read'),      # sceCdRead
         (0x135308, 0x119db8, 'sync'),      # sceCdSync
         (0x135320, 0x119db8, 'sync'),
         (0x135258, 0x11a5d0, 'ready'),     # sceCdDiskReady
         (0x135178, 0x11a9d0, 'error')]     # sceCdGetError
# sceCdInit の引数を SCECdINIT(0) から SCECdINoD(1) へ（ディスクを待たない）
CDINIT_ARGS = [0x1423fc, 0x14245c]
MOVE_A0_ZERO, LI_A0_1 = 0x0000202d, 0x24040001
MODULES = ['IOPRP310.IMG', 'SIO2MAN.IRX', 'MCMAN.IRX', 'MCSERV.IRX', 'PADMAN.IRX', 'LIBSD.IRX',
           'SDDRVIOP.IRX']             # 起動処理が `cdrom0:` のパスで読むもの
# ゲーム内のファイル表: 15 件 x 32 バイト (name*, 0, 開始 LBA, 0, 終了 LBA, 0, セクタ数, 0)
FILE_TAB_VA, FILE_TAB_N, FILE_TAB_REC = 0x21a830, 15, 32
SKIP_FILES = {'SLPM_667.42', 'SDALLD.DAT', 'IMAGE.DAT', 'SDP.DAT', 'SD.DAT'}   # 個別に扱うか、読まないもの

# ---- 常駐データ
ENTRY = struct.Struct('<II24s')        # 区間表 1 件: 開始 LBA, セクタ数, "host:..." (NUL 終端)
NFD = 4                                # 開いたままにするファイル数 (LRU)
ST_PENDING, ST_ERROR, ST_COUNT, ST_CLOCK = 0x00, 0x04, 0x08, 0x0c
ST_LASTERR, ST_READS, ST_ERRORS, ST_FDS = 0x10, 0x14, 0x18, 0x20       # FDS: {区間, fd, 使用順} x NFD
ST_SIZE = ST_FDS + NFD * 12
CODE_SIZE = 0x600
SECTOR = 2048
CD_ERR_READ = 0x30                     # SCECdErREAD
MAX_FILE = 0x7fffffff


def _asm(base, st, table, msg_hello, msg_read):
    """仮想ディスクの MIPS コード。read は読み込みスレッドから呼ばれ、読み終えてから戻る。"""
    a = Asm(base)
    saved = ['ra', 's0', 's1', 's2', 's3', 's4', 's5', 's6', 's7']

    def prologue(regs):
        a.op('addiu', 'sp', 'sp', -((len(regs) * 8 + 15) & ~15))
        for i, r in enumerate(regs):
            a.op('sd', r, i * 8, 'sp')

    def epilogue(regs):
        for i, r in enumerate(regs):
            a.op('ld', r, i * 8, 'sp')
        a.op('jr', 'ra')
        a.op('addiu', 'sp', 'sp', (len(regs) * 8 + 15) & ~15)

    def branch(target):
        a.op('beq', 'zero', 'zero', target)

    # s32 ready(mode): 常に SCECdComplete
    a.label('ready')
    a.op('jr', 'ra'); a.op('addiu', 'v0', 'zero', 2)

    # s32 error(): 直前の読み込みの結果
    a.label('error')
    a.li('t0', st)
    a.op('jr', 'ra'); a.op('lw', 'v0', ST_ERROR, 't0')

    # s32 sync(mode): 読み込みは終わっているので、ここで完了コールバックを呼ぶ
    # （呼び出し元がキューの状態を「読み込み中」にした後でなければならない）
    a.label('sync')
    prologue(['ra'])
    a.li('t0', st)
    a.op('lw', 't1', ST_PENDING, 't0')
    a.op('beq', 't1', 'zero', 'sync_end'); a.nop()
    a.op('sw', 'zero', ST_PENDING, 't0')
    a.op('jal', CD_CALLBACK); a.op('addiu', 'a0', 'zero', 1)
    a.label('sync_end')
    a.move('v0', 'zero')
    epilogue(['ra'])

    # find(lba) -> v0 = 区間表の行 (なければ 0), v1 = lba より後で始まる最初の区間の LBA (なければ -1)
    a.label('find')
    a.li('t0', table)
    a.li('t1', st); a.op('lw', 't1', ST_COUNT, 't1')
    a.move('t2', 'zero'); a.move('t3', 't1')
    a.label('bs')                                  # t2 = 開始 LBA <= lba の行数
    a.op('sltu', 't4', 't2', 't3')
    a.op('beq', 't4', 'zero', 'bs_end'); a.nop()
    a.op('addu', 't4', 't2', 't3'); a.op('srl', 't4', 't4', 1)
    a.op('sll', 't5', 't4', 5); a.op('addu', 't5', 't0', 't5')
    a.op('lw', 't6', 0, 't5')
    a.op('sltu', 't7', 'a0', 't6')
    a.op('bne', 't7', 'zero', 'bs_left'); a.nop()
    branch('bs'); a.op('addiu', 't2', 't4', 1)
    a.label('bs_left')
    branch('bs'); a.move('t3', 't4')
    a.label('bs_end')
    a.op('addiu', 'v1', 'zero', -1)
    a.op('sltu', 't4', 't2', 't1')
    a.op('beq', 't4', 'zero', 'no_next'); a.nop()
    a.op('sll', 't5', 't2', 5); a.op('addu', 't5', 't0', 't5')
    a.op('lw', 'v1', 0, 't5')
    a.label('no_next')
    a.op('beq', 't2', 'zero', 'miss'); a.nop()
    a.op('addiu', 't4', 't2', -1)
    a.op('sll', 't5', 't4', 5); a.op('addu', 'v0', 't0', 't5')
    a.op('lw', 't6', 0, 'v0'); a.op('lw', 't7', 4, 'v0')
    a.op('addu', 't6', 't6', 't7')
    a.op('sltu', 't4', 'a0', 't6')
    a.op('bne', 't4', 'zero', 'find_ret'); a.nop()
    a.label('miss')
    a.move('v0', 'zero')
    a.label('find_ret')
    a.op('jr', 'ra'); a.nop()

    # open(行) -> v0 = fd。開いているファイルは使い回し、いちばん古いものを閉じる
    regs = ['ra', 's0', 's1']
    a.label('open')
    prologue(regs)
    a.move('s0', 'a0')
    a.li('t0', st)
    a.op('lw', 't1', ST_CLOCK, 't0'); a.op('addiu', 't1', 't1', 1); a.op('sw', 't1', ST_CLOCK, 't0')
    a.op('addiu', 't2', 't0', ST_FDS)
    a.move('t3', 'zero')
    a.move('s1', 't2')                             # 追い出し候補
    a.label('o_scan')
    a.op('lw', 't4', 0, 't2')
    a.op('bne', 't4', 's0', 'o_next'); a.nop()
    a.op('sw', 't1', 8, 't2')
    branch('o_ret'); a.op('lw', 'v0', 4, 't2')
    a.label('o_next')
    a.op('lw', 't4', 8, 't2'); a.op('lw', 't5', 8, 's1')
    a.op('sltu', 't6', 't4', 't5'); a.op('movn', 's1', 't2', 't6')
    a.op('addiu', 't3', 't3', 1); a.op('slti', 't6', 't3', NFD)
    a.op('bne', 't6', 'zero', 'o_scan'); a.op('addiu', 't2', 't2', 12)
    a.op('lw', 't4', 0, 's1')
    a.op('beq', 't4', 'zero', 'o_new'); a.nop()
    a.op('jal', SCE_CLOSE); a.op('lw', 'a0', 4, 's1')
    a.op('sw', 'zero', 0, 's1'); a.op('sw', 'zero', 8, 's1')
    a.label('o_new')
    a.op('addiu', 'a0', 's0', 8)
    a.op('addiu', 'a1', 'zero', 1)                 # SCE_RDONLY
    a.op('jal', SCE_OPEN); a.move('a2', 'zero')
    a.op('bltz', 'v0', 'o_ret'); a.nop()           # 開けない（表示は read 側）
    a.li('t0', st); a.op('lw', 't1', ST_CLOCK, 't0')
    a.op('sw', 's0', 0, 's1'); a.op('sw', 'v0', 4, 's1')
    branch('o_ret'); a.op('sw', 't1', 8, 's1')
    a.label('o_ret')
    epilogue(regs)

    # drop(行): 読み込みに失敗したファイルを閉じて、次の読み直しで開き直す
    regs = ['ra', 's0', 's1']
    a.label('drop')
    prologue(regs)
    a.li('s0', st + ST_FDS)
    a.move('s1', 'zero')
    a.label('d_scan')
    a.op('lw', 't0', 0, 's0')
    a.op('bne', 't0', 'a0', 'd_next'); a.nop()
    a.op('jal', SCE_CLOSE); a.op('lw', 'a0', 4, 's0')
    a.op('sw', 'zero', 0, 's0')
    branch('d_ret'); a.op('sw', 'zero', 8, 's0')
    a.label('d_next')
    a.op('addiu', 's1', 's1', 1); a.op('slti', 't0', 's1', NFD)
    a.op('bne', 't0', 'zero', 'd_scan'); a.op('addiu', 's0', 's0', 12)
    a.label('d_ret')
    epilogue(regs)

    # flush(): CPU で書いた 0 をメモリへ書き戻す (FlushCache(0))
    a.label('flush')
    a.op('addiu', 'v1', 'zero', 100)
    a.move('a0', 'zero')
    a.op('syscall')
    a.op('jr', 'ra'); a.nop()

    # s32 read(lba a0, sectors a1, buf a2, mode a3): 常に 1 (受け付けた)。成否は error() で返す
    # s0 lba, s1 残りセクタ, s2 書き込み先, s3 今回のセクタ数, s4 位置, s5 fd, s6 残りバイト, s7 行
    a.label('read')
    prologue(saved)
    a.move('s0', 'a0'); a.move('s1', 'a1'); a.move('s2', 'a2')
    a.li('t0', st)
    a.op('lw', 't1', ST_READS, 't0')
    a.op('bne', 't1', 'zero', 'r_started'); a.nop()
    a.li('a0', msg_hello)
    a.op('jal', PRINTF); a.op('lw', 'a1', ST_COUNT, 't0')
    a.label('r_started')
    a.li('t0', st)
    a.op('lw', 't1', ST_READS, 't0'); a.op('addiu', 't1', 't1', 1); a.op('sw', 't1', ST_READS, 't0')
    a.op('sw', 'zero', ST_ERROR, 't0')
    a.label('r_loop')
    a.op('blez', 's1', 'r_done'); a.nop()
    a.op('jal', 'find'); a.move('a0', 's0')
    a.op('beq', 'v0', 'zero', 'r_gap'); a.move('s7', 'v0')
    a.op('lw', 't0', 0, 's7'); a.op('lw', 't1', 4, 's7')
    a.op('addu', 't0', 't0', 't1'); a.op('subu', 's3', 't0', 's0')
    a.op('sltu', 't2', 's1', 's3'); a.op('movn', 's3', 's1', 't2')
    a.op('jal', 'open'); a.move('a0', 's7')
    a.op('bltz', 'v0', 'r_fail'); a.move('s5', 'v0')
    a.op('lw', 't0', 0, 's7'); a.op('subu', 't0', 's0', 't0'); a.op('sll', 's4', 't0', 11)
    a.move('a0', 's5'); a.move('a1', 's4')
    a.op('jal', SCE_LSEEK); a.move('a2', 'zero')
    a.op('bne', 'v0', 's4', 'r_fail'); a.nop()
    a.op('sll', 's6', 's3', 11); a.move('s4', 's2')
    a.label('r_chunk')
    a.move('a0', 's5'); a.move('a1', 's4')
    a.op('jal', SCE_READ); a.move('a2', 's6')
    a.op('bltz', 'v0', 'r_fail'); a.nop()
    a.op('beq', 'v0', 'zero', 'r_eof'); a.nop()
    a.op('addu', 's4', 's4', 'v0'); a.op('subu', 's6', 's6', 'v0')
    a.op('bgtz', 's6', 'r_chunk'); a.nop()
    branch('r_next'); a.nop()
    a.label('r_eof')                               # ファイルの終わりより後は 0
    a.move('a0', 's4'); a.move('a1', 'zero')
    a.op('jal', MEMSET); a.move('a2', 's6')
    a.op('jal', 'flush'); a.nop()
    branch('r_next'); a.nop()
    a.label('r_gap')                               # どのファイルでもない範囲は次の区間まで 0
    a.op('subu', 's3', 'v1', 's0')
    a.op('sltu', 't2', 's1', 's3'); a.op('movn', 's3', 's1', 't2')
    a.move('a0', 's2'); a.move('a1', 'zero')
    a.op('jal', MEMSET); a.op('sll', 'a2', 's3', 11)
    a.op('jal', 'flush'); a.nop()
    a.label('r_next')
    a.op('addu', 's0', 's0', 's3')
    a.op('sll', 't0', 's3', 11); a.op('addu', 's2', 's2', 't0')
    a.op('subu', 's1', 's1', 's3')
    branch('r_loop'); a.nop()
    a.label('r_fail')                              # ゲーム側は読み直すので、同じ LBA の表示は 1 回だけ
    a.li('t0', st)
    a.op('addiu', 't1', 'zero', CD_ERR_READ); a.op('sw', 't1', ST_ERROR, 't0')
    a.op('lw', 't2', ST_ERRORS, 't0'); a.op('addiu', 't2', 't2', 1); a.op('sw', 't2', ST_ERRORS, 't0')
    a.op('lw', 't3', ST_LASTERR, 't0')
    a.op('beq', 't3', 's0', 'r_quiet'); a.nop()
    a.op('sw', 's0', ST_LASTERR, 't0')
    a.li('a0', msg_read)
    a.move('a1', 's0')
    a.op('jal', PRINTF); a.op('addiu', 'a2', 's7', 8)
    a.label('r_quiet')
    a.op('jal', 'drop'); a.move('a0', 's7')
    a.label('r_done')
    a.li('t0', st)
    a.op('addiu', 't1', 'zero', 1); a.op('sw', 't1', ST_PENDING, 't0')
    a.op('addiu', 'v0', 'zero', 1)
    epilogue(saved)
    return a


class HostFS:
    """patch() で ELF と拡張セグメントを書き換え、レイアウト決定後に write() で出力する。"""

    def __init__(self, elf, ext, fo, max_files):
        """拡張セグメントに常駐コードと区間表（max_files 件まで）を置き、フックを書く。
        ヒープの開始位置（拡張セグメントの終わり）を決める前に呼ぶこと。"""
        def word(v):
            return struct.unpack_from('<I', elf, fo(v))[0]

        def put(v, w):
            struct.pack_into('<I', elf, fo(v), w)

        self.max_files = max_files
        st = ext.va(ext.alloc(ST_SIZE))
        self.state_o = st - ext.va(0)
        self.table_o = ext.alloc(max_files * ENTRY.size)
        msgs = [ext.string(s) for s in (b'hostfs: virtual disc ready (%d files)\n',
                                        b'hostfs: cannot read lba %u (%s)\n')]
        code_o = ext.alloc(CODE_SIZE)
        asm = _asm(ext.va(code_o), st, ext.va(self.table_o), *msgs)
        code = asm.assemble()
        assert len(code) <= CODE_SIZE, hex(len(code))
        ext.b[code_o:code_o + len(code)] = code
        for site, old, label in HOOKS:
            assert word(site) == jal_word(old), 'hostfs hook %x: %08x' % (site, word(site))
            put(site, jal_word(asm.addr(label)))
        for site in CDINIT_ARGS:
            assert word(site) == MOVE_A0_ZERO, 'hostfs sceCdInit %x: %08x' % (site, word(site))
            put(site, LI_A0_1)
        for name in MODULES:
            old = b'cdrom0:\\MODULES\\' + name.encode() + b';1\0'
            assert elf.count(old) == 1, name
            at = elf.index(old)
            new = b'host:MODULES/' + name.encode()
            elf[at:at + len(old)] = new + bytes(len(old) - len(new))
        print('hostfs: code %#x (%d bytes), extent table %#x (%d entries max)' % (
            ext.va(code_o), len(code), ext.va(self.table_o), max_files))

    def write(self, outdir, i14, elf, fo, seg_off, sd_tab, sd_slot, sd_new, sd_base,
              img_lba, image_blob, sdp_lba, sdp_blob, labels):
        """区間表を ELF に書き、出力フォルダを作る。

        sd_tab: SD ファイル表（SD.DAT の先頭 = LBA sd_base からのセクタ番号）。番号 sd_slot - 1 は隙間、
        sd_slot 以降が sd_new。labels: {SD ファイル番号: 曲名など}。"""
        files = []                     # (相対パス, 開始 LBA または None, セクタ数, 中身を返す関数, 説明)
        for k in range(FILE_TAB_N):
            w = struct.unpack_from('<8I', elf, fo(FILE_TAB_VA + k * FILE_TAB_REC))
            at = fo(w[0])
            name = bytes(elf[at:elf.index(b'\0', at)]).decode('ascii').split(';')[0].lstrip('\\')
            rel = name.replace('\\', '/')
            if rel in SKIP_FILES:
                continue
            r = i14.find('/' + rel)
            assert r, rel
            lba = None if rel.startswith('MODULES/') else w[2]     # モジュールはパスで読む（区間表は不要）
            files.append((rel, lba, w[6], lambda r=r: i14.read(r['lba'], r['size']), ''))
        for rel, lba, blob in (('IMAGE.DAT', img_lba, image_blob), ('SDP.DAT', sdp_lba, sdp_blob)):
            files.append((rel, lba, _secs(len(blob)), lambda b=blob: b, ''))
        for i in range(len(sd_tab) - 1):
            n = sd_tab[i + 1] - sd_tab[i]
            if i == sd_slot - 1 or n == 0:
                continue
            if i < sd_slot - 1:
                get = lambda i=i, n=n: i14.read(sd_base + sd_tab[i], n * SECTOR)
                head = i14.read(sd_base + sd_tab[i], 4)
            else:
                b = sd_new[i - sd_slot]
                assert _secs(len(b)) == n, i
                get = lambda b=b: bytes(b) + bytes(-len(b) % SECTOR)
                head = b[:4]
            files.append(('SD/%04d.%s' % (i, _kind(head)), sd_base + sd_tab[i], n, get, labels.get(i, '')))

        extents = sorted((f for f in files if f[1] is not None), key=lambda f: f[1])
        assert len(extents) <= self.max_files
        end = 0
        table = bytearray()
        for rel, lba, n, _, _ in extents:
            assert lba >= end, 'hostfs extents overlap at %s' % rel
            end = lba + n
            path = b'host:' + rel.encode('ascii')
            assert len(path) < 24, rel
            table += ENTRY.pack(lba, n, path)
        at = seg_off + self.table_o
        elf[at:at + len(table)] = table
        struct.pack_into('<I', elf, seg_off + self.state_o + ST_COUNT, len(extents))

        os.makedirs(outdir, exist_ok=True)
        old, old_hash, man_time = _read_manifest(outdir)
        written, same, total, rows = 0, 0, 0, []
        for rel, _, _, get, label in files + [(ELF_OUT, None, 0, lambda: bytes(elf), '')]:
            data = get()
            assert len(data) <= MAX_FILE, '%s is 2 GB or larger' % rel
            h = hashlib.sha1(data).hexdigest()
            if _update(os.path.join(outdir, *rel.split('/')), data, h, old_hash.get(rel), man_time):
                written += 1
            else:
                same += 1
            total += len(data)
            rows.append((rel, len(data), label.replace('\t', ' '), h))
        stale = old - {r[0] for r in rows}      # 前回の出力にだけあるファイルは消す
        for rel in stale:
            p = os.path.join(outdir, *rel.split('/'))
            if os.path.isfile(p):
                os.remove(p)
        with open(os.path.join(outdir, MANIFEST), 'w', encoding='utf-8', newline='\n') as f:
            f.write('path\tbytes\tlabel\tsha1\n')
            for row in rows:
                f.write('%s\t%d\t%s\t%s\n' % row)
        print('hostfs: %s: %d files (%.2f GB), %d written, %d unchanged, %d removed' % (
            outdir, len(rows), total / 1e9, written, same, len(stale)))
        print('hostfs: boot %s (PCSX2: Enable Host Filesystem, no disc)' % os.path.join(outdir, ELF_OUT))


def _secs(n):
    return (n + SECTOR - 1) // SECTOR


def _kind(head):
    return {b'\x77\x70\x02\x00': 'bank', b'\x65\x66\x01\x00': 'bank', b'\x20\x00\x00\x00': 'chart',
            b'\x01\x00\x64\x08': 'bgm'}.get(bytes(head), 'bin')


def _update(path, data, h=None, old_h=None, man_time=None):
    """中身が違うときだけ書き換える。書いたら True。
    前回の一覧のハッシュ（old_h）と同じで、ファイルの大きさが同じ・一覧より後に書き換えられていなければ、読まずに同じとみなす。"""
    try:
        st = os.stat(path)
        if h and h == old_h and st.st_size == len(data) and man_time is not None and st.st_mtime <= man_time:
            return False
        if st.st_size == len(data):
            with open(path, 'rb') as f:
                if f.read() == data:
                    return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)
    return True


def _read_manifest(outdir):
    """前回書き出したファイル（このモジュールが作る場所のものだけ）、そのハッシュ、一覧を書いた時刻。"""
    out, hashes, man_time = set(), {}, None
    path = os.path.join(outdir, MANIFEST)
    try:
        man_time = os.stat(path).st_mtime
        with open(path, encoding='utf-8') as f:
            head = next(f, '').rstrip('\n').split('\t')
            hcol = head.index('sha1') if 'sha1' in head else None
            for line in f:
                cols = line.rstrip('\n').split('\t')
                rel = cols[0]
                parts = rel.split('/')
                if rel and ':' not in rel and '\\' not in rel and not any(p in ('', '.', '..') for p in parts):
                    out.add(rel)
                    if hcol is not None and len(cols) > hcol:
                        hashes[rel] = cols[hcol]
    except OSError:
        pass
    return out, hashes, man_time


def song_labels(elf14, fo, song_va, song_rec, n_songs, songs, banks, extras):
    """SD ファイル番号 -> ジャンル名（一覧用）。pop'n 14 の曲は曲テーブル、追加曲は songs から。
    extras: [(pop'n 14 の曲番号, 追加した SD ファイル番号の並び)]（既存曲に足した譜面）。"""
    out = {}

    def text(b):
        return bytes(b).decode('cp932', 'replace').replace('\t', ' ').replace('\n', ' ')

    for k in range(n_songs):
        o = fo(song_va + k * song_rec)
        genre, chart = struct.unpack_from('<I', elf14, o)[0], struct.unpack_from('<I', elf14, o + 0x4c)[0]
        if genre and chart:
            at = fo(genre)
            name = text(elf14[at:elf14.index(b'\0', at)])
            for i in (chart - 1, chart, chart + 1):
                out[i] = "pop'n 14 #%d %s" % (k, name)
    for s, first in zip(songs, banks):
        for j in range(len(s.sd_files)):
            out[first + j] = "pop'n %s %s" % (s.ver, text(s.genre))
    for k, nums in extras:
        at = fo(struct.unpack_from('<I', elf14, fo(song_va + k * song_rec))[0])
        name = text(elf14[at:elf14.index(b'\0', at)])
        for i in nums:
            out[i] = "pop'n 14 #%d %s (added charts)" % (k, name)
    return out
