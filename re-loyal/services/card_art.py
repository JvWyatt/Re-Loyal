"""PNG de tarjeta y banner Wallet, sin descargar URLs arbitrarias desde el servidor."""
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from domain.program import contrast_color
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


def render_progress_art(program, balance, assets, uploads, card=None):
    goal = program['goal']
    width, height = 1032, (650 if card else 336)
    image = Image.new('RGB', (width, height), program['primary'])
    draw = ImageDraw.Draw(image)
    ink = program['secondary']
    draw.text((40, 24), program['name'][:38], fill=ink, font=font(32))
    # Dos filas para metas grandes; Wallet conserva el marco y escala el banner.
    cols = min(goal, 10)
    rows = (goal + cols - 1) // cols
    cell = min(100, 900 // cols, 180 // rows)
    for i in range(goal):
        x, y = 40 + (i % cols) * (cell + 6), 85 + (i // cols) * (cell + 6)
        key = 'final' if i == goal - 1 and i < balance else ('stamp' if i < balance else 'empty')
        stamp = local_image(program.get(key, ''), assets, uploads)
        if stamp:
            stamp.thumbnail((cell, cell))
            image.paste(stamp, (x, y), stamp)
        else:
            draw.ellipse((x, y, x + cell - 6, y + cell - 6), outline=ink,
                         fill=ink if i < balance else None, width=3)
    draw.text((40, 280), f'{balance}/{goal} sellos', fill=ink, font=font(28))
    if card:
        draw.text((40, 350), card['name'][:40], fill=ink, font=font(30))
        draw.text((40, 405), program['reward'][:50], fill=ink, font=font(24))
        draw.text((40, 455), 'Entregada' if card['redeemed'] else
                  ('Recompensa conseguida' if balance >= goal else 'Sigue sumando sellos'), fill=ink, font=font(22))
        import qrcode
        qr = qrcode.make(card['id']).convert('RGB').resize((170, 170))
        image.paste(qr, (820, 350))
        draw.text((40, 570), card['id'], fill=ink, font=font(20))
    output = io.BytesIO()
    image.save(output, 'PNG', optimize=True)
    return output.getvalue()


def render_card(program, balance, assets, uploads, card=None):
    if card is None:
        return render_progress_art(program, balance, assets, uploads)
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

    centered(program['business'], 320, 54)
    centered(program['name'], 385, 32)
    centered(card['name'], 475, 36)
    centered(f"Restantes: {view['remaining']} · Recompensas: {view['rewards']}", 545, 35)
    centered('Recompensa entregada' if card['redeemed'] else ('Recompensa disponible' if balance >= card['goal'] else program['reward']), 605, 28)
    # QR con módulos enteros y margen blanco: sin interpolación que perjudique el escaneo.
    qr = qrcode.QRCode(box_size=10, border=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(card['id']); qr.make(fit=True)
    qr_image = qr.make_image(fill_color='black', back_color='white').convert('RGB')
    image.paste(qr_image, ((960-qr_image.width)//2, 710))
    centered('Muestra este código en el local', 1175, 23)
    centered(f"{balance}/{card['goal']} sellos · Ciclo {card.get('cycle', 1)}", 1225, 21)
    output = io.BytesIO()
    image.save(output, 'PNG', optimize=True)
    return output.getvalue()
