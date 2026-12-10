"""画出桌面图标「听力体验版」的图案，写进 web/art/trial-shortcut.ico；也能先看「桌面上会画成什么样」。

为什么要有（2026-12-10）：第一版图标是从预热配图上裁的一块照片，owner 说「太难看了，换个简洁一点的」；
四版纯图形的候选里他挑了耳机（D63）。图案是照网站的配色用代码现画的：深墨圆角底＋琥珀色耳机。以后要改
粗细、改颜色、挪位置，改这个文件、重跑一条命令，不用再拿图去裁。

怎么画：一切在 24×24 的格子上量，先放大 k 倍画、再缩回真实尺寸，边缘就平滑了（不用矢量库）。
每一档尺寸都是照自己的尺寸现画的，不是从大图缩的：小尺寸下线条要加粗才看得清。

跑法：
  <pywork python> pipeline/draw_shortcut_icon.py                    重写 web/art/trial-shortcut.ico
  <pywork python> pipeline/draw_shortcut_icon.py --preview <png>    现在这个脚本画的图案到了桌面上是什么样（带着
                                                                Windows 盖的小箭头），先拿给 owner 看，他点头再重写
  <pywork python> pipeline/draw_shortcut_icon.py --preview <png> <某个 .lnk>
                                                                那个快捷方式现在显示的是什么（换完图标以后核对用）
"""

import base64
import ctypes
import math
import shutil
import subprocess
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ICON = ROOT / "web" / "art" / "trial-shortcut.ico"

INK = (0x11, 0x13, 0x18)          # 圆角底的下沿，同 web/style.css 的 --ink
INK_TOP = (0x1D, 0x21, 0x2A)      # 圆角底的上沿：上浅下深，一点点渐变
AMBER = (0xF2, 0xA9, 0x4E)        # 耳机，同 --amber

SIZES = (256, 128, 96, 80, 64, 48, 40, 32, 24, 20, 16)    # 像素。owner 的屏幕是 200% 缩放，桌面图标显示 96 像素——这一档必须有
GRID = 24                         # 下面的坐标都在这个格子上量
TILE_IN = 0.8                     # 圆角底四周留的空
TILE_RADIUS = 5.6                 # 圆角底的圆角

# 耳机为什么偏上、不居中：Windows 给每个快捷方式的左下角盖一个蓝色小箭头。让系统自己合成了一遍量过，
# 32、64、96 像素三档一个样——横着占 0–41%、竖着占 59–100%。居中画的话左边耳罩的大半被它盖掉，
# 所以整机抬到这条线以上（tests/test_stable_copy.py 的 A107 守着这一点）。
CX = 12.0                         # 左右居中
BOTTOM = 13.7                     # 耳罩的下沿（箭头从 14.2 起，留一点缝）
BAND_X, BAND_Y = 7.3, 5.6         # 头梁：开口朝下的半个椭圆，量的是线条的中心（横半径、竖半径）
DROP = 5.05                       # 耳罩从椭圆中心往下垂这么多
STROKE = 2.4                      # 头梁的线宽
CUP_OUT, CUP_IN = 0.1, 2.5        # 耳罩：比头梁的外沿再多出去一点、往里多出这么多（合起来是耳罩的宽）
CUP_JOIN = 0.6                    # 耳罩的上沿比头梁的端点高这么多，把端头接住
CUP_RADIUS = 1.8                  # 耳罩的圆角


