"""Governed synthetic demo runner producing the 26-episode calendar and Episodes 1-2.

Executes every validated ADK tool under OpenTelemetry tracing, structured JSON
intent/outcome logging, PII redaction, editorial self-eval, HITL approval, and
async background memory consolidation. Strictly synthetic public content only.
"""

from __future__ import annotations

import asyncio
import json
from datetime import date, timedelta
from typing import Any

from opentelemetry.trace import Status, StatusCode

from podcast_swarm.config import get_settings
from podcast_swarm.memory.async_memory import AsyncMemoryConsolidator
from podcast_swarm.observability.logging_config import get_logger
from podcast_swarm.observability.tracing import get_tracer
from podcast_swarm.tools.calendar_tools import (
    load_podcast_calendar_episode,
    save_biweekly_podcast_calendar,
)
from podcast_swarm.tools.media_tools import (
    generate_episode_cover_artwork,
    synthesize_podcast_episode_audio,
)
from podcast_swarm.tools.publish_tools import (
    publish_podcast_portal_episode,
    request_human_publish_approval,
)
from podcast_swarm.tools.script_tools import (
    evaluate_podcast_script_quality,
    save_fifteen_minute_podcast_script,
)

logger = get_logger("podcast_swarm.seed_demo")


def build_annual_biweekly_calendar_payload(year: int = 2027) -> dict[str, Any]:
    """Build a strictly synthetic 26-episode biweekly calendar for 'AI Transformation in LATAM'."""
    start = date(year, 1, 7)  # First Thursday of the year, every 14 days = 26 episodes
    blueprints = [
        (
            "Del Piloto a Producción: Por Qué el 70% de los Proyectos de IA en LATAM se Estancan",
            "Gobernanza de datos, ROI medible y paso de PoC a sistemas agénticos en producción",
            "Pan-LATAM (México, Brasil y Colombia)",
            "Cross-Industry Enterprise",
            [
                "Cómo definir casos de uso de IA con payback menor a 9 meses",
                "Arquitectura mínima viable de datos y RAG antes de desplegar agentes",
                "Métricas de adopción real vs. métricas de vanidad en comités directivos",
            ],
            "CTOs, CDOs y Líderes de Transformación Digital en LATAM",
            "Puente luminoso de circuitos neuronales conectando siluetas urbanas de CDMX, São Paulo y Bogotá sobre un cielo índigo",
        ),
        (
            "Banca y FinTech en Tiempo Real: Agentes de IA para Crédito Inclusivo y Prevención de Fraude",
            "Modelos multimodales, detección de fraude en milisegundos e inclusión financiera responsable",
            "Brasil y México",
            "FinTech & Financial Services",
            [
                "Uso de sistemas multi-agente para evaluación crediticia de PyMEs sub-bancarizadas",
                "Reducción de falsos positivos en fraude con grafos y LLM guardrails",
                "Cumplimiento regulatorio y explicabilidad para banca central en LATAM",
            ],
            "VP de Ingeniería, Directores de Riesgo y Founders FinTech",
            "Ondas de sonido doradas y turquesa entrelazándose con nodos de transacciones seguras y escudos geométricos modernos",
        ),
        (
            "Retail Omnicanal Inteligente: Hiper-Personalización y Demanda Predictiva en América Latina",
            "Forecasting de inventario, asistentes conversacionales de compra y logística de última milla",
            "México y Chile",
            "Retail & E-Commerce",
            [
                "Combinar series de tiempo clásicas con agentes generativos para planeación de inventario",
                "Experiencias conversacionales en WhatsApp y web con catálogo en vivo",
                "Gestión de devoluciones y última milla en megalópolis latinoamericanas",
            ],
            "Directores de E-Commerce, Supply Chain y Chief Digital Officers",
            "Estanterías futuristas translúcidas con flujos de datos en tonos azul cobalto y ámbar",
        ),
        (
            "AgriTech de Precisión: IA Satelital y Predicción Climática del Campo a la Exportación",
            "Visión computacional satelital, optimización hídrica y trazabilidad agroindustrial",
            "Argentina, Brasil y Uruguay",
            "AgriTech & Food Supply",
            [
                "Detección temprana de plagas con imágenes multiespectrales y modelos ligeros",
                "Optimización del riego y fertilización con sensores IoT + Gemini Flash",
                "Trazabilidad verificable para mercados de exportación europeos y norteamericanos",
            ],
            "Líderes de Agroindustria, Cooperativas y Arquitectos IoT",
            "Campos geométricos esmeralda escaneados por haces de luz satelital sobre el Cono Sur",
        ),
        (
            "Salud Digital y Triage Asistido: Reduciendo Brechas Clínicas con IA Responsable",
            "Documentación clínica automatizada, telemedicina y privacidad de datos de salud",
            "Colombia y Perú",
            "Healthcare & Life Sciences",
            [
                "Reducción del burnout médico mediante notas clínicas estructuradas con revisión humana",
                "Privacidad, anonimización y redacción de PII en expedientes electrónicos",
                "Telemedicina asistida para regiones rurales con conectividad intermitente",
            ],
            "Directores Médicos, CIOs Hospitalarios y Startups HealthTech",
            "Pulso electrocardiográfico transformándose en red neuronal luminosa color menta y azul profundo",
        ),
        (
            "Soberanía de Datos y Regulación de IA en LATAM: Guía Práctica para Equipos Legales y Tech",
            "Marcos regulatorios emergentes, residencia de datos y auditoría de modelos",
            "Brasil, Chile y México",
            "Governance & LegalTech",
            [
                "Mapa comparativo de marcos de privacidad (LGPD, LFPDPPP) aplicados a LLMs",
                "Controles técnicos: DLP, cifrado KMS y registros de auditoría inmutables",
                "Cómo estructurar un Comité de IA Responsable sin frenar la innovación",
            ],
            "General Counsel, CISOs y Arquitectos de Seguridad Cloud",
            "Balanza minimalista de cristal y código binario iluminada en azul y dorado",
        ),
        (
            "Manufactura 4.0 y Nearshoring: Mantenimiento Predictivo con Gemelos Digitales e IA",
            "Visión industrial en planta, mantenimiento predictivo y calidad automatizada",
            "México (Norte y Bajío)",
            "Manufacturing & Nearshoring",
            [
                "Detección de anomalías en líneas de ensamble con edge AI de baja latencia",
                "Copilotos técnicos para operarios bilingües usando manuales indexados con RAG",
                "Cálculo de impacto en OEE (Overall Equipment Effectiveness)",
            ],
            "Directores de Planta, VP de Operaciones y Líderes de Industria 4.0",
            "Engranajes holográficos y brazos robóticos estilizados con líneas de telemetría naranja",
        ),
        (
            "Energía Limpia y Redes Inteligentes: Pronóstico Solar y Eólico con Foundation Models",
            "Balanceo de carga eléctrica, pronóstico renovable y eficiencia energética",
            "Chile y Uruguay",
            "Energy & Utilities",
            [
                "Modelos fundacionales de series de tiempo para generación solar en Atacama",
                "Detección temprana de fallas en subestaciones con drones y visión artificial",
                "Optimización de demanda industrial y reducción de huella de carbono",
            ],
            "Ingenieros de Redes, Directores de Sostenibilidad y Utilities",
            "Turbinas eólicas y paneles solares fusionados con ondas sinusoidales luminosas",
        ),
        (
            "Educación y Upskilling Masivo: Formando la Próxima Generación de Ingenieros de IA en LATAM",
            "Tutores adaptativos, programas corporativos de AI fluency y talento bilingüe",
            "Colombia, Costa Rica y México",
            "EdTech & Workforce",
            [
                "Diseño de academias internas de IA por rol (ejecutivos, producto, ingeniería)",
                "Evaluación basada en proyectos reales en lugar de cursos pasivos",
                "Retención de talento técnico latinoamericano con retos de arquitectura moderna",
            ],
            "CHROs, Líderes de L&D y Decanos de Ingeniería",
            "Constelación de nodos educativos conectados sobre un mapa estilizado de Latinoamérica",
        ),
        (
            "AgentOps en la Práctica: Observabilidad, Trazabilidad y Evaluaciones Continuas",
            "OpenTelemetry para agentes, datasets dorados y prevención de regresiones en producción",
            "Pan-LATAM",
            "Cloud & Platform Engineering",
            [
                "Registro de intención vs. resultado en cada llamada a herramientas",
                "Evaluación automatizada en CI/CD antes de promover prompts o modelos",
                "Enrutamiento estratégico entre modelos Pro y Flash para controlar costos",
            ],
            "Staff Engineers, SREs y Arquitectos de Plataformas de IA",
            "Tablero de telemetría abstracto con trazas paralelas y nodos de verificación verde esmeralda",
        ),
        (
            "Sector Público Digital: Trámites Ciudadanos Conversacionales sin Burocracia",
            "Servicios gubernamentales accesibles, transparencia y diseño centrado en el ciudadano",
            "Uruguay, Chile y Brasil",
            "Public Sector & GovTech",
            [
                "Asistentes multicanal con fuentes verificadas para reducir tiempos de trámite",
                "Guardrails estrictos contra alucinaciones en normativas públicas",
                "Accesibilidad por voz para adultos mayores y comunidades rurales",
            ],
            "Directores de Innovación Pública y Consultores GovTech",
            "Arquitectura cívica moderna iluminada por filamentos de luz cálida y celeste",
        ),
        (
            "Logística Transfronteriza y Puertos Inteligentes: Agentes para Comercio Exterior",
            "Automatización documental aduanal, ruteo dinámico y visibilidad de cadena",
            "Panamá, México y Colombia",
            "Logistics & Supply Chain",
            [
                "Extracción multimodal de facturas, pedimentos y cartas porte con validación humana",
                "Predicción de congestión portuaria y reprogramación automática de flotas",
                "Integración segura con ERPs legados mediante herramientas con esquemas estrictos",
            ],
            "Directores de Logística, Agentes Aduanales y Operaciones",
            "Rutas marítimas y aéreas luminosas convergiendo en el Canal de Panamá",
        ),
        (
            "Telecomunicaciones Autónomas: IA Generativa en Operaciones de Red y Soporte",
            "AIOps en redes 5G, resolución de incidencias en primer contacto y retención",
            "Brasil, México y Perú",
            "Telecommunications",
            [
                "Correlación automática de alarmas de red y generación de runbooks",
                "Agentes de soporte técnico con memoria persistente de historial del suscriptor",
                "Reducción del MTTR y mejora sostenida del NPS",
            ],
            "CTOs Telco, Gerentes de NOC y Líderes de Experiencia al Cliente",
            "Torres de señal minimalistas irradiando anillos concéntricos en neón azul y violeta",
        ),
        (
            "PyMEs Latinoamericanas en la Era Agéntica: Automatización Accesible sin Grandes Presupuestos",
            "Flujos de cobranza, marketing local y atención al cliente para pequeñas empresas",
            "Pan-LATAM",
            "SMB & Entrepreneurship",
            [
                "Arquitecturas serverless de bajo costo que escalan desde cero",
                "Automatización de cotizaciones, inventario y soporte por mensajería",
                "Errores comunes de seguridad al conectar herramientas SaaS con IA",
            ],
            "Dueños de PyMEs, Aceleradoras y Builders Independientes",
            "Taller creativo latinoamericano fusionado con íconos geométricos de nube y automatización",
        ),
        (
            "Ciberseguridad Defensiva con IA: Protegiendo Organizaciones LATAM de Amenazas Modernas",
            "SOC asistido por agentes, detección de phishing en español/portugués y red teaming",
            "Brasil, México y Argentina",
            "Cybersecurity",
            [
                "Triage automatizado de alertas de seguridad con trazabilidad completa",
                "Defensa contra prompt injection y fuga de datos en aplicaciones generativas",
                "Ejercicios continuos de red teaming bilingüe",
            ],
            "CISOs, Analistas SOC y Arquitectos SecOps",
            "Escudo poligonal azul profundo interceptando líneas de código adversarias",
        ),
        (
            "IA en Medios, Creatividad y Producción Audiovisual en Español y Portugués",
            "Doblaje neuronal, localización cultural y derechos de autor en industrias creativas",
            "México, Argentina y Colombia",
            "Media & Entertainment",
            [
                "Localización natural respetando modismos regionales sin sonar robótico",
                "Flujos híbridos humano + IA para podcasts, video y diseño editorial",
                "Transparencia, atribución y marcas de agua digitales",
            ],
            "Productores de Medios, Directores Creativos y CMOs",
            "Micrófono de estudio estilizado rodeado de ondas cromáticas cálidas y espectro visual",
        ),
        (
            "Arquitecturas RAG de Grado Empresarial: Más Allá del Prototipo con Búsqueda Híbrida",
            "Chunking semántico, re-ranking, citas verificables y actualización incremental",
            "Pan-LATAM",
            "Data & AI Engineering",
            [
                "Por qué el RAG ingenuo falla con tablas financieras y PDFs complejos",
                "Búsqueda híbrida (léxica + vectorial) y evaluación con datasets dorados",
                "Control de acceso a nivel de documento (ACLs) en entornos corporativos",
            ],
            "Data Engineers, ML Engineers y Arquitectos de Soluciones",
            "Biblioteca geométrica translúcida con haces de luz conectando documentos y vectores",
        ),
        (
            "Minería Sostenible y Recursos Naturales: Seguridad Operativa y Optimización con IA",
            "Monitoreo geotécnico, seguridad en faena y eficiencia en consumo de agua y energía",
            "Chile, Perú y México",
            "Mining & Natural Resources",
            [
                "Predicción de mantenimiento en flotas pesadas autónomas y semiautónomas",
                "Visión por computadora para cumplimiento de equipo de protección personal",
                "Modelado ambiental para operaciones con menor huella hídrica",
            ],
            "Gerentes de Operaciones Mineras y Líderes de Innovación Industrial",
            "Cordillera andina minimalista con líneas topográficas luminosas en cobre y azul",
        ),
        (
            "Turismo y Hospitalidad Inteligente: Experiencias Hiper-Personalizadas en el Caribe y LATAM",
            "Pricing dinámico, conserjes multilingües y gestión predictiva de ocupación",
            "México, Costa Rica y República Dominicana",
            "Travel & Hospitality",
            [
                "Asistentes multilingües 24/7 conectados a motores reales de reservas",
                "Optimización de tarifas y paquetes según estacionalidad y eventos locales",
                "Cierre del ciclo de feedback de huéspedes en tiempo real",
            ],
            "Directores Comerciales de Hotelería, Aerolíneas y TravelTech",
            "Horizonte costero geométrico con brújula digital y ondas turquesa",
        ),
        (
            "Modernización de Sistemas Legados con Agentes de Código: De COBOL y Monolitos a la Nube",
            "Refactorización asistida, generación de pruebas y migración segura paso a paso",
            "Brasil, México y Argentina",
            "Software Engineering & Modernization",
            [
                "Documentación automática de sistemas legados críticos antes de migrar",
                "Pruebas de paridad automatizadas y revisión humana obligatoria",
                "Aceleración del ciclo SDLC con métricas reales de calidad y estabilidad",
            ],
            "VPs de Ingeniería, Arquitectos Empresariales y Tech Leads",
            "Bloques monolíticos oscuros transformándose en microservicios luminosos modulares",
        ),
        (
            "InsurTech y Gestión de Siniestros: Evaluación Multimodal en Minutos en Lugar de Semanas",
            "Procesamiento de fotos de siniestros, detección de inconsistencias y empatía al cliente",
            "México, Colombia y Chile",
            "Insurance & InsurTech",
            [
                "Validación multimodal de daños vehiculares y de hogar con escalación humana",
                "Reducción del tiempo de liquidación manteniendo control contra fraude",
                "Explicación clara de pólizas complejas en lenguaje ciudadano",
            ],
            "Directores de Siniestros, Actuarios y Líderes InsurTech",
            "Paraguas geométrico translúcido formado por nodos de luz azul y dorada",
        ),
        (
            "FinOps para IA Generativa: Cómo Escalar Agentes sin Sorpresas en la Factura Cloud",
            "Enrutamiento Pro/Flash, context caching, compactación de historial y presupuestos",
            "Pan-LATAM",
            "Cloud FinOps & Architecture",
            [
                "Impacto financiero de la compactación de historial y caché de contexto",
                "Estrategia de enrutamiento de modelos por complejidad de tarea",
                "Etiquetado de costos por unidad de negocio y alertas proactivas",
            ],
            "CFOs Tecnológicos, Líderes FinOps y Arquitectos Cloud",
            "Gráfica ascendente estilizada equilibrada por un medidor radial de eficiencia verde",
        ),
        (
            "Ecosistema de Startups de IA en LATAM: Capital, Infraestructura y Expansión Global",
            "Ventajas competitivas regionales, distribución B2B y alianzas cloud",
            "Brasil, México, Colombia y Chile",
            "Venture Capital & Startups",
            [
                "Por qué las startups LATAM construyen productos verticales altamente defensibles",
                "Estrategias de Go-To-Market desde LATAM hacia Norteamérica y Europa",
                "Uso eficiente de créditos cloud y arquitecturas multi-agente ligeras",
            ],
            "Founders, Inversionistas VC y Líderes de Ecosistema",
            "Cohete minimalista compuesto por líneas de circuito despegando sobre el mapa de LATAM",
        ),
        (
            "Human-in-the-Loop por Diseño: Construyendo Confianza Ejecutiva en Sistemas Agénticos",
            "Aprobaciones explícitas, autonomía progresiva y diseño de interfaces de supervisión",
            "Pan-LATAM",
            "AI Product & Governance",
            [
                "Clasificación de acciones de bajo riesgo vs. alto impacto irreversible",
                "Patrones de confirmación explícita en Google ADK antes de ejecutar acciones externas",
                "Cómo medir la confianza de usuarios de negocio en flujos agénticos",
            ],
            "Product Managers de IA, Diseñadores UX y Líderes de Operaciones",
            "Mano humana estilizada y nodo digital convergiendo en un punto de confirmación luminoso",
        ),
        (
            "Multi-Agente y Protocolo A2A: Cuando los Sistemas de Diferentes Áreas Colaboran",
            "Interoperabilidad entre agentes, contratos de herramientas y orquestación descentralizada",
            "Pan-LATAM",
            "Enterprise Architecture",
            [
                "Cuándo usar SequentialAgent, ParallelAgent o Coordinator en ADK",
                "Comunicación estándar entre agentes con Agent2Agent (A2A) y MCP",
                "Prevención de bucles infinitos y aislamiento de fallas en enjambres",
            ],
            "Arquitectos Empresariales y Líderes de Plataformas Agénticas",
            "Red hexagonal de agentes interconectados intercambiando paquetes de luz dorada",
        ),
        (
            "Balance Anual y Predicciones 2028: La Madurez de la IA Agéntica en América Latina",
            "Lecciones de los 26 episodios, casos destacados y hoja de ruta para el siguiente año",
            "Pan-LATAM",
            "Executive Retrospective",
            [
                "Los 5 patrones ganadores que separaron a los líderes de IA en LATAM",
                "Tendencias clave para el próximo ciclo: agentes multimodales y gobernanza automatizada",
                "Checklist ejecutivo de 90 días para iniciar el nuevo año fiscal",
            ],
            "CEOs, CTOs, CDOs y Toda la Comunidad de AI Transformation in LATAM",
            "Amanecer futurista sobre la silueta completa de América Latina con constelaciones doradas",
        ),
    ]

    episodes = []
    for idx, (title, theme, region, vertical, takeaways, audience, motif) in enumerate(
        blueprints, start=1
    ):
        pub_date = start + timedelta(days=14 * (idx - 1))
        episodes.append(
            {
                "episode_number": idx,
                "publish_date": pub_date.isoformat(),
                "title": title,
                "theme": theme,
                "latam_focus_region": region,
                "industry_vertical": vertical,
                "key_takeaways": takeaways,
                "target_audience": audience,
                "visual_motif": motif,
            }
        )

    return {
        "podcast_name": "AI Transformation in LATAM",
        "cadence": "biweekly",
        "year": year,
        "language": "Spanish (LATAM) with authentic English AI/Cloud terminology",
        "editorial_mission": (
            "Empoderar a líderes técnicos y ejecutivos de América Latina con arquitecturas "
            "prácticas, gobernanza responsable y casos sintéticos realistas para llevar la "
            "Inteligencia Artificial y los sistemas multi-agente del piloto a impacto medible."
        ),
        "episodes": episodes,
    }


