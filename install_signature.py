"""Install the issuer-provided signature for PDFs, without modifying .env."""
import io
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from PIL import Image, ImageChops

URL = 'https://cdn.phototourl.com/anon/2026-12-06-dea42f20-1026-4122-ac6e-e0ef94bc759f.png'
BASE = Path(__file__).resolve().parent
LIMIT = 5 * 1024 * 1024

def install(source=None, timeout=30):
    if source:
        path = Path(source)
        if path.stat().st_size > LIMIT:
            raise ValueError('Signature image exceeds 5 MB')
        data = path.read_bytes()
    else:
        with urlopen(Request(URL, headers={'User-Agent':'InternNavo signature installer'}), timeout=timeout) as response:
            data = response.read(LIMIT+1)
    if not data or len(data) > LIMIT:
        raise ValueError('Invalid signature file size')
    with Image.open(io.BytesIO(data)) as image:
        if image.format not in ('PNG', 'JPEG', 'WEBP') or image.width * image.height > 16000000 or getattr(image,'is_animated',False):
            raise ValueError('Expected a valid static PNG, JPEG or WebP signature image')
        image = image.convert('RGBA')
        # Remove blank transparent or near-white margins while preserving the original signature.
        white = Image.new('RGBA', image.size, 'white')
        white.alpha_composite(image)
        diff = ImageChops.difference(white.convert('RGB'), Image.new('RGB',image.size,'white')).convert('L')
        bbox = diff.point(lambda v: 255 if v > 18 else 0).getbbox()
        if bbox is None:
            raise ValueError('Signature appears blank')
        image = image.crop(bbox)
        image.thumbnail((1200,600))
        destination = BASE/'signature.png'
        temp = BASE/'signature.png.tmp'
        image.save(temp, format='PNG')
        temp.replace(destination)
    print('Installed signature.png for offer letters and certificates. Review the PDFs before issuing.')

if __name__ == '__main__':
    try:
        install(sys.argv[1] if len(sys.argv)>1 else None)
    except Exception as exc:
        print(f'Signature installation failed: {exc}\nDownload your original image in your browser, then run: python install_signature.py "C:\\path\\to\\signature.png"',file=sys.stderr)
        sys.exit(1)
