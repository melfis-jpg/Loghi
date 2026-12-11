import os
import re
import gzip
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

# Dizionario alias ID/nomi normalizzati -> chiave canonica normalizzata
EXTRA_ID_ALIASES = {
    "raiplaysport1.it": "raiplaysport1",
    "raiplaysport2.it": "raiplaysport2",
    "raiplaysport3.it": "raiplaysport3",
    "raiplaysport3it": "raiplaysport3",
}

# Lista unificata di tutte le sorgenti EPG (senza duplicati)
EPG_SOURCES = [
    "https://www.open-epg.com/files/unitedkingdom.xml.gz",
    "https://iptv-epg.org/files/epg-it.xml.gz",
    "https://www.open-epg.com/files/italy8.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/SamsungTVPlus/it.xml",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/PlutoTV/it.xml",
    "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_DUMMY_CHANNELS.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/world/epg.xml",
    "https://www.epgitalia.tv/guide2",
    "https://epgshare01.online/epgshare01/epg_ripper_RAKUTEN1.xml.gz",
]


def normalize_name(text):
    """Normalizza un nome o ID canale (gestendo formati tipo Canale.5.it e Canale5.it)."""
    if not text:
        return ""
    raw_low = text.lower().strip()
    if raw_low in EXTRA_ID_ALIASES:
        return EXTRA_ID_ALIASES[raw_low]
    cleaned = re.sub(r"\.(it|uk|ch|de|fr|es|us)$", "", raw_low)
    cleaned = re.sub(r"[\._\-]+", " ", cleaned)
    cleaned = re.sub(r"\b(hd|fhd|uhd|4k|sd|plus|it|ita)\b", "", cleaned)
    cleaned = re.sub(r"[^a-z0-9]+", "", cleaned)
    return EXTRA_ID_ALIASES.get(cleaned, cleaned)


def build_dot_variant(ch_id):
    """Genera una variante alternativa con/senza punto prima del suffisso paese (es. Canale5.it <-> Canale.5.it)."""
    if not ch_id or "." not in ch_id:
        return None
    parts = ch_id.rsplit(".", 1)
    base, tld = parts[0], parts[1]
    if "." in base:
        return f"{base.replace('.', '')}.{tld}"
    dotted = re.sub(r"([a-zA-Z]+)([0-9]+)", r"\1.\2", base)
    if dotted != base:
        return f"{dotted}.{tld}"
    return None


