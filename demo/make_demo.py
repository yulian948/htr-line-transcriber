# -*- coding: utf-8 -*-
"""Генерує демонстраційний набір: «скан» сторінки, вирізані рядки, реєстр і чернетки.

Сторінку не скановано, а намальовано шрифтом, схожим на рукописний, тому набір можна вільно поширювати.
Текст: Т. Шевченко, «Садок вишневий коло хати» (1847), у написанні, наближеному до автографа.

Запуск (з кореня репозиторію): python demo/make_demo.py
"""
import csv
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/SnellRoundhand.ttc",  # macOS
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",  # Linux
]

# дипломатичний шар (як у «чистовому» автографі), нормалізований шар, чернетка з видання за правилами
LINES = [
    ("Садокъ вишневый коло хаты,", "Садок вишневий коло хати,", "Садокъ вишневый коло хаты,"),
    ("Хрущи надъ вишнями гудуть,", "Хрущі над вишнями гудуть,", "Хрущи надъ вишнями гудуть,"),
    ("Плугатари зъ плугами йдуть,", "Плугатарі з плугами йдуть,", "Плугатары зъ плугами йдуть,"),
    ("Спивають идучи дивчата,", "Співають ідучи дівчата,", "Спивають идучы дивчата,"),
    ("А матери вечерять ждуть.", "А матері вечерять ждуть.", "А матери вечерять ждуть."),
    ("Семья вечеря коло хаты,", "Сімʼя вечеря коло хати,", "Симъя вечеря коло хаты,"),
    ("Вечирня зиронька встае.", "Вечірня зіронька встає.", "Вечирня зиронька встае."),
]
TITLE = "Садокъ вишневый"


def main():
    font_path = next(p for p in FONT_CANDIDATES if Path(p).exists())
    font = ImageFont.truetype(font_path, 54)
    title_font = ImageFont.truetype(font_path, 62)
    rnd = random.Random(1847)

    W, H, LEFT, TOP, STEP = 1400, 1050, 120, 230, 105
    page = Image.new("RGB", (W, H), (236, 226, 202))
    noise = Image.effect_noise((W, H), 18).convert("RGB")
    page = Image.blend(page, noise, 0.06)
    draw = ImageDraw.Draw(page)
    ink = (52, 40, 30)
    draw.text((W // 2, 120), TITLE, font=title_font, fill=ink, anchor="mm")

    boxes = []
    for k, (dipl, _, _) in enumerate(LINES):
        x = LEFT + rnd.randint(-8, 30)
        y = TOP + k * STEP + rnd.randint(-6, 6)
        draw.text((x, y), dipl, font=font, fill=ink)
        x0, y0, x1, y1 = draw.textbbox((x, y), dipl, font=font)
        boxes.append((x0 - 14, y0 - 16, x1 + 14, y1 + 14))
    page = page.filter(ImageFilter.GaussianBlur(0.6))

    slug = "demo"
    (HERE / "scans" / slug).mkdir(parents=True, exist_ok=True)
    (HERE / "lines").mkdir(exist_ok=True)
    page.save(HERE / "scans" / slug / f"{slug}_0001.jpg", quality=85)

    with open(HERE / "lines.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["line_id", "slug", "idx", "x0", "y0", "x1", "y1"])
        for k, b in enumerate(boxes, 1):
            lid = f"demo_{k:02d}"
            w.writerow([lid, slug, 1, *b])
            page.crop(b).save(HERE / "lines" / f"{lid}.jpg", quality=90)

    with open(HERE / "drafts.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["line_id", "draft_diplomatic", "draft_normalized"])
        for k, (_, norm, draft) in enumerate(LINES, 1):
            w.writerow([f"demo_{k:02d}", draft, norm])
    print("demo ready:", HERE)


if __name__ == "__main__":
    main()