def _build_episode_1_script() -> dict[str, Any]:
    """Rich 15-minute broadcast script (~1,950 words) for Episode 1."""
    segments = [
        {
            "segment_id": 1,
            "segment_name": "Cold Open & Bienvenida",
            "start_timestamp": "00:00",
            "end_timestamp": "01:45",
            "speaker": "Sofía Mendoza & Mateo Herrera",
            "audio_cue": "Intro synth cálido con percusión sutil latinoamericana (fade out a los 12s)",
            "dialogue": (
                "SOFÍA: ¡Hola y bienvenidos al primer episodio de AI Transformation in LATAM! "
                "Soy Sofía Mendoza, estratega de transformación con Inteligencia Artificial, y hoy "
                "arrancamos una temporada de veintiséis episodios bisemanales pensados para quienes "
                "están construyendo el futuro tecnológico de América Latina desde el terreno real.\n\n"
                "MATEO: ¡Qué gusto estar aquí, Sofía! Soy Mateo Herrera, arquitecto de nube y datos. "
                "Y quiero empezar con una cifra que seguro resuena en casi todas las salas de juntas "
                "de Ciudad de México, São Paulo, Bogotá y Santiago: en los últimos dieciocho meses, "
                "cientos de empresas en LATAM lanzaron pruebas de concepto con modelos fundacionales, "
                "pero alrededor del setenta por ciento todavía no logra cruzar el puente hacia producción.\n\n"
                "SOFÍA: Exacto. Hoy en quince minutos vamos a desmenuzar por qué tantos pilotos de IA "
                "en Latinoamérica se quedan en modo demostración, qué separa a las organizaciones que sí "
                "capturan retorno medible, y cuál es el plano arquitectónico y operativo mínimo viable "
                "para pasar de un chatbot aislado a sistemas agénticos confiables en producción. "
                "Quédate con nosotros porque al final te llevas un checklist práctico de noventa días."
            ),
        },
        {
            "segment_id": 2,
            "segment_name": "Contexto Regional LATAM: La Brecha del Piloto",
            "start_timestamp": "01:45",
            "end_timestamp": "05:15",
            "speaker": "Sofía Mendoza & Mateo Herrera",
            "audio_cue": "Transición suave tipo marimba digital",
            "dialogue": (
                "MATEO: Cuando analizamos el ecosistema empresarial de México, Brasil, Colombia y el "
                "Cono Sur, encontramos una paradoja fascinante. El entusiasmo ejecutivo está en máximos "
                "históricos y el talento de ingeniería en la región es extraordinariamente creativo. "
                "Sin embargo, cuando llega el momento de conectar un agente de IA a sistemas reales "
                "como un ERP, un CRM o un inventario operativo, aparecen tres muros recurrentes.\n\n"
                "SOFÍA: El primer muro es la fragmentación de datos. Muchas empresas en Latinoamérica "
                "crecieron rápido mediante adquisiciones o unidades regionales independientes. Eso significa "
                "que los catálogos de productos, las políticas comerciales y los historiales de servicio "
                "viven en hojas de cálculo, bases relacionales legadas y documentos PDF sin una capa "
                "unificada de gobierno. Si le conectas un modelo brillante a datos desactualizados o "
                "contradictorios, el agente simplemente automatiza la confusión a mayor velocidad.\n\n"
                "MATEO: El segundo muro es la ausencia de ingeniería de evaluación y observabilidad, "
                "lo que hoy llamamos AgentOps. En un piloto de dos semanas, un equipo prueba diez "
                "preguntas a mano, ve respuestas impresionantes y celebra. Pero en producción necesitas "
                "trazabilidad distribuida con OpenTelemetry, logs estructurados en JSON que capturen "
                "la intención del agente antes de invocar una herramienta y el resultado real después, "
                "y sobre todo suites de evaluación automatizadas con un golden dataset. Sin eso, cada "
                "cambio de prompt o de versión de modelo se siente como caminar a ciegas.\n\n"
                "SOFÍA: Y el tercer muro es cultural y financiero. A veces se eligen casos de uso "
                "demasiado amplios, como 'transformar toda la experiencia del cliente', sin una métrica "
                "financiera clara ni un dueño de negocio responsable. En LATAM, donde los presupuestos "
                "de tecnología se evalúan con disciplina estricta de ROI, un proyecto que no demuestra "
                "ahorro de horas, reducción de errores o incremento de conversión en menos de dos "
                "trimestres pierde patrocinio rápidamente. Por eso la conversación madura ya no es sobre "
                "qué modelo está de moda, sino sobre cómo diseñar procesos gobernados de punta a punta."
            ),
        },
        {
            "segment_id": 3,
            "segment_name": "Deep Dive: Arquitectura de Referencia de PoC a Producción",
            "start_timestamp": "05:15",
            "end_timestamp": "10:15",
            "speaker": "Mateo Herrera & Sofía Mendoza",
            "audio_cue": "Sting corto tecnológico de 3 segundos",
            "dialogue": (
                "SOFÍA: Bajemos esto a tierra con un escenario sintético pero muy representativo "
                "de la región. Imaginemos a 'AndesRetail', un distribuidor regional ficticio que opera "
                "en México, Colombia y Perú. Su primer piloto fue un agente monolítico al que le "
                "pidieron responder preguntas de catálogo, calcular descuentos, revisar entregas y "
                "emitir notas de crédito. Todo dentro de un solo prompt gigantesco.\n\n"
                "MATEO: Clásico antipatrón del agente monolítico. ¿Qué pasó? El contexto creció sin "
                "control, la latencia subió por encima de doce segundos, el costo por conversación se "
                "disparó y, peor aún, el modelo empezó a confundir políticas de devolución de Colombia "
                "con reglas fiscales de México. Cuando rediseñaron la solución usando principios "
                "modernos de Google ADK y patrones multi-agente, dividieron el problema en roles claros.\n\n"
                "SOFÍA: Cuéntanos cómo quedó esa arquitectura paso a paso, Mateo.\n\n"
                "MATEO: Primero aplicaron orquestación modular: un agente coordinador ligero enruta la "
                "solicitud hacia especialistas pequeños con instrucciones constitucionales muy claras. "
                "Un agente consulta políticas y catálogo usando búsqueda semántica con memoria "
                "persistente; otro prepara la propuesta comercial con esquemas JSON estrictos validados "
                "en Pydantic; y un tercer agente de autoevaluación revisa que no haya datos personales "
                "expuestos ni promesas fuera de política antes de responder.\n\n"
                "SOFÍA: Me encanta el tema de los esquemas estrictos y el manejo guiado de errores. "
                "En lugar de dejar que una herramienta falle con un stack trace críptico cuando falta "
                "un parámetro, cada herramienta devuelve un objeto de error descriptivo con instrucciones "
                "de recuperación para el LLM. Así el agente se autocorrige en milisegundos sin romper "
                "la experiencia del usuario.\n\n"
                "MATEO: Totalmente. Y sumaron tres piezas clave de FinOps y confiabilidad. Primero, "
                "enrutamiento estratégico de modelos: reservar modelos de razonamiento profundo como "
                "Gemini Pro para planeación compleja y redacción larga, y usar Gemini Flash para "
                "clasificación, extracción estructurada y verificación rápida. Eso redujo el costo por "
                "operación en más de sesenta por ciento. Segundo, compactación de historial con "
                "ventanas deslizantes para que conversaciones largas no inflen los tokens ni degraden "
                "la atención del modelo. Y tercero, un gancho explícito de Human-in-the-Loop para "
                "cualquier acción de alto impacto, como emitir una nota de crédito superior a cierto "
                "umbral o publicar contenido oficial hacia clientes.\n\n"
                "SOFÍA: Ese punto de Human-in-the-Loop es oro puro para comités de riesgo en América "
                "Latina. Cuando un director financiero o un oficial de cumplimiento ve que la autonomía "
                "del agente tiene frenos programáticos auditables, que las credenciales viven en Secret "
                "Manager sin llaves quemadas en código, y que cada log pasa por redacción activa de PII "
                "como correos, teléfonos, CURP o CPF antes de tocar disco, la conversación pasa del "
                "miedo a la aprobación ejecutiva."
            ),
        },
        {
            "segment_id": 4,
            "segment_name": "Playbook Práctico de 90 Días para CTOs y CDOs",
            "start_timestamp": "10:15",
            "end_timestamp": "13:30",
            "speaker": "Sofía Mendoza & Mateo Herrera",
            "audio_cue": "Pulso rítmico suave para sección de playbook",
            "dialogue": (
                "SOFÍA: Si nos estás escuchando camino a la oficina o planeando tu roadmap del próximo "
                "trimestre, aquí tienes nuestro playbook en tres bloques de treinta días para salir "
                "de la trampa del piloto eterno.\n\n"
                "MATEO: Días uno a treinta: selección quirúrgica y contrato de datos. Elige un único "
                "flujo de negocio con volumen frecuente, dolor medible y fuentes de verdad claras. "
                "Documenta tus herramientas con nombres altamente descriptivos, docstrings exhaustivos "
                "y esquemas de entrada y salida inmutables. Nada de herramientas genéricas tipo "
                "'actualizar_sistema'; mejor 'crear_solicitud_credito_pyme' o 'validar_factura_fiscal'.\n\n"
                "SOFÍA: Días treinta y uno a sesenta: gobernanza, memoria y evaluación continua. "
                "Conecta sesiones persistentes en base de datos, mueve la consolidación pesada de "
                "memoria a tareas asíncronas en segundo plano para no bloquear al usuario, y construye "
                "tu primer golden dataset de treinta a cincuenta casos reales sintéticos. Configura "
                "tu pipeline de CI/CD en GitHub Actions para que cada Pull Request corra pruebas de "
                "esquema, redacción de PII y regresión de trayectoria de herramientas antes de hacer merge.\n\n"
                "MATEO: Y días sesenta y uno a noventa: despliegue reproducible con Infraestructura "
                "como Código y adopción humana. Provisiona tus secretos, cuentas de servicio con "
                "privilegio mínimo, buckets y servicios de Cloud Run o Agent Engine usando Terraform. "
                "Lanza primero con un grupo piloto de campeones internos, mide latencia, costo por "
                "tarea completada y tasa de aprobación humana en tus paneles de OpenTelemetry, y usa "
                "esa evidencia dura para justificar la expansión al resto de la organización.\n\n"
                "SOFÍA: Fíjate cómo este enfoque cambia por completo la narrativa. Dejas de presentar "
                "'una demo bonita de IA' y empiezas a operar un producto digital medible, seguro y "
                "auditable que cualquier comité de dirección en LATAM puede respaldar con confianza."
            ),
        },
        {
            "segment_id": 5,
            "segment_name": "Conclusiones y Adelanto del Próximo Episodio",
            "start_timestamp": "13:30",
            "end_timestamp": "15:00",
            "speaker": "Sofía Mendoza & Mateo Herrera",
            "audio_cue": "Outro musical luminoso subiendo progresivamente hasta 15:00",
            "dialogue": (
                "MATEO: Para cerrar este primer episodio, repasemos tres ideas clave que puedes "
                "compartir hoy mismo con tu equipo. Primero: el problema rara vez es la inteligencia "
                "del modelo base; casi siempre es la falta de arquitectura modular, datos gobernados "
                "y evaluación continua. Segundo: combina enrutamiento Pro y Flash con compactación "
                "de contexto desde el día uno para que tus costos escalen de forma predecible. "
                "Y tercero: diseña guardrails, redacción de PII y pausas Human-in-the-Loop como "
                "código de primera clase, nunca como un parche al final.\n\n"
                "SOFÍA: En dos semanas regresamos con nuestro segundo episodio, donde entraremos de "
                "lleno al sector más dinámico de la región: Banca y FinTech en Tiempo Real en Brasil "
                "y México. Vamos a explorar cómo los sistemas multi-agente están transformando el "
                "crédito inclusivo para PyMEs y la prevención de fraude en milisegundos bajo estricta "
                "supervisión regulatoria.\n\n"
                "MATEO: Recuerda que en nuestro portal web puedes consultar el calendario completo "
                "de los veintiséis episodios del año, descargar el guion completo, escuchar el audio "
                "y explorar la descripción gráfica de cada capítulo.\n\n"
                "SOFÍA: Muchas gracias por acompañarnos en AI Transformation in LATAM. ¡Nos escuchamos "
                "en dos semanas para seguir construyendo IA en producción con impacto real!"
            ),
        },
    ]

    full_text = " ".join(s["dialogue"] for s in segments)
    word_count = len(full_text.split())
    return {
        "episode_number": 1,
        "title": "Del Piloto a Producción: Por Qué el 70% de los Proyectos de IA en LATAM se Estancan",
        "subtitle": "Arquitectura multi-agente, AgentOps y el playbook de 90 días para capturar ROI real en América Latina",
        "hosts": ["Sofía Mendoza", "Mateo Herrera"],
        "target_duration_minutes": 15,
        "estimated_duration_minutes": 15.0,
        "word_count": word_count,
        "summary": (
            "En el episodio inaugural, Sofía Mendoza y Mateo Herrera analizan por qué cerca del "
            "70% de los pilotos de IA en LATAM no llegan a producción y presentan una arquitectura "
            "multi-agente gobernada con enrutamiento Pro/Flash, compactación de contexto, redacción "
            "de PII, Human-in-the-Loop y un plan ejecutable de 90 días."
        ),
        "show_notes": [
            "Los 3 muros que frenan la IA empresarial en LATAM: fragmentación de datos, falta de AgentOps y métricas difusas.",
            "Antipatrón del agente monolítico vs. arquitectura modular Sequential + Parallel en Google ADK.",
            "FinOps de IA: enrutamiento estratégico Gemini Pro + Gemini Flash y compactación de historial.",
            "Seguridad por diseño: redacción de PII (CURP, CPF, emails), Secret Manager y pausas Human-in-the-Loop.",
            "Playbook de 90 días en 3 sprints para CTOs, CDOs y líderes de plataforma.",
        ],
        "segments": segments,
    }