def download_and_parse_xml(url, timeout=30):
    """Scarica e fa il parsing di un XML remoto (supporta sia .gz sia .xml plain)."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw_data = response.read()

        if url.lower().endswith(".gz") or raw_data[:2] == b"\x1f\x8b":
            xml_text = gzip.decompress(raw_data).decode("utf-8", errors="ignore")
        else:
            xml_text = raw_data.decode("utf-8", errors="ignore")

        xml_text = xml_text.lstrip("\ufeff").strip()
        if not xml_text.startswith("<"):
            raise ValueError("La risposta non sembra un documento XML valido.")

        return ET.fromstring(xml_text)
    except Exception as e:
        print(f"Avviso download/parsing {url}: {e}")
        return None


def add_programme(root, ch_id, start_dt, stop_dt, title, desc):
    """Aggiunge un tag <programme> formattato correttamente."""
    prog = ET.SubElement(
        root,
        "programme",
        attrib={
            "start": start_dt.strftime("%Y%m%d%H%M%S +0100"),
            "stop": stop_dt.strftime("%Y%m%d%H%M%S +0100"),
            "channel": ch_id,
        },
    )
    ET.SubElement(prog, "title", attrib={"lang": "it"}).text = title
    ET.SubElement(prog, "desc", attrib={"lang": "it"}).text = desc


def clone_programme_for_channel(programme, target_ch_id):
    """Clona un elemento <programme> assegnandolo al canale target_ch_id."""
    prog_copy = ET.Element(
        "programme",
        attrib={k: v for k, v in programme.attrib.items() if k != "channel"},
    )
    prog_copy.attrib["channel"] = target_ch_id
    for child in programme:
        child_copy = ET.Element(child.tag, attrib=child.attrib)
        child_copy.text = child.text
        for sub in child:
            sub_copy = ET.SubElement(sub.tag, attrib=sub.attrib)
            sub_copy.text = sub.text
            child_copy.append(sub_copy)
        prog_copy.append(child_copy)
    return prog_copy


def generate_epg(output_file="epg.xml"):
    root = ET.Element("tv", attrib={"generator-info-name": "Ultimate-Hybrid-EPG"})
    now = datetime.now()
    seen_channels = set()
    norm_to_canonical_id = {}
    source_id_to_canonical = {}
    canonical_to_variant = {}
    external_prog_channels = set()

    # 1 e 2. Caricamento automatico di TUTTI i canali e programmi da tutte le sorgenti
    for url in EPG_SOURCES:
        source = download_and_parse_xml(url)
        if source is None:
            continue

        try:
            for channel in source.findall("channel"):
                raw_ch_id = (channel.get("id") or "").strip()
                display_names = [
                    (dn.text or "").strip()
                    for dn in channel.findall("display-name")
                    if (dn.text or "").strip()
                ]
                fallback_label = display_names[0] if display_names else raw_ch_id
                norm_key = normalize_name(fallback_label) or normalize_name(raw_ch_id)

                if not raw_ch_id and not norm_key:
                    continue

                if norm_key and norm_key in norm_to_canonical_id:
                    canonical_id = norm_to_canonical_id[norm_key]
                else:
                    canonical_id = raw_ch_id if raw_ch_id else f"auto_{norm_key}.it"
                    if norm_key:
                        norm_to_canonical_id[norm_key] = canonical_id

                if raw_ch_id:
                    source_id_to_canonical[raw_ch_id.lower()] = canonical_id
                    variant_id = build_dot_variant(raw_ch_id)
                    if variant_id and variant_id.lower() != raw_ch_id.lower():
                        source_id_to_canonical[variant_id.lower()] = canonical_id
                        canonical_to_variant[canonical_id] = variant_id

                for dn in display_names:
                    dn_norm = normalize_name(dn)
                    if dn_norm and dn_norm not in norm_to_canonical_id:
                        norm_to_canonical_id[dn_norm] = canonical_id

                if canonical_id.lower() not in seen_channels:
                    seen_channels.add(canonical_id.lower())
                    ch_copy = ET.Element("channel", attrib={"id": canonical_id})
                    if display_names:
                        for dn_text in display_names:
                            dn_elem = ET.SubElement(ch_copy, "display-name")
                            dn_elem.text = dn_text
                    else:
                        dn_elem = ET.SubElement(ch_copy, "display-name")
                        dn_elem.text = canonical_id
                    root.append(ch_copy)

                variant_id = canonical_to_variant.get(canonical_id)
                if variant_id and variant_id.lower() not in seen_channels:
                    seen_channels.add(variant_id.lower())
                    var_copy = ET.Element("channel", attrib={"id": variant_id})
                    dn_var = ET.SubElement(var_copy, "display-name")
                    dn_var.text = display_names[0] if display_names else variant_id
                    root.append(var_copy)

            for programme in source.findall("programme"):
                raw_ref = (programme.get("channel") or "").strip()
                if not raw_ref:
                    continue
                canonical_ref = source_id_to_canonical.get(
                    raw_ref.lower(),
                    norm_to_canonical_id.get(normalize_name(raw_ref), raw_ref),
                )
                external_prog_channels.add(canonical_ref.lower())
                norm_ref = normalize_name(canonical_ref)
                if norm_ref:
                    external_prog_channels.add(norm_ref)

                root.append(clone_programme_for_channel(programme, canonical_ref))

                variant_id = canonical_to_variant.get(canonical_ref) or build_dot_variant(canonical_ref)
                if variant_id and variant_id.lower() != canonical_ref.lower():
                    if variant_id.lower() not in seen_channels:
                        seen_channels.add(variant_id.lower())
                        var_ch = ET.Element("channel", attrib={"id": variant_id})
                        ET.SubElement(var_ch, "display-name").text = variant_id
                        root.append(var_ch)
                    root.append(clone_programme_for_channel(programme, variant_id))
        except Exception as e:
            print(f"Errore filtraggio sorgente {url}: {e}")

    # Espone anche tutti gli alias noti collegandoli al canale canonico se già presente
    existing_progs = list(root.findall("programme"))
    progs_by_channel = {}
    for p in existing_progs:
        c_id = p.get("channel", "").lower()
        progs_by_channel.setdefault(c_id, []).append(p)

    for alias_id, norm_target in EXTRA_ID_ALIASES.items():
        target_canonical = norm_to_canonical_id.get(norm_target)
        if target_canonical and alias_id.lower() not in seen_channels:
            seen_channels.add(alias_id.lower())
            alias_ch = ET.Element("channel", attrib={"id": alias_id})
            ET.SubElement(alias_ch, "display-name").text = alias_id
            root.append(alias_ch)
            for src_p in progs_by_channel.get(target_canonical.lower(), []):
                root.append(clone_programme_for_channel(src_p, alias_id))

    # 3. CANALI SPECIALI, LOCALI E SKY PRIMAFILA (Vetrina + Da 1 a 18 + 4K)
    channels_data = {
        "man-ga.it": {
            "name": "Man-Ga",
            "shows": [
                ("Lady Georgie - Anime Classic", "Le avventure, i drammi e i romanzi nella Londra del XIX secolo con Georgie."),
                ("Capitan Harlock - Spazio Pirata", "Le epiche battaglie dell'Arcadia contro le Mazoniane per la salvezza della Terra."),
                ("Gotrinitron / Robot Storici", "I grandi classici dei robottoni giapponesi che hanno fatto la storia dell'animazione."),
                ("Anime Night - Selezione Cult", "Gli episodi più amati e le pietre miliari della golden age degli anime giapponesi."),
            ],
        },
        "TopCalcio24.it": {
            "name": "Top Calcio 24 Hd",
            "shows": [
                ("Apericalcio", "Un piacevole momento per gli appassionati di calcio di ogni età ed esperienza."),
                ("Azzurro Italia TG", "Servizi, approfondimenti, interviste e ultime notizie sul mondo del calciomercato italiano."),
                ("Alta quota", "Interviste, novità, servizi e tutte le ultime notizie relative al mondo del calcio."),
                ("Diretta stadio", "Commenti, collegamenti e dibattiti in tempo reale sulla giornata calcistica."),
            ],
        },
        "Canale21.it": {
            "name": "Canale 21",
            "shows": [
                ("Tg Campania - Informazione", "Notiziario regionale in diretta con approfondimenti di cronaca e attualità."),
                ("Il Bello del Calcio", "La storica trasmissione sportiva dedicata alle squadre campane e al grande calcio."),
                ("Campania Sport", "Dibattiti, collegamenti e moviola in tempo reale sui temi del campionato."),
                ("Spazio Aperto - Rubrica", "Approfondimenti culturali, sociali e di costume del territorio."),
            ],
        },
        "AmazonPrimeVideo.it": {
            "name": "Eventi Calcio Amazon Prime",
            "is_prime": True,
        },
        "Primafila.it": {
            "name": "Vetrina Sky Primafila",
            "movie": "Vetrina Sky Primafila - Lista film in primo piano",
            "desc": "Panoramica completa delle prime visioni e dei titoli in programmazione su Sky Primafila.",
        },
        "Primafila1HD.it": {
            "name": "PRIMAFILA 1",
            "movie": "BLACK PHONE 2 2025",
            "desc": "Sky Primafila Premiere 1 HD - Prima visione cinematografica.",
        },
        "Primafila2HD.it": {
            "name": "PRIMAFILA 2",
            "movie": "SUPERMAN 2025",
            "desc": "Sky Primafila Premiere 2 HD - Prima visione cinematografica.",
        },
        "Primafila3HD.it": {
            "name": "PRIMAFILA 3",
            "movie": "MISSION IMPOSSIBLE 2025",
            "desc": "Sky Primafila Premiere 3 HD - Prima visione cinematografica.",
        },
        "Primafila4HD.it": {
            "name": "PRIMAFILA 4",
            "movie": "WEAPONS 2025",
            "desc": "Sky Primafila Premiere 4 HD - Prima visione cinematografica.",
        },
        "Primafila5HD.it": {
            "name": "PRIMAFILA 5",
            "movie": "TROLL 2025",
            "desc": "Sky Primafila Premiere 5 HD - Prima visione cinematografica.",
        },
        "Primafila6.it": {
            "name": "PRIMAFILA 6",
            "movie": "E COLPA NOSTRA 2025",
            "desc": "Sky Primafila Premiere 6 HD - Prima visione cinematografica.",
        },
        "Primafila7.it": {
            "name": "PRIMAFILA 7",
            "movie": "LILO E STITCH 2025",
            "desc": "Sky Primafila Premiere 7 HD - Prima visione cinematografica.",
        },
        "Primafila8.it": {
            "name": "PRIMAFILA 8",
            "movie": "NOBODY 2 2025",
            "desc": "Sky Primafila Premiere 8 HD - Prima visione cinematografica.",
        },
        "Primafila9.it": {
            "name": "PRIMAFILA 9",
            "movie": "JURASSIC WORLD 2025",
            "desc": "Sky Primafila Premiere 9 HD - Prima visione cinematografica.",
        },
        "Primafila10.it": {
            "name": "PRIMAFILA 10",
            "movie": "THE CONJURING IL RITO 2025",
            "desc": "Sky Primafila Premiere 10 HD - Prima visione cinematografica.",
        },
        "Primafila11.it": {
            "name": "PRIMAFILA 11",
            "movie": "LILO E STITCH 2025",
            "desc": "Sky Primafila 11 - Film in programmazione continuativa.",
        },
        "Primafila12.it": {
            "name": "PRIMAFILA 12",
            "movie": "LILO E STITCH 2025",
            "desc": "Sky Primafila 12 - Film in programmazione continuativa.",
        },
        "Primafila13.it": {
            "name": "PRIMAFILA 13",
            "movie": "LILO E STITCH 2025",
            "desc": "Sky Primafila 13 - Film in programmazione continuativa.",
        },
        "Primafila14.it": {
            "name": "PRIMAFILA 14",
            "movie": "TROLL 2 2025",
            "desc": "Sky Primafila 14 - Film in programmazione continuativa.",
        },
        "Primafila15.it": {
            "name": "PRIMAFILA 15",
            "movie": "TROLL 2 2025",
            "desc": "Sky Primafila 15 - Film in programmazione continuativa.",
        },
        "Primafila16.it": {
            "name": "PRIMAFILA 16",
            "movie": "TROLL 2 2025",
            "desc": "Sky Primafila 16 - Film in programmazione continuativa.",
        },
        "Primafila17.it": {
            "name": "PRIMAFILA 17",
            "movie": "TROLL 2 2025",
            "desc": "Sky Primafila 17 - Film in programmazione continuativa.",
        },
        "Primafila18.it": {
            "name": "PRIMAFILA 18",
            "movie": "TROLL 2 2025",
            "desc": "Sky Primafila 18 - Film in programmazione continuativa.",
        },
        "Primafila-4k.it": {
            "name": "Vetrina Sky Primafila 4k",
            "movie": "Vetrina Sky Primafila - Lista film in primo piano",
            "desc": "Panoramica completa delle prime visioni e dei titoli in programmazione su Sky Primafila.",
        },
        "Primafila1-4k.it": {
            "name": "PRIMAFILA 1 4K",
            "movie": "SNAKE EYES: G.I. JOE - LE ORIGINI • THE SUICIDE SQUAD - MISSIONE SUICIDA",
            "desc": "In programmazione:\n• SNAKE EYES: G.I. JOE - LE ORIGINI\n• THE SUICIDE SQUAD - MISSIONE SUICIDA",
        },
        "Primafila2-4k.it": {
            "name": "PRIMAFILA 2 4K",
            "movie": "BLACK WIDOW • JUNGLE CRUISE",
            "desc": "In programmazione:\n• BLACK WIDOW\n• JUNGLE CRUISE",
        },
        "Primafila3-4k.it": {
            "name": "PRIMAFILA 3 4K",
            "movie": "FAST E FURIOS 9 - THE FAST SAGA",
            "desc": "Sky Primafila Premiere 3 HD - Prima visione cinematografica.",
        },
        "Primafila4-4k.it": {
            "name": "PRIMAFILA 4 4K",
            "movie": "RITORNO AL CRIMINE • MIA MOGLIE È UN FANTASMA • I CROODS 2 - UNA NUOVA ERA",
            "desc": "In programmazione:\n• RITORNO AL CRIMINE\n• MIA MOGLIE È UN FANTASMA\n• I CROODS 2 - UNA NUOVA ERA",
        },
        "Primafila5-4k.it": {
            "name": "PRIMAFILA 5 4K",
            "movie": "SPACE JAM - NEW LEGENDS • PETER RABBIT 2: UN BIRBANTE IN FUGA",
            "desc": "In programmazione:\n• SPACE JAM - NEW LEGENDS\n• PETER RABBIT 2: UN BIRBANTE IN FUGA",
        },
        "Primafila6-4k.it": {
            "name": "PRIMAFILA 6 4K",
            "movie": "L'ULTIMO MERCENARIO • JOLT",
            "desc": "In programmazione:\n• L'ULTIMO MERCENARIO\n• JOLT",
        },
        "Primafila7-4k.it": {
            "name": "PRIMAFILA 7 4K",
            "movie": "LUCA • VIVO",
            "desc": "In programmazione:\n• LUCA\n• VIVO",
        },
        "Primafila8-4k.it": {
            "name": "PRIMAFILA 8 4K",
            "movie": "LA NOTTE DEL GIUDIZIO PER SEMPRE • BLOOD RED SKY",
            "desc": "In programmazione:\n• LA NOTTE DEL GIUDIZIO PER SEMPRE\n• BLOOD RED SKY",
        },
        "Primafila9-4k.it": {
            "name": "PRIMAFILA 9 4K",
            "movie": "COME TI AMMAZZO IL BODYGUARD 2 • LA GUERRA DI DOMANI",
            "desc": "In programmazione:\n• COME TI AMMAZZO IL BODYGUARD 2\n• LA GUERRA DI DOMANI",
        },
    }

    for ch_id, data in channels_data.items():
        if ch_id.lower() not in seen_channels:
            seen_channels.add(ch_id.lower())
            ch_elem = ET.SubElement(root, "channel", attrib={"id": ch_id})
            display_name = ET.SubElement(ch_elem, "display-name", attrib={"lang": "it"})
            display_name.text = data["name"]

        if "shows" in data:
            mapped_id = norm_to_canonical_id.get(normalize_name(data["name"]), ch_id).lower()
            has_external = (
                ch_id.lower() in external_prog_channels
                or mapped_id in external_prog_channels
                or normalize_name(ch_id) in external_prog_channels
                or normalize_name(data["name"]) in external_prog_channels
            )
            if not has_external:
                for day in range(-1, 4):
                    for i, (title, desc) in enumerate(data["shows"]):
                        start_time = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
                            days=day, hours=i * 6
                        )
                        stop_time = start_time + timedelta(hours=6)
                        if stop_time > now:
                            add_programme(root, ch_id, start_time, stop_time, title, desc)

        if "movie" in data:
            for day in range(-1, 5):
                base_date = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day)
                slots = [
                    ("00:00", "06:00", data["movie"], data["desc"]),
                    ("06:00", "12:00", data["movie"], data["desc"]),
                    ("12:00", "18:00", data["movie"], data["desc"]),
                    ("18:00", "23:59", data["movie"], data["desc"]),
                ]
                for start_h, stop_h, title, desc in slots:
                    start_dt = datetime.strptime(f"{base_date.strftime('%Y-%m-%d')} {start_h}", "%Y-%m-%d %H:%M")
                    stop_dt = (
                        datetime.strptime(f"{base_date.strftime('%Y-%m-%d')} {stop_h}", "%Y-%m-%d %H:%M")
                        if stop_h != "23:59"
                        else base_date.replace(hour=23, minute=59, second=59)
                    )
                    if stop_dt >= now:
                        add_programme(root, ch_id, start_dt, stop_dt, title, desc)

        if data.get("is_prime"):
            prime_matches = [
                {"date": "2026-11-25", "time": "19:30", "title": "UEFA Champions League: PSG vs Roma", "desc": "Diretta esclusiva in streaming su Amazon Prime Video."},
                {"date": "2026-12-09", "time": "19:30", "title": "UEFA Champions League: Borussia Dortmund vs Inter", "desc": "Diretta esclusiva in streaming su Amazon Prime Video."}
            ]

            default_daily_blocks = [
                (
                    "00:00",
                    "06:30",
                    "Amazon Prime Video - Notte On Demand",
                    "Selezione continua di film, serie TV originali e contenuti on demand disponibili in streaming.",
                ),
                (
                    "06:30",
                    "12:30",
                    "Amazon Prime Video - Mattina Serie e Cinema",
                    "Catalogo mattutino con produzioni Amazon Original, commedie, drammatici e titoli per tutta la famiglia.",
                ),
                (
                    "12:30",
                    "17:30",
                    "Amazon Prime Video - Pomeriggio Cinema e Show",
                    "Film d'azione, avventura, documentari e programmi d'intrattenimento in streaming.",
                ),
                (
                    "17:30",
                    "20:30",
                    "Amazon Prime Video - Accesso Serale",
                    "Anticipazioni della serata, serie TV in evidenza e approfondimenti sui contenuti in catalogo.",
                ),
                (
                    "20:30",
                    "23:59",
                    "Amazon Prime Video - Prima Serata Prime",
                    "Grandi titoli cinematografici, serie evento e dirette esclusive in prima serata su Prime Video.",
                ),
            ]

            matches_by_date = {}
            for match in prime_matches:
                m_start = datetime.strptime(f"{match['date']} {match['time']}", "%Y-%m-%d %H:%M")
                m_stop = m_start + timedelta(
                    hours=match.get("duration_hours", 2),
                    minutes=match.get("duration_minutes", 30),
                )
                matches_by_date.setdefault(match["date"], []).append(
                    (m_start, m_stop, match["title"], match["desc"])
                )

            for day in range(-1, 32):
                base_date = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day)
                date_str = base_date.strftime("%Y-%m-%d")
                day_start = base_date.replace(hour=0, minute=0, second=0, microsecond=0)
                day_end = base_date.replace(hour=23, minute=59, second=59, microsecond=0)

                if date_str in matches_by_date:
                    day_events = sorted(matches_by_date[date_str], key=lambda item: item[0])
                    cursor = day_start

                    for m_start, m_stop, m_title, m_desc in day_events:
                        m_start_clamped = max(day_start, min(m_start, day_end))
                        m_stop_clamped = max(m_start_clamped, min(m_stop, day_end))

                        if m_start_clamped > cursor:
                            pre_end = min(
                                m_start_clamped,
                                base_date.replace(hour=18, minute=0, second=0, microsecond=0),
                            )
                            if pre_end > cursor and pre_end > now:
                                add_programme(
                                    root,
                                    ch_id,
                                    cursor,
                                    pre_end,
                                    "Amazon Prime Video - Programmazione Diurna e Cinema",
                                    "Film, serie originali Amazon e contenuti on demand in attesa dell'evento live.",
                                )
                                cursor = pre_end
                            elif pre_end > cursor:
                                cursor = pre_end

                            if m_start_clamped > cursor and m_start_clamped > now:
                                add_programme(
                                    root,
                                    ch_id,
                                    cursor,
                                    m_start_clamped,
                                    "Amazon Prime Video - Avvicinamento al Match",
                                    "Collegamenti, statistiche, formazioni e presentazione dell'incontro in diretta.",
                                )
                            cursor = m_start_clamped

                        if m_stop_clamped > m_start_clamped and m_stop_clamped >= now:
                            add_programme(
                                root,
                                ch_id,
                                m_start_clamped,
                                m_stop_clamped,
                                m_title,
                                m_desc,
                            )
                        cursor = max(cursor, m_stop_clamped)

                    if day_end > cursor and day_end > now:
                        post_end = min(
                            day_end,
                            cursor + timedelta(hours=1, minutes=30),
                        )
                        if post_end > cursor and post_end > now:
                            add_programme(
                                root,
                                ch_id,
                                cursor,
                                post_end,
                                "Amazon Prime Video - Post Partita e Highlights",
                                "Analisi finale, moviola, pagelle e sintesi delle azioni principali del match.",
                            )
                            cursor = post_end

                        if day_end > cursor and day_end > now:
                            add_programme(
                                root,
                                ch_id,
                                cursor,
                                day_end,
                                "Amazon Prime Video - Seconda Serata e Catalogo",
                                "Film, serie TV e produzioni originali disponibili in streaming fino a fine giornata.",
                            )
                else:
                    for start_h, stop_h, title, desc in default_daily_blocks:
                        start_dt = datetime.strptime(f"{date_str} {start_h}", "%Y-%m-%d %H:%M")
                        stop_dt = (
                            datetime.strptime(f"{date_str} {stop_h}", "%Y-%m-%d %H:%M")
                            if stop_h != "23:59"
                            else day_end
                        )
                        if stop_dt >= now:
                            add_programme(root, ch_id, start_dt, stop_dt, title, desc)

    out_dir = os.path.dirname(output_file)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    tree = ET.ElementTree(root)
    tree.write(output_file, encoding="utf-8", xml_declaration=True)
    print(f"File {output_file} generato con successo!")


if __name__ == "__main__":
    generate_epg()