class _Pen:
    """在放大 k 倍的画布上按格子坐标画，finish() 缩回真实尺寸。颜色画在一张不透明的图上，形状画在另一张
    黑白的蒙版上，两张各自缩小再合起来——透明的边缘就不会发黑。"""

    def __init__(self, size: int, k: int):
        self.size = size
        self.n = size * k
        self.s = self.n / GRID            # 一格等于多少像素
        self.img = Image.new("RGB", (self.n, self.n), INK)
        self.mask = Image.new("L", (self.n, self.n), 0)
        self.d = ImageDraw.Draw(self.img)
        self.m = ImageDraw.Draw(self.mask)

    def _pt(self, x, y):
        return (x * self.s, y * self.s)

    def tile(self):
        column = Image.new("RGB", (1, self.n))
        for y in range(self.n):
            f = y / (self.n - 1)
            column.putpixel((0, y), tuple(round(a + (b - a) * f) for a, b in zip(INK_TOP, INK)))
        x0, y0 = self._pt(TILE_IN, TILE_IN)
        x1, y1 = self._pt(GRID - TILE_IN, GRID - TILE_IN)
        self.m.rounded_rectangle((x0, y0, x1, y1), radius=TILE_RADIUS * self.s, fill=255)
        self.img.paste(column.resize((self.n, self.n)), (0, 0), self.mask)

    def band(self, cx, cy, rx, ry, w):
        """有宽度的半个椭圆（上半圈）：外沿从左到右走一遍，内沿从右往左走回来，围成一条线。"""
        angles = [math.pi * (1 + i / 360) for i in range(361)]
        outer = [self._pt(cx + (rx + w / 2) * math.cos(a), cy + (ry + w / 2) * math.sin(a)) for a in angles]
        inner = [self._pt(cx + (rx - w / 2) * math.cos(a), cy + (ry - w / 2) * math.sin(a)) for a in angles]
        self.d.polygon(outer + inner[::-1], fill=AMBER)

    def cup(self, x0, y0, x1, y1, radius):
        self.d.rounded_rectangle((*self._pt(x0, y0), *self._pt(x1, y1)), radius=radius * self.s, fill=AMBER)

    def finish(self):
        small = self.img.resize((self.size, self.size), Image.LANCZOS)
        alpha = self.mask.resize((self.size, self.size), Image.LANCZOS)
        return Image.merge("RGBA", (*small.split(), alpha))


def headphones(p):
    stroke = STROKE + (0.3 if p.size < 48 else 0) + (0.2 if p.size < 24 else 0)
    cy = BOTTOM - DROP
    p.band(CX, cy, BAND_X, BAND_Y, stroke)
    for side in (-1, 1):                                      # 左耳罩、右耳罩
        end = CX + side * BAND_X                              # 头梁这一端的中心
        x_out = end - side * (stroke / 2 + CUP_OUT)
        x_in = end + side * (stroke / 2 + CUP_IN)
        p.cup(min(x_out, x_in), cy - CUP_JOIN, max(x_out, x_in), BOTTOM, CUP_RADIUS)


def draw(size):
    """这一档尺寸的图：透明底上一个圆角色块，上面一副耳机。"""
    p = _Pen(size, k=8 if size >= 128 else 24 if size < 48 else 12)
    p.tile()
    headphones(p)
    return p.finish()


def frames():
    """[(像素, 图)]，从大到小。"""
    return [(size, draw(size)) for size in SIZES]


def write(path=ICON):
    """写 .ico：每一档一张，都是 PNG 压的（十一档一共 40 KB 上下）。"""
    made = frames()
    made[0][1].save(path, format="ICO", sizes=[(size, size) for size, _ in made], append_images=[im for _, im in made[1:]])
    return made


# ---------- 桌面上会画成什么样：让系统自己合成 ----------
#
# 资源管理器画桌面上的图标不是自己去读 .ico：它从系统的几份图标列表里取（每个显示尺寸一份），快捷方式的
# 小箭头也从同一份列表里取、盖在左下角。2026-12-10 给 owner 挑图的预览是自己画的干净图案，没带着这个箭头，
# 桌面上左边的耳罩被盖掉大半。所以预览不自己画箭头，照资源管理器的取法取一遍，拿到的是真会画出来的那张。


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


_IID_IL = _GUID()                                                     # IImageList
_IID_IL.Data1, _IID_IL.Data2, _IID_IL.Data3 = 0x46EB5926, 0x582E, 0x4017
for _i, _b in enumerate(b"\x9F\xDF\xE8\x99\x8D\xAA\x09\x50"):
    _IID_IL.Data4[_i] = _b


class _SHFILEINFOW(ctypes.Structure):
    _fields_ = [("hIcon", wintypes.HICON), ("iIcon", ctypes.c_int), ("dwAttributes", wintypes.DWORD),
                ("szDisplayName", wintypes.WCHAR * 260), ("szTypeName", wintypes.WCHAR * 80)]


