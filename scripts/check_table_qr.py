"""Decode a served table QR SVG to verify the actual destination URL."""
import re
import sys
from urllib.request import urlopen

import cv2
import numpy as np


url = sys.argv[1]
svg = urlopen(url, timeout=10).read().decode()
size = int(re.search(r'viewBox="0 0 (\d+) \d+"', svg).group(1))
modules = np.full((size, size), 255, dtype=np.uint8)
for x, y, right, down, left in re.findall(r"M(\d+),(\d+)H(\d+)V(\d+)H(\d+)z", svg):
    modules[int(y):int(down), int(x):int(right)] = 0
bitmap = cv2.resize(modules, (size * 12, size * 12), interpolation=cv2.INTER_NEAREST)
value, _, _ = cv2.QRCodeDetector().detectAndDecode(bitmap)
if not value:
    raise SystemExit("Could not decode QR SVG")
print(value)
