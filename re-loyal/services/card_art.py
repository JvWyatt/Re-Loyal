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
    """Cartilla compartida: logo color/escala de grises, sin PII ni otra contabilidad."""
    goal = program['goal']
    balance = max(0, min(int(balance), goal))
    width, height = 1032, 812
    background = program['primary']
    image = Image.new('RGBA', (width, height), background)
    draw = ImageDraw.Draw(image)
    ink = contrast_color(background)
    rgb = tuple(int(background[index:index + 2], 16) for index in (1, 3, 5))
    muted = tuple(round(channel * .42 + 255 * .58) for channel in rgb)
    logo = local_image(program['logo'], assets, uploads)
    if logo is None and program['logo'].startswith('https://'):
        logo = public_image(program['logo'])
    # Una sola fila cuando cabe; en metas grandes se distribuye en varias filas uniformes.
    cols = min(goal, 8)
    rows = (goal + cols - 1) // cols
    cell = min(140, 900 // cols, 560 // rows)
    step = min(220, 960 // cols) if cols > 1 else 0
    grid_width = (cols - 1) * step + cell
    start_x, start_y = (width - grid_width) // 2, (height - rows * cell - (rows - 1) * 46) // 2
    for index in range(goal):
        row, column = divmod(index, cols)
        x, y = start_x + column * step, start_y + row * (cell + 46)
        earned = index < balance
        draw.ellipse((x, y, x + cell, y + cell), fill=background,
                     outline=ink if earned else muted, width=4)
        if logo is not None:
            mark = logo.convert('RGBA')
            if not earned:
                alpha = mark.getchannel('A').point(lambda value: round(value * .28))
                mark = Image.blend(Image.new('RGBA', mark.size, (*muted, 255)),
                                   mark.convert('L').convert('RGBA'), .65)
                mark.putalpha(alpha)
            mark.thumbnail((cell - 24, cell - 24), Image.Resampling.LANCZOS)
            image.alpha_composite(mark, (x + (cell - mark.width) // 2, y + (cell - mark.height) // 2))
    output = io.BytesIO()
    image.convert('RGB').save(output, 'PNG', optimize=True)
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