def _build_episode_2_script() -> dict[str, Any]:
    """Rich 15-minute broadcast script (~1,950 words) for Episode 2."""
    segments = [
        {
            "segment_id": 1,
            "segment_name": "Cold Open: La Revolución FinTech en Brasil y México",
            "start_timestamp": "00:00",
            "end_timestamp": "01:45",
            "speaker": "Sofía Mendoza & Mateo Herrera",
            "audio_cue": "Intro synth moderno con acento rítmico brasileño-mexicano (12s)",
            "dialogue": (
                "SOFÍA: ¡Bienvenidos de vuelta a AI Transformation in LATAM! Soy Sofía Mendoza, "
                "acompañada como cada dos semanas por Mateo Herrera. Hoy entramos al corazón del "
                "ecosistema más competitivo y regulado de nuestra región: Banca y FinTech en Tiempo "
                "Real en Brasil y México.\n\n"
                "MATEO: ¡Hola a todos! Si hay un laboratorio mundial de innovación financiera, es "
                "América Latina. Entre el crecimiento exponencial de pagos instantáneos como Pix en "
                "Brasil, la digitalización acelerada de neobancos en México y millones de pequeñas "
                "empresas buscando capital de trabajo, la presión por tomar decisiones de crédito y "
                "seguridad en milisegundos nunca ha sido tan alta.\n\n"
                "SOFÍA: En los próximos quince minutos veremos cómo los equipos de ingeniería y riesgo "
                "están combinando modelos clásicos de machine learning con enjambres multi-agente para "
                "lograr dos objetivos que antes parecían opuestos: ampliar el crédito inclusivo para "
                "PyMEs sub-bancarizadas y, al mismo tiempo, frenar el fraude sofisticado con "
                "explicabilidad total ante los reguladores."
            ),
        },
        {
            "segment_id": 2,
            "segment_name": "El Doble Reto: Inclusión Financiera y Fraude Sofisticado",
            "start_timestamp": "01:45",
            "end_timestamp": "05:15",
            "speaker": "Sofía Mendoza & Mateo Herrera",
            "audio_cue": "Transición electrónica limpia",
            "dialogue": (
                "SOFÍA: Empecemos por el lado humano y económico. En México y Brasil, las micro y "
                "pequeñas empresas representan más del noventa por ciento de las unidades económicas "
                "y generan la mayor parte del empleo formal e informal. Sin embargo, los modelos "
                "tradicionales de scoring crediticio dependen casi exclusivamente de historiales "
                "bancarios largos que muchos emprendedores simplemente no tienen.\n\n"
                "MATEO: Exactamente. Y mientras tanto, los flujos de datos alternativos ya existen: "
                "facturación electrónica estructurada, flujos de caja en billeteras digitales, "
                "estacionalidad de ventas en comercios locales y recibos de proveedores. El reto "
                "técnico es integrar señales estructuradas y no estructuradas sin sacrificar velocidad "
                "ni abrir puertas a sesgos ocultos.\n\n"
                "SOFÍA: Y del otro lado de la moneda está el fraude. Los atacantes también usan IA "
                "generativa para crear identidades sintéticas, documentos alterados y campañas de "
                "ingeniería social hiperrealistas en español y portugués. Si un banco responde con "
                "reglas rígidas heredadas, dispara los falsos positivos y bloquea transacciones "
                "legítimas de clientes reales, lo que destruye la lealtad en segundos.\n\n"
                "MATEO: Por eso las arquitecturas más avanzadas de LATAM ya no confían en un solo "
                "modelo aislado. Están adoptando pipelines híbridos donde modelos tabulares y de "
                "grafos operan en menos de cincuenta milisegundos para la detección inicial, y un "
                "sistema multi-agente especializado se activa en casos ambiguos o de alto valor para "
                "investigar evidencia multimodal, redactar un dictamen explicable y escalar a un "
                "analista humano cuando el riesgo supera el umbral."
            ),
        },
        {
            "segment_id": 3,
            "segment_name": "Arquitectura Multi-Agente para Crédito y Antifraude",
            "start_timestamp": "05:15",
            "end_timestamp": "10:15",
            "speaker": "Mateo Herrera & Sofía Mendoza",
            "audio_cue": "Sting corto de datos en flujo",
            "dialogue": (
                "SOFÍA: Ilustremos esto con un caso sintético llamado 'SolFin', una plataforma ficticia "
                "de crédito para PyMEs que opera entre Monterrey y São Paulo. Cuando un taller o un "
                "comercio solicita una línea de capital de trabajo, ¿cómo colaboran los agentes sin "
                "violar las normativas de privacidad como LGPD en Brasil o la LFPDPPP en México?\n\n"
                "MATEO: Gran pregunta. Lo primero es una capa obligatoria de sanitización y redacción "
                "de PII en el borde. Antes de que cualquier documento o log toque la capa de "
                "observabilidad o memoria semántica, un plugin de guardrails con Cloud DLP y reglas "
                "locales enmascara automáticamente CURP, RFC, CPF, números de tarjeta y teléfonos. "
                "Los agentes trabajan con identificadores seudonimizados y señales financieras agregadas.\n\n"
                "SOFÍA: ¿Y cómo se reparten el trabajo dentro del enjambre?\n\n"
                "MATEO: En el patrón que mejor resultados da, el proceso corre en tres etapas claras. "
                "Primero, un agente de ingesta y normalización impulsado por Gemini Flash extrae "
                "flujos de ingresos, estacionalidad y concentración de clientes desde documentos "
                "contables sintéticos, validando cada campo contra un esquema JSON estricto. Segundo, "
                "en paralelo, corren dos agentes: un agente evaluador de riesgo crediticio con Gemini "
                "Pro que sintetiza capacidad de pago y factores macro locales, y un agente verificador "
                "antifraude que contrasta consistencia de metadatos y patrones atípicos contra una "
                "memoria vectorial persistente de tipologías de fraude conocidas.\n\n"
                "SOFÍA: Me llama la atención el uso de memoria vectorial persistente aquí. Eso permite "
                "que, cuando los analistas detectan una nueva modalidad de fraude en una ciudad, ese "
                "patrón anonimizado se consolide de forma asíncrona en segundo plano y quede disponible "
                "para todos los agentes en segundos, sin frenar el tiempo de respuesta del cliente.\n\n"
                "MATEO: Exacto. Y la tercera etapa es la que conquista a los auditores y a la banca "
                "central: el agente consolidador genera un expediente de decisión explicable en "
                "lenguaje claro, registrando intención antes de cada consulta y resultado verificado "
                "después mediante trazas de OpenTelemetry. Si la solicitud es de monto bajo y todos "
                "los controles pasan con puntaje alto, puede avanzar de manera fluida; pero si el "
                "crédito supera el límite de autonomía o existe cualquier alerta de fraude, el sistema "
                "ejecuta un freno obligatorio Human-in-the-Loop y entrega el caso resumido al comité "
                "de riesgo humano para confirmación explícita."
            ),
        },
        {
            "segment_id": 4,
            "segment_name": "Guía de Cumplimiento, Explicabilidad y Métricas Clave",
            "start_timestamp": "10:15",
            "end_timestamp": "13:30",
            "speaker": "Sofía Mendoza & Mateo Herrera",
            "audio_cue": "Pulso rítmico suave para recomendaciones ejecutivas",
            "dialogue": (
                "SOFÍA: Para los VPs de Ingeniería, Directores de Riesgo y Founders FinTech que nos "
                "escuchan, ¿qué cuatro controles son innegociables antes de poner un agente financiero "
                "frente a clientes reales en LATAM?\n\n"
                "MATEO: Control número uno: cero decisiones de caja negra. Cada recomendación de "
                "crédito o bloqueo por sospecha de fraude debe incluir las tres señales principales "
                "que sustentaron el resultado, trazadas hasta las herramientas y datos exactos que "
                "se consultaron. Si no puedes auditar por qué el agente dijo que no, no está listo "
                "para producción.\n\n"
                "SOFÍA: Control número dos: pruebas de sesgo y datasets dorados bilingües. Tu suite "
                "de evaluación automatizada en CI/CD debe incluir escenarios representativos de "
                "diferentes regiones, tamaños de empresa y perfiles demográficos sintéticos para "
                "confirmar que el sistema mantiene equidad y consistencia ante actualizaciones de modelo.\n\n"
                "MATEO: Control número tres: gestión segura de secretos y aislamiento de red. Todas "
                "las llaves de API y credenciales de integración con burós o pasarelas de pago deben "
                "inyectarse desde Secret Manager con rotación automática y cuentas de servicio "
                "provisionadas con Terraform bajo principio de menor privilegio.\n\n"
                "SOFÍA: Y control número cuatro: medir impacto de negocio en balance. No basta con "
                "medir precisión del modelo; mide reducción de falsos positivos en pagos, tiempo "
                "promedio de aprobación para una PyME legítima, tasa de mora temprana y costo por "
                "expediente evaluado. Cuando conectas la arquitectura técnica con esos indicadores "
                "financieros, el caso de negocio se defiende solo.\n\n"
                "MATEO: Agregaría un detalle operativo muy valioso para equipos en crecimiento: "
                "diseña tus pruebas de carga simulando picos reales de quincena, Buen Fin y Black "
                "Friday en Brasil y México. En esos días el volumen de transacciones puede multiplicarse "
                "por diez en cuestión de minutos. Si tu arquitectura separa la ruta crítica de baja "
                "latencia en Gemini Flash de los análisis profundos asíncronos en Gemini Pro, y aplica "
                "compactación automática de contexto en conversaciones largas de revisión, el sistema "
                "absorbe los picos sin degradar el servicio ni disparar la factura de infraestructura. "
                "Esa disciplina de ingeniería es la que convierte un prototipo financiero en una "
                "plataforma confiable a escala regional."
            ),
        },
        {
            "segment_id": 5,
            "segment_name": "Cierre y Vista Previa del Episodio 3",
            "start_timestamp": "13:30",
            "end_timestamp": "15:00",
            "speaker": "Sofía Mendoza & Mateo Herrera",
            "audio_cue": "Outro musical energético fade out suave",
            "dialogue": (
                "MATEO: Resumiendo lo que nos llevamos hoy de Brasil y México: la combinación de "
                "modelos rápidos de detección, enjambres multi-agente explicables, memoria vectorial "
                "antifraude y supervisión Human-in-the-Loop permite hacer algo histórico en América "
                "Latina: abrir la puerta del crédito formal a miles de PyMEs mientras elevamos la "
                "vara de seguridad y cumplimiento regulatorio.\n\n"
                "SOFÍA: Y recuerda que la privacidad no es un obstáculo para la velocidad; cuando "
                "automatizas la redacción de PII y la observabilidad desde el primer commit, avanzas "
                "mucho más rápido con tus áreas legales y de seguridad.\n\n"
                "MATEO: En nuestro próximo episodio del calendario bisemanal viajaremos al mundo del "
                "Retail Omnicanal Inteligente en México y Chile, para explorar cómo la IA predictiva "
                "y los agentes conversacionales están transformando inventarios y última milla.\n\n"
                "SOFÍA: Ya puedes explorar en nuestro portal web los dos primeros episodios completos "
                "con su audio, guion detallado, descripción gráfica y el calendario completo de los "
                "veintiséis capítulos del año. ¡Soy Sofía Mendoza!\n\n"
                "MATEO: Y yo Mateo Herrera. ¡Gracias por escuchar AI Transformation in LATAM y nos "
                "vemos en el siguiente episodio!"
            ),
        },
    ]

    full_text = " ".join(s["dialogue"] for s in segments)
    word_count = len(full_text.split())
    return {
        "episode_number": 2,
        "title": "Banca y FinTech en Tiempo Real: Agentes de IA para Crédito Inclusivo y Prevención de Fraude",
        "subtitle": "Cómo los enjambres multi-agente en Brasil y México equilibran velocidad, explicabilidad y cumplimiento",
        "hosts": ["Sofía Mendoza", "Mateo Herrera"],
        "target_duration_minutes": 15,
        "estimated_duration_minutes": 15.0,
        "word_count": word_count,
        "summary": (
            "Sofía Mendoza y Mateo Herrera exploran cómo la banca y las FinTech en Brasil y México "
            "combinan modelos de baja latencia con agentes especializados de crédito y antifraude, "
            "protegiendo datos sensibles con redacción de PII (CURP/CPF) y controles Human-in-the-Loop."
        ),
        "show_notes": [
            "Crédito inclusivo para PyMEs en Brasil y México usando señales alternativas de flujo de caja.",
            "Defensa contra fraude sintético sin disparar falsos positivos en pagos instantáneos.",
            "Arquitectura paralela: agente de ingesta (Flash) + evaluador crediticio (Pro) + verificador antifraude.",
            "Cumplimiento LGPD/LFPDPPP con redacción automática de PII y trazabilidad explicable en OpenTelemetry.",
            "Los 4 controles innegociables antes de desplegar agentes financieros en producción.",
        ],
        "segments": segments,
    }


