"""
AI profile pictures, imagined from relatives' photos.

The image model is pluggable: PROVIDERS lists them, IMAGE_PROVIDER in backend/.env picks the
default (else 'stub'), and the user may pick any available one per request. Every provider
gets the same inputs and returns image bytes:

    references: [{'image': bytes, 'relation': 'father', 'name': 'Mohan Sharma', 'birthYear': 1961,
                  'weight': 70}]                       # how much the result should look like them
    target:     {'name': 'Hari Sharma', 'sex': 'M', 'birthYear': 1922, 'deathYear': 1999}
    options:    {'age': 40, 'style': 'photo', 'expression': 'smiling', 'features': ['glasses'],
                 'note': 'free text', 'seed': 12345, 'prompt': <build_prompt(...)>}

To add a real model: write a class with name, label, available() and generate(), using
options['prompt'] as its instructions and the reference images as image inputs, then add it to
PROVIDERS. Its API key goes in .env.
"""
import io
import logging
import os
import random
from typing import Dict, List, Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

log = logging.getLogger(__name__)
SIZE = 512

# The controls offered to people (validated in photos.py, explained to the model here)
STYLES = {
    'photo': 'a realistic modern photograph',
    'vintage': 'an old, slightly faded photograph from their era',
    'painting': 'an oil painting portrait',
    'sketch': 'a pencil sketch',
    'cartoon': 'a friendly illustrated cartoon portrait',
}
EXPRESSIONS = {
    'smiling': 'smiling warmly',
    'neutral': 'with a calm, neutral expression',
    'serious': 'with a serious, dignified expression',
    'laughing': 'laughing',
}
FEATURES = {
    'glasses': 'wearing glasses',
    'moustache': 'with a moustache',
    'beard': 'with a beard',
    'grey_hair': 'with grey hair',
    'long_hair': 'with long hair',
    'short_hair': 'with short hair',
    'head_covering': 'with a traditional head covering',
    'jewellery': 'wearing traditional jewellery',
}


def build_prompt(target: dict, references: List[dict], options: dict) -> str:
    """Instructions for an image model that takes reference photos plus text."""
    who = {'M': 'man', 'F': 'woman'}.get(target.get('sex'), 'person')
    age = options.get('age')
    age_txt = f'about {age} years old' if age else 'an adult'
    total = sum(max(0, r.get('weight', 50)) for r in references) or 1
    refs = []
    for i, r in enumerate(references):
        share = round(100 * max(0, r.get('weight', 50)) / total)
        refs.append(f"photo {i + 1} is their {r.get('relation') or 'relative'}"
                    + (f" (born {r['birthYear']})" if r.get('birthYear') else '')
                    + f", about {share}% of the resemblance")
    era = ''
    if target.get('birthYear') and age:
        era = f" Clothing, hair and setting fit the {(target['birthYear'] + age) // 10 * 10}s."
    style = STYLES.get(options.get('style') or 'photo', STYLES['photo'])
    expression = EXPRESSIONS.get(options.get('expression') or 'neutral', '')
    features = ', '.join(FEATURES[f] for f in options.get('features') or [] if f in FEATURES)
    note = (options.get('note') or '').strip()
    return (f"Make {style}: a head-and-shoulders portrait of a {who}, {age_txt}, {expression}"
            + (f", {features}" if features else '') + '. '
            f"They are a blood relative of the people in the reference photos: {'; '.join(refs)}. "
            f"Give them a believable family resemblance in face shape, eyes, nose and skin tone, mixed in "
            f"those proportions, without copying any one person.{era} Plain background, soft light, "
            f"looking at the camera." + (f" Also: {note}" if note else ''))


def _square(img: Image.Image, rng: random.Random) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert('RGB')
    w, h = img.size
    side = int(min(w, h) * rng.uniform(0.86, 1.0))  # each variation frames the face a little differently
    left = int((w - side) * rng.uniform(0.35, 0.65))
    top = int(max(0, h - side) * rng.uniform(0.15, 0.4))
    return img.crop((left, top, left + side, top + side)).resize((SIZE, SIZE), Image.LANCZOS)


