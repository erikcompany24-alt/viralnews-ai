"""Subtítulos dinámicos en formato ASS: palabra activa resaltada, palabras clave en color,
titulares por escena, aviso de recreación IA y créditos de fuente."""
import re

from app.services.text_utils import normalize


def ass_color(hex_color: str, alpha: int = 0) -> str:
    c = hex_color.lstrip("#")
    r, g, b = c[0:2], c[2:4], c[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def ts(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def esc(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def build_ass(words: list, segments: list[dict], style: dict, sub_font: str, title_font: str,
              ai_ranges: list[tuple[float, float]], credits: str, total: float) -> str:
    """words: [{text,start,end,seg}] ; segments: [{start,end,on_screen_text,emphasis_words,show_banner}]"""
    hl = ass_color(style["highlight"])
    acc = ass_color(style["accent"])
    white = ass_color(style["text"])
    banner_bg = ass_color(style["banner_bg"])
    banner_tx = ass_color(style["banner_text"])
    size = style["caption_size"]
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{sub_font},{size},{white},{white},&H00000000,&H64000000,-1,0,0,0,100,100,1,0,1,7,3,2,70,70,{style['caption_y']},1
Style: Banner,{title_font},74,{banner_tx},{banner_tx},{banner_bg},{banner_bg},-1,0,0,0,100,100,1,0,3,16,0,8,80,80,250,1
Style: Label,{sub_font},34,&H00FFFFFF,&H00FFFFFF,&H90000000,&H90000000,-1,0,0,0,100,100,1,0,3,10,0,7,50,50,140,1
Style: Credit,{sub_font},30,&H30FFFFFF,&H30FFFFFF,&H80000000,&H80000000,0,0,0,0,100,100,0,0,1,3,0,2,60,60,330,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    emph_by_seg = {i: {normalize(w).strip() for w in s.get("emphasis_words", [])} for i, s in enumerate(segments)}
    # agrupar palabras en bloques cortos (sin cruzar frases ni segmentos)
    n = style["words_per_caption"]
    groups, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= n or re.search(r"[.!?…,;:]$", w["text"]) or (w is words[-1]):
            groups.append(cur)
            cur = []
        elif cur and words.index(w) + 1 < len(words) and words[words.index(w) + 1]["seg"] != w["seg"]:
            groups.append(cur)
            cur = []
    for gi, g in enumerate(groups):
        g_end = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g[-1]["end"] + 0.3
        g_end = min(g_end, g[-1]["end"] + 0.6)
        for wi, w in enumerate(g):
            start = w["start"] if wi else g[0]["start"]
            end = g[wi + 1]["start"] if wi + 1 < len(g) else g_end
            parts = []
            for wj, x in enumerate(g):
                txt = esc(x["text"].upper() if style["caption_upper"] else x["text"])
                key = normalize(x["text"]).strip()
                if wj == wi:
                    parts.append(r"{\c" + hl + r"\fscx112\fscy112}" + txt + r"{\c" + white + r"\fscx100\fscy100}")
                elif key in emph_by_seg.get(x["seg"], set()):
                    parts.append(r"{\c" + acc + "}" + txt + r"{\c" + white + "}")
                else:
                    parts.append(txt)
            pop = r"{\fscx85\fscy85\t(0,90,\fscx100\fscy100)}" if wi == 0 else ""
            ev.append(f"Dialogue: 2,{ts(start)},{ts(end)},Caption,,0,0,0,,{pop}{' '.join(parts)}")
    for s in segments:
        if s.get("show_banner") and s.get("on_screen_text"):
            txt = esc(s["on_screen_text"].upper())
            ev.append(f"Dialogue: 1,{ts(s['start'] + 0.1)},{ts(s['end'] - 0.05)},Banner,,0,0,0,,{{\\fad(180,120)}}{txt}")
    for a, b in ai_ranges:
        ev.append(f"Dialogue: 3,{ts(a)},{ts(b)},Label,,0,0,0,,RECREACIÓN GENERADA CON IA")
    if credits:
        ev.append(f"Dialogue: 0,{ts(0.3)},{ts(min(total, 5.0))},Credit,,0,0,0,,{{\\fad(300,300)}}{esc(credits)}")
    return header + "\n".join(ev) + "\n"