_COVER_SPECS = {
    1: {
        "image_prompt": (
            "Editorial minimalist podcast cover art representing AI transformation across Latin "
            "America: luminous geometric neural bridge connecting abstract skylines of Mexico City, "
            "Sao Paulo, and Bogota against a deep midnight indigo sky, electric cobalt and emerald "
            "accents, crisp vector aesthetics, no text."
        ),
        "graphic_description": (
            "Composición editorial moderna sobre un degradado azul medianoche e índigo que simboliza "
            "la transición tecnológica de América Latina. Dos órbitas geométricas en turquesa y ámbar "
            "enmarcan un ecualizador de 36 barras sonoras que representa las voces ejecutivas de la "
            "región conectando pilotos aislados con sistemas agénticos en producción."
        ),
        "color_palette": ["#0B1F3A", "#1A73E8", "#00BFA5", "#F9AB00"],
    },
    2: {
        "image_prompt": (
            "Editorial minimalist podcast cover art representing real-time FinTech and inclusive "
            "credit AI in Brazil and Mexico: golden and teal acoustic soundwaves weaving through "
            "translucent geometric security shields over deep emerald-navy gradient, modern executive "
            "style, no text."
        ),
        "graphic_description": (
            "Diseño visual inspirado en la velocidad de los pagos en tiempo real y la confianza "
            "financiera en Brasil y México. Un fondo degradado verde petróleo y azul profundo "
            "sostiene ondas armónicas doradas y cian que simbolizan el equilibrio entre inclusión "
            "crediticia ágil, prevención de fraude en milisegundos y supervisión humana."
        ),
        "color_palette": ["#08262C", "#0F5C6E", "#26C6DA", "#FFB300"],
    },
}


