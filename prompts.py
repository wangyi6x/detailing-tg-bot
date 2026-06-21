"""Пресеты цветов/дисков + промпт-шаблоны для nano-banana-2."""

ACTIONS = [
    "🎨 Сменить цвет кузова",
    "🛞 Изменить диски",
    "✨ Антихром",
    "🎯 Все 3 варианта сразу",
]

COLORS: dict[str, str] = {
    "Матовый чёрный":  "matte black satin wrap",
    "Серый Нардо":     "Nardo Grey matte automotive paint",
    "Изумруд":         "deep emerald green metallic paint",
    "Красный глянец":  "glossy ferrari red automotive paint",
    "Белый глянец":    "pearl glossy white car wrap",
    "Синий электрик":  "vivid electric blue gloss wrap",
}

WHEELS: dict[str, str] = {
    "BBS classic 19\"":   "BBS multi-spoke classic 19 inch polished silver alloy wheels",
    "Чёрные глянец 20\"": "glossy black multi-spoke 20 inch wheels, low profile tyres",
    "Bronze forged 19\"": "bronze forged 5-spoke 19 inch motorsport wheels",
}


def color_prompt(color_descriptor: str) -> str:
    return (
        f"Repaint car body to {color_descriptor}. "
        "Same car, exact body geometry, same angle, same background, same wheels. "
        "Photorealistic, studio-grade, preserve make/model identity. No distortion."
    )


def wheels_prompt(wheel_descriptor: str) -> str:
    return (
        f"Replace car wheels with: {wheel_descriptor}. "
        "Same car body, same colour, same angle, same background. "
        "Wheels must fit existing wheel arches naturally. Photorealistic."
    )


def antichrome_prompt() -> str:
    return (
        "Same car, exact body geometry, same angle, same background. "
        "Replace all chrome accents (door handles, window trim, badges, exhaust tips, "
        "grille surround) with matte black 'antichrome' finish. "
        "Photorealistic, studio-grade, preserve car make/model identity."
    )


TRIPLE_PRESETS: list[tuple[str, str]] = [
    (
        "Матовый чёрный + Bronze forged",
        "Repaint car body in matte black satin wrap. Swap wheels to bronze forged 5-spoke "
        "19 inch motorsport. Same angle, same background, photorealistic, preserve geometry.",
    ),
    (
        "Серый Нардо + чёрные глянец",
        "Repaint car body in Nardo Grey matte. Swap wheels to glossy black multi-spoke "
        "20 inch. Same angle, same background, photorealistic, preserve geometry.",
    ),
    (
        "Изумруд + BBS",
        "Repaint car body in deep emerald green metallic. Swap wheels to BBS multi-spoke "
        "classic 19 inch polished silver. Same angle, same background, photorealistic, "
        "preserve geometry.",
    ),
]