class _ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]


class _BITMAP(ctypes.Structure):                                      # 得写全：系统照这个大小往里填
    _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
                ("bmBits", wintypes.LPVOID)]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


_WIN = None


def _windows():
    """Windows 的几份接口和它们的参数类型，只说明一次。句柄和指针一样宽，不说明的话 64 位下会溢出。"""
    global _WIN
    if _WIN is None:
        shell32, user32, gdi32, comctl32 = (ctypes.WinDLL(name) for name in ("shell32", "user32", "gdi32", "comctl32"))
        try:
            shcore = ctypes.WinDLL("shcore")
            shcore.SetProcessDpiAwareness(2)                         # 按真实像素要：200% 的屏上，桌面那份图标列表是 96 像素；
            mode = ctypes.c_int()                                    # 不说的话系统按 100% 虚报，给的是 48 像素的那份
            shcore.GetProcessDpiAwareness(None, ctypes.byref(mode))
            if mode.value == 0:
                raise RuntimeError("这个进程已经按「不管缩放」在跑，系统只给缩小过的图标列表；换一个新进程再看")
        except OSError:
            pass                                                      # 很老的系统没有 shcore：照默认给
        comctl32.ImageList_GetIcon.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.UINT]
        comctl32.ImageList_GetIcon.restype = wintypes.HICON
        user32.GetIconInfo.argtypes = [wintypes.HICON, ctypes.POINTER(_ICONINFO)]
        user32.GetIconInfo.restype = wintypes.BOOL
        user32.DestroyIcon.argtypes = [wintypes.HICON]
        user32.GetDC.argtypes = [wintypes.HDC]
        user32.GetDC.restype = wintypes.HDC
        user32.ReleaseDC.argtypes = [wintypes.HDC, wintypes.HDC]
        gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
        gdi32.GetObjectW.restype = ctypes.c_int
        gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                                    ctypes.POINTER(_BITMAPINFOHEADER), wintypes.UINT]
        gdi32.GetDIBits.restype = ctypes.c_int
        gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
        gdi32.DeleteObject.restype = wintypes.BOOL
        shell32.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_SHFILEINFOW), wintypes.UINT, wintypes.UINT]
        shell32.SHGetFileInfoW.restype = ctypes.c_size_t
        shell32.SHGetImageList.argtypes = [ctypes.c_int, ctypes.POINTER(_GUID), ctypes.POINTER(wintypes.HANDLE)]
        shell32.SHGetImageList.restype = ctypes.c_long
        # 列表是系统给的 COM 对象，用完调它自己的 Release（vtable 第 3 项）；拿 CoTaskMemFree 去放会把堆弄坏
        release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)
        _WIN = shell32, user32, gdi32, comctl32, release
    return _WIN


def _image_of(hicon) -> Image.Image:
    """HICON 里的图，取成 RGBA。"""
    _, user32, gdi32, _, _ = _windows()
    info = _ICONINFO()
    if not user32.GetIconInfo(hicon, ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        bm = _BITMAP()
        gdi32.GetObjectW(info.hbmColor, ctypes.sizeof(bm), ctypes.byref(bm))
        w, h = bm.bmWidth, bm.bmHeight
        header = _BITMAPINFOHEADER(biSize=ctypes.sizeof(_BITMAPINFOHEADER), biWidth=w, biHeight=-h, biPlanes=1, biBitCount=32)
        buf = ctypes.create_string_buffer(w * h * 4)
        hdc = user32.GetDC(None)
        try:
            gdi32.GetDIBits(hdc, info.hbmColor, 0, h, buf, ctypes.byref(header), 0)
        finally:
            user32.ReleaseDC(None, hdc)
        return Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).copy()
    finally:
        gdi32.DeleteObject(info.hbmMask)
        gdi32.DeleteObject(info.hbmColor)


