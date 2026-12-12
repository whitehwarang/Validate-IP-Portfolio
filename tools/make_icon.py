"""packaging/icon.ico 생성(표준 라이브러리만, 외부 이미지 없음). 실행: python tools/make_icon.py"""
from __future__ import annotations

import struct
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "packaging" / "icon.ico"
BLUE, WHITE, CLEAR = (0x8C, 0x4E, 0x1F, 0xFF), (0xFF, 0xFF, 0xFF, 0xFF), (0, 0, 0, 0)  # BGRA


def pixel(x: float, y: float) -> tuple:
    """0~1 좌표: 둥근 파란 사각형 위에 흰 체크 표시."""
    r = 0.18
    cx = min(max(x, r), 1 - r)
    cy = min(max(y, r), 1 - r)
    if (x - cx) ** 2 + (y - cy) ** 2 > r * r:
        return CLEAR
    # 체크 표시: (0.25,0.52)→(0.43,0.70)→(0.76,0.32)
    def near(ax, ay, bx, by, w=0.075):
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        return (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2 <= w * w
    if near(0.25, 0.52, 0.43, 0.70) or near(0.43, 0.70, 0.76, 0.32):
        return WHITE
    return BLUE


def bmp(size: int) -> bytes:
    rows = []
    for py in range(size - 1, -1, -1):  # BMP는 아래 행부터
        rows.append(b"".join(bytes(pixel((px + 0.5) / size, (py + 0.5) / size)) for px in range(size)))
    xor = b"".join(rows)
    and_row = ((size + 31) // 32) * 4
    mask = b"\x00" * and_row * size
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(xor) + len(mask), 0, 0, 0, 0)
    return header + xor + mask


def main():
    sizes = [16, 32, 48, 256]
    images = [bmp(s) for s in sizes]
    out = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    for s, img in zip(sizes, images):
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(img), offset)
        offset += len(img)
    OUT.write_bytes(out + b"".join(images))
    print(f"{OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
