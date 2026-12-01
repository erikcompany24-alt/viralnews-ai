"""Generación de guiones para Shorts (gancho → contexto → desarrollo → giro → cierre),
metadatos de YouTube y revisión automática del guion contra las fuentes."""
from typing import Literal

from pydantic import BaseModel, Field

from app.models import Story
from app.services import llm

WORDS_PER_SECOND = 2.6   # ritmo de narrador de Shorts en español


class Visual(BaseModel):
    type: Literal["photo", "video", "graphic", "ai_image"] = Field(
        description="photo/video = buscar en bancos con licencia; graphic = rótulo/dato animado; ai_image = recreación IA")
    search_query_en: str = Field(description="2-5 palabras en inglés que describan LO QUE SE VE y encaje con lo que se narra en esta escena (p. ej. 'hospital emergency room', 'oil tanker at sea'); nada abstracto")
    search_query_alt: str = Field(default="", description="Otra búsqueda en inglés, más general, por si la primera no da resultados")
    entity: str = Field(default="", description="Si la escena habla de una persona pública, lugar, edificio u organización concretos, su nombre exacto (p. ej. 'Michael Caine', 'Torre Eiffel', 'Naciones Unidas') para buscar su foto con licencia libre en Wikimedia Commons; vacío si no aplica")
    ai_prompt: str = Field(description="Prompt en inglés para generar una ilustración si no hay material; sin personas reales identificables ni logos")
    graphic_value: str = Field(default="", description="Para graphic: el dato grande (p. ej. '3.000 M€', '87%')")
    graphic_label: str = Field(default="", description="Para graphic: etiqueta breve del dato")


class Segment(BaseModel):
    role: Literal["hook", "context", "development", "twist", "closing"]
    narration: str = Field(description="Texto que lee el narrador")
    on_screen_text: str = Field(description="Titular en pantalla, máx. 6 palabras, MAYÚSCULAS no necesarias")
    emphasis_words: list[str] = Field(description="1-3 palabras exactas de la narración a resaltar en color")
    visual: Visual


class Script(BaseModel):
    hook_style: Literal["pregunta", "dato_impactante", "afirmacion_rotunda", "misterio", "contradiccion", "cuenta_atras"]
    tone: str
    segments: list[Segment] = Field(description="Entre 5 y 8 segmentos; el primero role=hook y el último role=closing")
    title: str = Field(description="Título YouTube atractivo y honesto, máx. 90 caracteres, sin clickbait engañoso")
    description: str = Field(description="Descripción de 2-4 frases con contexto; sin enlaces")
    hashtags: list[str] = Field(description="3-6 hashtags sin espacios, incluye #shorts")
    tags: list[str] = Field(description="8-15 palabras clave")
    music_mood: Literal["tension", "neutral", "upbeat", "emotional", "epic"]
    facts_used: list[str] = Field(description="Lista de hechos concretos usados, cada uno respaldado por las fuentes")


class ScriptReview(BaseModel):
    factual_ok: bool = Field(description="Todos los hechos del guion aparecen en las fuentes")
    language_ok: bool = Field(description="Sin errores gramaticales ni ortográficos, español natural")
    title_coherent: bool = Field(description="Título y descripción fieles a la noticia")
    hook_strength: int = Field(description="0-10")
    issues: list[str]


STYLE_HINTS = {
    "dinamico": "dinámico y enérgico, frases cortas, ritmo alto",
    "serio": "serio y sobrio, propio de informativo, sin exageraciones",
    "cercano": "cercano y conversacional, como un amigo que te cuenta algo",
    "humor": "con un punto de ironía ligera cuando el tema lo permita (nunca en tragedias)",
}

SYSTEM = """Eres guionista principal de un canal viral de noticias en YouTube Shorts para España.
Escribes en español de España, natural, oral y entretenido; nunca suenas robótico ni lees titulares.
Primer segundo = gancho irresistible. Cada frase debe empujar a seguir viendo.
Rigor absoluto: usa sólo hechos presentes en las fuentes proporcionadas; si algo es una estimación o está en disputa, dilo.
No inventes cifras, nombres, citas ni fechas. No hagas clickbait engañoso.
Para visuales: cada escena debe mostrar algo que tenga que ver con lo que se está diciendo en ese momento.
Si se habla de una persona pública, lugar u organización concretos, pon su nombre en entity (se buscará su foto libre en Wikimedia).
Si no, usa búsquedas concretas y visuales en inglés (qué se ve, no ideas abstractas). Usa graphic para cifras y fechas,
y también cuando la escena sea abstracta y ninguna imagen de archivo encajaría. ai_image sólo para conceptos o recreaciones (se etiquetan como IA)."""


def sources_block(story: Story) -> str:
    lines = []
    for it in story.items:
        if it.is_signal:
            continue
        d = it.published_at.strftime("%Y-%m-%d %H:%M") if it.published_at else "?"
        lines.append(f"- {it.source_name} ({d}): {it.title}. {(it.summary or '')[:700]}")
    return "\n".join(lines[:12]) or f"- {story.title}. {story.summary}"


def generate_script(story: Story, duration: int, narration_style: str, learned: dict, feedback: list[str] | None = None) -> Script:
    words = int(duration * WORDS_PER_SECOND)
    ai = story.ai_analysis or {}
    insights = learned.get("script_hints", "")
    top_hooks = learned.get("top_hooks") or []
    prompt = f"""Escribe el guion de un YouTube Short sobre esta noticia.

NOTICIA: {story.title}
Enfoque sugerido: {ai.get('angle', '')}
Tono sugerido: {ai.get('tone', 'adaptado a la noticia')}
Estilo de narración del canal: {STYLE_HINTS.get(narration_style, narration_style)}
Duración objetivo: {duration} segundos ≈ {words} palabras de narración en total (±10%).

Estructura obligatoria:
1. hook — una frase muy impactante que despierte curiosidad (≤ 12 palabras)
2. context — qué ha pasado, rápido
3. development — 1-3 segmentos con los detalles más interesantes
4. twist — el giro o dato más impactante que mantiene la atención
5. closing — conclusión o pregunta que invite a comentar

FUENTES (únicos hechos que puedes usar):
{sources_block(story)}
"""
    if insights:
        prompt += f"\nAprendizajes de rendimiento del canal: {insights}\n"
    if top_hooks:
        prompt += "\nGanchos que mejor retención han tenido (inspírate en su estilo, no los copies):\n" + "\n".join(f"- {h}" for h in top_hooks[:5]) + "\n"
    if feedback:
        prompt += "\nUna revisión previa detectó estos problemas; corrígelos:\n" + "\n".join(f"- {f}" for f in feedback) + "\n"
    return llm.structured(prompt, Script, SYSTEM, effort="medium")


def review_script(story: Story, script: Script) -> ScriptReview:
    narr = "\n".join(f"[{s.role}] {s.narration}  (pantalla: {s.on_screen_text})" for s in script.segments)
    prompt = f"""Revisa este guion de Short como editor y verificador de datos.

FUENTES:
{sources_block(story)}

GUION:
{narr}

TÍTULO: {script.title}
DESCRIPCIÓN: {script.description}

Comprueba: cada hecho está respaldado por las fuentes; no hay errores de lengua; título y descripción son fieles a la noticia;
el gancho es fuerte. Enumera los problemas concretos (vacío si no hay)."""
    return llm.structured(prompt, ScriptReview, "Eres un editor riguroso de un medio digital español.", fast=True, effort="low")


def word_count(script: dict) -> int:
    return sum(len(s["narration"].split()) for s in script["segments"])