def shell_view(link: Path) -> dict[int, Image.Image]:
    """资源管理器画这个快捷方式用的几张图：{像素: 图}，都带着系统盖上去的小箭头。"""
    shell32, user32, _, comctl32, release = _windows()
    icon, by_index, with_overlay = 0x100, 0x4000, 0x40             # SHGFI_ICON | SHGFI_SYSICONINDEX | SHGFI_OVERLAYINDEX
    info = _SHFILEINFOW()
    if not shell32.SHGetFileInfoW(str(link), 0, ctypes.byref(info), ctypes.sizeof(info), icon | by_index | with_overlay):
        raise ctypes.WinError(ctypes.get_last_error())
    user32.DestroyIcon(info.hIcon)
    index, arrow = info.iIcon & 0xFFFF, (info.iIcon >> 24) & 0xFF   # 图在列表里的号；箭头的号在最上面一个字节
    view = {}
    for which in range(5):                                          # 0 大、1 小、2 特大、3 系统小、4 巨
        himl = wintypes.HANDLE()
        if shell32.SHGetImageList(which, ctypes.byref(_IID_IL), ctypes.byref(himl)) != 0 or not himl:
            continue
        try:
            hicon = comctl32.ImageList_GetIcon(himl, index, 1 | arrow << 8)    # 1 = 透明底；箭头的号挪到第 8 位起
        finally:
            vtable = ctypes.cast(himl, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            release(vtable[2])(himl)
        if hicon:
            try:
                img = _image_of(hicon)
            finally:
                user32.DestroyIcon(hicon)
            view[img.width] = img
    return view


def link_to(ico: Path, folder: Path) -> Path:
    """在 folder 里放一个指着这个图标的快捷方式（拿给系统看用）。"""
    folder.mkdir(parents=True, exist_ok=True)
    link = folder / (ico.stem + ".lnk")
    quote = lambda p: str(p).replace("/", "\\").replace("'", "''")
    script = (f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{quote(link)}');"
              f"$s.TargetPath = '{quote(sys.executable)}'; $s.IconLocation = '{quote(ico)},0'; $s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", base64.b64encode(script.encode("utf-16-le")).decode()],
                   check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return link


def preview(out: Path, link: Path | None = None) -> Path:
    """存一张「桌面上会画成什么样」的图。不给 link：看现在这个脚本画的图案；给了：看那个快捷方式现在显示的。"""
    if link is None:
        work = Path(tempfile.mkdtemp(prefix="lm-icon-preview-"))
        try:
            ico = work / ICON.name
            write(ico)
            view = shell_view(link_to(ico, work))
        finally:
            shutil.rmtree(work, ignore_errors=True)
    else:
        view = shell_view(link)
    desk = max(s for s in view if s <= 96)                          # 桌面用的那一档（200% 的屏上是 96）
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 22)
    except OSError:
        font = ImageFont.load_default()
    sheet = Image.new("RGB", (760, 470), (235, 233, 228))
    d = ImageDraw.Draw(sheet)
    d.rectangle((0, 0, sheet.width, 150), fill=(34, 38, 48))        # 上面一条深色：桌面上的样子（实际大小）
    x = 36
    for size, text in ((desk, "听力体验版"), (64, "64"), (32, "32")):
        sheet.paste(view[size], (x, 14), view[size])
        d.text((x, 14 + size + 6), text, font=font, fill=(255, 255, 255))
        x += max(size, 110) + 40
    big = view[desk].resize((desk * 3, desk * 3), Image.NEAREST)    # 下面放大三倍看清楚
    sheet.paste(big, (36, 170), big)
    if link is None:                                                # 看的是现在画的图案：把不带箭头的原图也放上来对比
        plain = draw(128)
        sheet.paste(plain, (470, 200), plain)
        d.text((470, 340), "图案本身（没有小箭头）", font=font, fill=(40, 40, 44))
    else:
        d.text((36, 170 + desk * 3 + 6), str(link), font=font, fill=(90, 90, 94))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["--preview"]:
        target = Path(sys.argv[2])
        print(f"预览存在 {preview(target, Path(sys.argv[3]) if len(sys.argv) > 3 else None)}")
    else:
        made = write()
        print(f"写了 {ICON}：{'、'.join(str(size) for size, _ in made)} 像素共 {len(made)} 档，{ICON.stat().st_size // 1024} KB")