async def run_governed_demo_production(auto_approve: bool = True) -> dict[str, Any]:
    """Execute the full 4-agent production flow (26-ep calendar + 2 full episodes)."""
    settings = get_settings()
    if auto_approve:
        settings.auto_approve_publish = True

    tracer = get_tracer("podcast_swarm.demo_runner")
    consolidator = AsyncMemoryConsolidator()

    with tracer.start_as_current_span("podcast_production_pipeline.demo") as root_span:
        # 1. Calendar Planner Agent
        with tracer.start_as_current_span("agent.calendar_planner_agent"):
            logger.info("agent_intent", agent_name="calendar_planner_agent", action="generate_26_ep_calendar")
            cal_payload = build_annual_biweekly_calendar_payload(year=2027)
            cal_res = save_biweekly_podcast_calendar(json.dumps(cal_payload, ensure_ascii=False))
            assert cal_res["status"] == "ok", f"Calendar save failed: {cal_res}"
            logger.info("agent_outcome", agent_name="calendar_planner_agent", status="ok", episodes=26)

        scripts = {1: _build_episode_1_script(), 2: _build_episode_2_script()}
        published_summaries = []

        # Strictly honor max_episodes_to_generate (default = 2)
        for ep_num in range(1, settings.max_episodes_to_generate + 1):
            with tracer.start_as_current_span(f"episode_pipeline.ep_{ep_num:02d}"):
                # 2. Scriptwriter Agent
                ep_brief = load_podcast_calendar_episode(ep_num)
                assert ep_brief["status"] == "ok"
                script_res = save_fifteen_minute_podcast_script(
                    episode_number=ep_num,
                    script_json=json.dumps(scripts[ep_num], ensure_ascii=False),
                )
                assert script_res["status"] == "ok", f"Script save failed: {script_res}"

                # 3. Parallel Stage: Cover Art Agent + Editorial Self-Eval Agent
                spec = _COVER_SPECS[ep_num]
                cover_res, eval_res = await asyncio.gather(
                    asyncio.to_thread(
                        generate_episode_cover_artwork,
                        episode_number=ep_num,
                        title=scripts[ep_num]["title"],
                        image_prompt=spec["image_prompt"],
                        graphic_description=spec["graphic_description"],
                        color_palette=spec["color_palette"],
                    ),
                    asyncio.to_thread(evaluate_podcast_script_quality, ep_num),
                )
                assert cover_res["status"] == "ok", f"Cover art failed: {cover_res}"
                assert eval_res["status"] == "ok", f"Self-eval failed: {eval_res}"
                assert eval_res["evaluation"]["passed"], f"Self-eval did not pass: {eval_res}"

                # 4. Producer & Publisher Agent (Audio + HITL + Portal)
                audio_res = synthesize_podcast_episode_audio(ep_num)
                assert audio_res["status"] == "ok", f"Audio synthesis failed: {audio_res}"

                approval_res = request_human_publish_approval(
                    episode_number=ep_num,
                    summary_for_reviewer=(
                        f"Ep {ep_num}: {scripts[ep_num]['title']} "
                        f"(Eval {eval_res['evaluation']['overall_score']}/100)"
                    ),
                )
                approved = approval_res.get("approval_status") == "approved"
                pub_res = publish_podcast_portal_episode(ep_num, human_approved=approved)
                assert pub_res["status"] == "ok", f"Publish failed: {pub_res}"

                # Async non-blocking memory consolidation
                consolidator.schedule_consolidation(
                    namespace="published_episodes",
                    content=(
                        f"Published Episode {ep_num}: {scripts[ep_num]['title']} — "
                        f"{scripts[ep_num]['summary']}"
                    ),
                    metadata={"episode_number": ep_num, "eval_score": eval_res["evaluation"]["overall_score"]},
                )
                published_summaries.append(pub_res)

        await consolidator.flush()
        root_span.set_status(Status(StatusCode.OK))

    return {
        "status": "ok",
        "calendar_episodes": 26,
        "published_episodes": len(published_summaries),
        "portal_path": "site/index.html",
    }
