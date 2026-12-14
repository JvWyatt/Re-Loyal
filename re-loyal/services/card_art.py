"""PNG de tarjeta y banner Wallet, sin descargar URLs arbitrarias desde el servidor."""
import hashlib
import io
import json
import math
import os
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps
from domain.program import contrast_color, progress_style
from services.public_image import public_image
from services.wallet_design import preview


def font(size):
    try:
        return ImageFont.truetype('DejaVuSans.ttf', size)
    except OSError:
        return ImageFont.load_default()


def brand_defaults(name):
    """Arte inicial neutro por negocio: nunca reutilizar la marca de otro tenant."""
    image = Image.new('RGBA', (660, 660), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((25, 25, 635, 635), fill='#F2F5E9', outline='#183E37', width=12)
    draw.text((330, 330), name[:1].upper(), fill='#183E37', font=font(230), anchor='mm')
    output = io.BytesIO()
    image.save(output, 'PNG')
    return {'logo': output.getvalue()}


def local_image(uri, assets, uploads):
    if uri.startswith('/assets/'):
        path = Path(assets) / Path(uri).name
    elif uri.startswith('/media/'):
        path = Path(uploads) / Path(uri).name
    else:
        return None
    try:
        with Image.open(path) as image:
            return image.convert('RGBA')
    except (OSError, ValueError):
        return None


# Google recomienda 1032×812 para el hero (evitar franjas finas); Apple `storeCard`: 375×144 pt a 3x.
SIZES = {'google': (1032, 812), 'apple': (1125, 432)}
BAR_HEIGHT = {'google': 336, 'apple': 360}  # composición de la barra, centrada en el lienzo
ART_VERSION = 3  # súbelo si cambia el dibujo: invalida la caché de imágenes


def fit_grid(goal, width, height):
    """Columnas/filas que dan el icono más grande dentro del lienzo (la última fila va centrada)."""
    best = None
    for cols in range(1, goal + 1):
        rows = -(-goal // cols)
        cell = min((width * .86) / (cols + (cols - 1) * .22), (height * .80) / (rows + (rows - 1) * .22))
        if best is None or cell > best[0] + 1:
            best = (cell, cols, rows)
    return best[1], best[2], int(min(best[0], 230))


SUPERSAMPLE = 4  # bordes circulares suaves
GOLD = (242, 183, 5, 255)  # anillo del sello final especial


def load_mark(program, key, assets, uploads):
    uri = program.get(key) or ''
    mark = local_image(uri, assets, uploads)
    if mark is None and key == 'logo' and uri.startswith('https://'):
        mark = public_image(uri)
    return mark


def star_mark():
    """Imagen del sello final cuando el comercio no elige otra: no obliga a subir nada."""
    image = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
    points = [(256 + (240 if i % 2 == 0 else 100) * math.sin(i * math.pi / 5),
               268 - (240 if i % 2 == 0 else 100) * math.cos(i * math.pi / 5)) for i in range(10)]
    ImageDraw.Draw(image).polygon(points, fill=(0, 0, 0, 255))
    return image


def classify(mark):
    """(imagen sin márgenes, tipo). 'full': ya es un disco/foto y se recorta para llenar el círculo;
    'mono': icono de un color, se pinta sobre un disco lleno; 'color': icono a color sobre blanco."""
    mark = mark.convert('RGBA')
    box = mark.getchannel('A').point(lambda v: 255 if v > 24 else 0).getbbox()
    if box:
        mark = mark.crop(box)
    sample = ImageOps.fit(mark, (64, 64))
    pixels = sample.load()
    inside = [pixels[x, y] for x in range(64) for y in range(64) if (x - 31.5) ** 2 + (y - 31.5) ** 2 <= 30 ** 2]
    solid = [p for p in inside if p[3] > 200]
    square = abs(mark.width - mark.height) <= max(mark.width, mark.height) * .12
    if square and len(solid) >= len(inside) * .86:
        return mark, 'full'
    if not solid:
        return mark, 'color'
    spread = max(max(p[c] for p in solid) - min(p[c] for p in solid) for c in range(3))
    return mark, 'mono' if spread < 48 else 'color'


def stamp_disc(mark, kind, diameter, *, earned, ink, background, muted, special=False):
    """Un espacio de la cartilla: el círculo entero queda relleno, vacío o completado."""
    size = diameter * SUPERSAMPLE
    mask = Image.new('L', (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    if kind == 'full':
        art = ImageOps.fit(mark, (size, size), method=Image.Resampling.LANCZOS)
        if earned:
            disc = Image.new('RGBA', (size, size), (255, 255, 255, 255))
            disc.alpha_composite(art)
        else:
            disc = Image.new('RGBA', (size, size), (*muted, 255))
            faded = art.convert('L').convert('RGBA')
            faded.putalpha(art.getchannel('A').point(lambda v: round(v * .22)))
            disc.alpha_composite(faded)
    else:
        fill = ink if (kind == 'mono' and earned) else ((255, 255, 255, 255) if earned else (*muted, 255))
        disc = Image.new('RGBA', (size, size), fill)
        glyph = ImageOps.contain(mark, (int(size * .66), int(size * .66)), method=Image.Resampling.LANCZOS)
        alpha = glyph.getchannel('A')
        if kind == 'mono' or not earned:
            paint = Image.new('RGBA', glyph.size, background)
            paint.putalpha(alpha if earned else alpha.point(lambda v: round(v * .38)))
            glyph = paint
        disc.alpha_composite(glyph, ((size - glyph.width) // 2, (size - glyph.height) // 2))
    if special:
        # El anillo se pinta encima del borde: distingue el sello final sin dejar huecos.
        ImageDraw.Draw(disc).ellipse((0, 0, size - 1, size - 1), outline=GOLD, width=max(SUPERSAMPLE * 4, size // 14))
    disc.putalpha(mask)
    return disc.resize((diameter, diameter), Image.Resampling.LANCZOS)


def render_progress_art(program, balance, assets, uploads, card=None, *, target='google'):
    """Cartilla de sellos o barra de progreso compartida por Wallet y tarjeta web (sin PII)."""
    goal = program['goal']
    balance = max(0, min(int(balance), goal))
    style = progress_style(program, goal)
    target = target if target in SIZES else 'google'
    width, height = SIZES[target]
    background = program['primary']
    image = Image.new('RGBA', (width, height), background)
    draw = ImageDraw.Draw(image)
    ink = contrast_color(background)
    rgb = tuple(int(background[index:index + 2], 16) for index in (1, 3, 5))
    muted = tuple(round(channel * .42 + 255 * .58) for channel in rgb)
    if style == 'bar':
        band, offset = BAR_HEIGHT[target], (height - BAR_HEIGHT[target]) // 2
        margin, bar_h = int(width * .07), int(band * (.26 if band > 300 else .30))
        top = offset + (band - bar_h) // 2 + int(band * .10)
        draw.text((width // 2, offset + int(band * .22)), f'{balance} / {goal}', fill=ink,
                  font=font(int(band * .20)), anchor='mm')
        draw.rounded_rectangle((margin, top, width - margin, top + bar_h), radius=bar_h // 2, fill=muted)
        if balance:
            fill_w = max(bar_h, int((width - 2 * margin) * balance / goal))
            draw.rounded_rectangle((margin, top, margin + fill_w, top + bar_h), radius=bar_h // 2, fill=ink)
        # Segmentos: uno por sello, también con metas grandes.
        for tick in range(1, goal):
            x = margin + int((width - 2 * margin) * tick / goal)
            draw.line((x, top + 6, x, top + bar_h - 6), fill=background, width=3)
    else:
        normal = load_mark(program, 'stamp_icon', assets, uploads) or load_mark(program, 'logo', assets, uploads)
        normal = classify(normal if normal is not None else star_mark())
        special = bool(program.get('final_special'))
        final = classify(load_mark(program, 'final_icon', assets, uploads) or star_mark()) if special else normal
        cols, rows, cell = fit_grid(goal, width, height)
        gap = int(cell * .22)
        total_h = rows * cell + (rows - 1) * gap
        start_y = (height - total_h) // 2
        paint_ink = ImageColor.getrgb(ink) + (255,)
        paint_background = ImageColor.getrgb(background) + (255,)
        for index in range(goal):
            row, column = divmod(index, cols)
            in_row = cols if row < rows - 1 else goal - cols * (rows - 1)
            row_w = in_row * cell + (in_row - 1) * gap
            x = (width - row_w) // 2 + column * (cell + gap)
            y = start_y + row * (cell + gap)
            last = special and index == goal - 1
            mark, kind = final if last else normal
            image.alpha_composite(stamp_disc(mark, kind, cell, earned=index < balance, ink=paint_ink,
                                             background=paint_background, muted=muted, special=last), (x, y))
    output = io.BytesIO()
    image.convert('RGB').save(output, 'PNG', optimize=True)
    return output.getvalue()


def cached_progress_art(program, balance, assets, uploads, *, target='google'):
    """Bajo demanda y reutilizada: un archivo por diseño y estado, compartido por todas las tarjetas.

    Los archivos subidos tienen nombre único e inmutable, así que la clave describe la imagen entera."""
    goal = program['goal']
    key = hashlib.sha256(json.dumps([ART_VERSION, target, progress_style(program, goal), goal,
                                     max(0, min(int(balance), goal)), program['primary'],
                                     program.get('stamp_icon', ''), program.get('logo', ''),
                                     bool(program.get('final_special')), program.get('final_icon', '')]).encode()).hexdigest()
    folder = Path(uploads).parent / 'art-cache'
    path = folder / f'{key}.png'
    if path.is_file():
        return path.read_bytes()
    image = render_progress_art(program, balance, assets, uploads, target=target)
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / f'{key}.{os.getpid()}.tmp'
    temporary.write_bytes(image)
    temporary.replace(path)
    return image


def render_card(program, balance, assets, uploads, card=None):
    if card is None:
        return cached_progress_art(program, balance, assets, uploads)
    import qrcode
    view = preview(program, card)
    image = Image.new('RGB', (960, 1280), program['primary'])
    draw = ImageDraw.Draw(image)
    ink = contrast_color(program['primary'])
    logo = local_image(program['logo'], assets, uploads)
    if logo is None and program['logo'].startswith('https://'):
        logo = public_image(program['logo'])
    if logo:
        logo.thumbnail((190, 190))
        image.paste(logo, ((960-logo.width)//2, 65+(190-logo.height)//2), logo)
    else:
        draw.text((480, 150), program['business'][:1], fill=ink, font=font(90), anchor='mm')

    def centered(value, y, size):
        while size > 10 and draw.textlength(value, font=font(size)) > 820:
            size -= 1
        draw.text((480, y), value, fill=ink, font=font(size), anchor='mm')

    centered(program['business'], 320, 34)
    centered(program['reward'], 385, 52)
    centered(card['name'], 475, 36)
    centered(f"{view['progress_label']}: {view['progress']} · Premios: {view['rewards']}", 545, 35)
    centered('Recompensa entregada' if card['redeemed'] else ('¡Recompensa disponible!' if balance >= card['goal'] else ''), 605, 28)
    # QR con módulos enteros y margen blanco: sin interpolación que perjudique el escaneo.
    qr = qrcode.QRCode(box_size=10, border=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(card['id']); qr.make(fit=True)
    qr_image = qr.make_image(fill_color='black', back_color='white').convert('RGB')
    image.paste(qr_image, ((960-qr_image.width)//2, 710))
    centered(card['id'], 1175, 23)
    centered(f"{balance}/{card['goal']} sellos · Ciclo {card.get('cycle', 1)}", 1225, 21)
    output = io.BytesIO()
    image.save(output, 'PNG', optimize=True)
    return output.getvalue()