class StubGenerator:
    """
    Stand-in until a real image model is chosen. Offline and free, and it does not imagine a new
    face: it blends the relatives' photos in the chosen proportions and applies the style, age and
    expression as simple filters, so every control has a visible effect while you try them.
    """
    name = 'stub'
    label = 'Preview (offline blend)'
    note = 'Blends the chosen photos and applies the style as a filter. It does not draw a new face.'

    def available(self) -> bool:
        return True

    def generate(self, references: List[dict], target: dict, options: dict) -> bytes:
        rng = random.Random(options.get('seed'))
        faces, weights = [], []
        for r in references:
            try:
                faces.append(_square(Image.open(io.BytesIO(r['image'])), rng))
                weights.append(max(0, r.get('weight', 50)))
            except Exception as e:  # an unreadable reference is skipped, not fatal
                log.info('Skipping a reference photo: %s', e)
        if not faces:
            raise ValueError('None of the chosen photos could be read')
        if not any(weights):
            weights = [1] * len(faces)
        # weighted blend: fold each face in with its share of the weight so far
        out, acc = faces[0], weights[0]
        for face, w in zip(faces[1:], weights[1:]):
            if w:
                acc += w
                out = Image.blend(out, face, w / acc)
        out = out.filter(ImageFilter.GaussianBlur(1.0))

        age = options.get('age') or 35
        if age >= 55:  # older: less colour, a little lighter
            out = ImageEnhance.Color(out).enhance(max(0.35, 1 - (age - 50) / 60))
            out = ImageEnhance.Brightness(out).enhance(1.05)
        elif age <= 15:  # young: brighter and softer
            out = ImageEnhance.Brightness(out).enhance(1.1).filter(ImageFilter.GaussianBlur(1.5))
        expr = options.get('expression')
        if expr in ('smiling', 'laughing'):
            out = ImageEnhance.Brightness(ImageEnhance.Color(out).enhance(1.15)).enhance(1.05)
        elif expr == 'serious':
            out = ImageEnhance.Contrast(out).enhance(1.2)

        style = options.get('style') or 'photo'
        if style == 'vintage':
            out = ImageOps.colorize(ImageOps.grayscale(out), '#2b1d0e', '#f3e3c3')
            out = ImageEnhance.Contrast(out).enhance(0.85)
        elif style == 'sketch':
            gray = ImageOps.grayscale(out)
            lines = gray.filter(ImageFilter.FIND_EDGES).point(lambda v: min(255, v * 4))
            shade = ImageEnhance.Brightness(ImageEnhance.Contrast(gray).enhance(0.5)).enhance(1.35)
            out = Image.composite(Image.new('L', gray.size, 40), shade, lines).filter(ImageFilter.SMOOTH)
            out = out.convert('RGB')
        elif style == 'painting':
            out = out.filter(ImageFilter.ModeFilter(7)).filter(ImageFilter.SMOOTH_MORE)
            out = ImageEnhance.Color(out).enhance(1.3)
        elif style == 'cartoon':
            out = ImageOps.posterize(out.filter(ImageFilter.SMOOTH_MORE), 3)
            edges = ImageOps.grayscale(out).filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 40 else 0)
            out.paste((30, 30, 50), mask=edges)

        # round vignette, so it reads as a portrait
        mask = Image.new('L', (SIZE, SIZE), 0)
        ImageDraw.Draw(mask).ellipse((24, 12, SIZE - 24, SIZE - 12), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(40))
        bg = Image.new('RGB', (SIZE, SIZE), (232, 234, 246))
        out = Image.composite(out, bg, mask)
        draw = ImageDraw.Draw(out)
        draw.rounded_rectangle((SIZE - 150, SIZE - 46, SIZE - 12, SIZE - 12), radius=10, fill=(102, 126, 234))
        draw.text((SIZE - 136, SIZE - 38), 'AI preview', fill='white', font_size=18)
        buf = io.BytesIO()
        out.save(buf, 'JPEG', quality=88)
        return buf.getvalue()


PROVIDERS: Dict[str, object] = {
    'stub': StubGenerator(),
}


def default_name() -> str:
    name = (os.getenv('IMAGE_PROVIDER') or 'stub').strip().lower()
    gen = PROVIDERS.get(name)
    if gen is None or not gen.available():
        if name != 'stub':
            log.warning('IMAGE_PROVIDER=%s is not set up; using the stub', name)
        return 'stub'
    return name


def get_generator(name: Optional[str] = None):
    """The named model if it is available, else the default."""
    if name:
        gen = PROVIDERS.get(name)
        if gen is None or not gen.available():
            raise KeyError(name)
        return gen
    return PROVIDERS[default_name()]


def provider_name() -> str:
    return default_name()


def models() -> List[dict]:
    default = default_name()
    return [{'name': n, 'label': getattr(g, 'label', n), 'note': getattr(g, 'note', None),
             'available': g.available(), 'default': n == default} for n, g in PROVIDERS.items()]


def describe() -> Optional[str]:
    """A line for the UI when only the stand-in is available."""
    if default_name() == 'stub':
        return 'Preview mode: blends the chosen photos. A real image model can be switched on later.'
    return None
