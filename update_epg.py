import os
import re
import gzip
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
from datetime import datetime, timedelta

# Lista unificata delle sorgenti EPG attive (rimossa italy8.xml.gz per 404 Not Found)
EPG_SOURCES = [
    "https://www.open-epg.com/files/unitedkingdom.xml.gz",
    "https://iptv-epg.org/files/epg-it.xml.gz",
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

# Alias mirati per garantire l'aggancio ai canali fissi richiesti
TARGET_CHANNEL_ALIASES = {
    "SkySportFootball.uk": ["skysportsfootball", "skysportfootball", "skyfootballuk"],
    "man-ga.it": ["manga"],
    "TopCalcio24.it": ["topcalcio24", "topcalcio24hd"],
    "Canale21.it": ["canale21"],
    "AmazonPrimeVideo.it": ["amazonprimevideo", "primevideo"],
}

# Parametri per contenere la dimensione di epg.xml ben sotto i 100 MB
KEEP_DAYS_BACK = 0
KEEP_DAYS_FORWARD = 2
MAX_PROGS_PER_CHANNEL = 35
MAX_FILE_SIZE_MB = 95.0


def normalize_name(text):
    """Normalizza un nome o ID canale (gestendo formati tipo Canale.5.it e Canale5.it)."""
    if not text:
        return ""
    text = str(text).lower().strip()
    text = re.sub(r"\.(it|uk|ch|de|fr|es|us)$", "", text)
    text = re.sub(r"[\._\-]+", " ", text)
    text = re.sub(r"\b(hd|fhd|uhd|4k|sd|plus|it|ita)\b", "", text)
    text = re.sub(r"[^a-z0-9]+", "", text)
    return text


def parse_xmltv_date(date_str):
    """Converte una data XMLTV (es. '20261211213000 +0100') in datetime naive."""
    if not date_str:
        return None
    m = re.match(r"^(\d{14})", str(date_str).strip())
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    except ValueError:
        return None


def is_programme_in_window(programme, min_dt, max_dt):
    """Restituisce True se il programma cade nella finestra utile."""
    start_dt = parse_xmltv_date(programme.get("start"))
    stop_dt = parse_xmltv_date(programme.get("stop"))
    if start_dt is None and stop_dt is None:
        return True
    effective_stop = stop_dt or start_dt
    effective_start = start_dt or stop_dt
    return effective_stop >= min_dt and effective_start <= max_dt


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
            raise ValueError("Risposta non XML")

        return ET.fromstring(xml_text)
    except Exception as e:
        print(f"Avviso download/parsing {url}: {e}")
        return None


def xml_esc(val):
    """Escape sicuro per testo e attributi XML."""
    if val is None:
        return ""
    return escape(str(val), {"\"": "&quot;", "'": "&apos;"})


def programme_to_xml(programme, target_ch_id):
    """Serializza in stringa un tag <programme> assegnandolo a target_ch_id."""
    attrs = [f'channel="{xml_esc(target_ch_id)}"']
    for k, v in programme.attrib.items():
        if k != "channel" and v is not None:
            attrs.append(f'{xml_esc(k)}="{xml_esc(v)}"')

    parts = [f'<programme {" ".join(attrs)}>']
    for child in programme:
        if not isinstance(child.tag, str) or not child.tag.strip():
            continue
        c_tag = child.tag.strip()
        c_attrs = "".join(
            f' {xml_esc(k)}="{xml_esc(v)}"'
            for k, v in child.attrib.items()
            if isinstance(k, str) and v is not None
        )
        c_text = xml_esc(child.text) if child.text else ""
        if len(child) == 0:
            parts.append(f"<{xml_esc(c_tag)}{c_attrs}>{c_text}</{xml_esc(c_tag)}>")
        else:
            inner = [f"<{xml_esc(c_tag)}{c_attrs}>{c_text}"]
            for sub in child:
                if not isinstance(sub.tag, str) or not sub.tag.strip():
                    continue
                s_tag = sub.tag.strip()
                s_attrs = "".join(
                    f' {xml_esc(k)}="{xml_esc(v)}"'
                    for k, v in sub.attrib.items()
                    if isinstance(k, str) and v is not None
                )
                s_text = xml_esc(sub.text) if sub.text else ""
                inner.append(f"<{xml_esc(s_tag)}{s_attrs}>{s_text}</{xml_esc(s_tag)}>")
            inner.append(f"</{xml_esc(c_tag)}>")
            parts.append("".join(inner))
    parts.append("</programme>\n")
    return "".join(parts)


def make_fixed_programme_xml(ch_id, start_dt, stop_dt, title, desc):
    """Crea la stringa XML di un programma fisso."""
    s_str = start_dt.strftime("%Y%m%d%H%M%S +0100")
    e_str = stop_dt.strftime("%Y%m%d%H%M%S +0100")
    return (
        f'<programme start="{xml_esc(s_str)}" stop="{xml_esc(e_str)}" channel="{xml_esc(ch_id)}">'
        f'<title lang="it">{xml_esc(title)}</title>'
        f'<desc lang="it">{xml_esc(desc)}</desc>'
        f"</programme>\n"
    )


def generate_epg():
    now = datetime.now()
    min_dt = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=KEEP_DAYS_BACK)
    max_dt = now.replace(hour=23, minute=59, second=59, microsecond=0) + timedelta(days=KEEP_DAYS_FORWARD)

    seen_channels = set()
    channels_with_progs = set()
    norm_to_canonical_id = {}
    source_id_to_canonical = {}
    external_prog_counts = {}
    per_channel_kept = {}
    channel_xml_map = {}
    prog_xml_list = []

    # 1 e 2. Caricamento automatico di canali e programmi nella finestra utile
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

                for dn in display_names:
                    dn_norm = normalize_name(dn)
                    if dn_norm and dn_norm not in norm_to_canonical_id:
                        norm_to_canonical_id[dn_norm] = canonical_id

                c_key = canonical_id.lower()
                if c_key not in seen_channels:
                    seen_channels.add(c_key)
                    dn_text = display_names[0] if display_names else canonical_id
                    channel_xml_map[c_key] = (
                        f'<channel id="{xml_esc(canonical_id)}">'
                        f"<display-name>{xml_esc(dn_text)}</display-name>"
                        f"</channel>\n"
                    )

            for programme in source.findall("programme"):
                if not is_programme_in_window(programme, min_dt, max_dt):
                    continue
                raw_ref = (programme.get("channel") or "").strip()
                if not raw_ref:
                    continue
                canonical_ref = source_id_to_canonical.get(
                    raw_ref.lower(),
                    norm_to_canonical_id.get(normalize_name(raw_ref), raw_ref),
                )
                norm_ref = normalize_name(canonical_ref)
                norm_raw = normalize_name(raw_ref)

                for key in (canonical_ref.lower(), raw_ref.lower(), norm_ref, norm_raw):
                    if key:
                        external_prog_counts[key] = external_prog_counts.get(key, 0) + 1

                c_ref_key = canonical_ref.lower()
                kept = per_channel_kept.get(c_ref_key, 0)
                if kept >= MAX_PROGS_PER_CHANNEL:
                    continue
                per_channel_kept[c_ref_key] = kept + 1
                channels_with_progs.add(c_ref_key)
                prog_xml_list.append(programme_to_xml(programme, canonical_ref))
        except Exception as e:
            print(f"Errore filtraggio sorgente {url}: {e}")

    # Riassocia eventuali programmi trovati nelle guide esterne verso gli ID fissi target (es. SkySportFootball.uk)
    for target_id, alias_norms in TARGET_CHANNEL_ALIASES.items():
        if target_id != "SkySportFootball.uk":
            continue
        alias_set = set(alias_norms) | {normalize_name(target_id)}
        matched_count = 0
        for p_xml in list(prog_xml_list):
            m_ch = re.search(r'channel="([^"]+)"', p_xml)
            if not m_ch:
                continue
            p_ch = m_ch.group(1)
            if p_ch.lower() == target_id.lower():
                continue
            p_norm = normalize_name(p_ch)
            is_match = (
                p_norm in alias_set
                or any(a in p_norm for a in alias_set if len(a) >= 6)
                or ("skysport" in p_norm and "football" in p_norm)
            )
            if is_match:
                prog_xml_list.append(re.sub(r'channel="[^"]+"', f'channel="{xml_esc(target_id)}"', p_xml, count=1))
                matched_count += 1
                if matched_count >= MAX_PROGS_PER_CHANNEL:
                    break

        if matched_count > 0:
            t_key = target_id.lower()
            if t_key not in seen_channels:
                seen_channels.add(t_key)
                channel_xml_map[t_key] = (
                    f'<channel id="{xml_esc(target_id)}">'
                    f"<display-name>{xml_esc(target_id)}</display-name>"
                    f"</channel>\n"
                )
            channels_with_progs.add(t_key)
            for k in (t_key, normalize_name(target_id)):
                if k:
                    external_prog_counts[k] = external_prog_counts.get(k, 0) + matched_count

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

    fixed_prog_xml = []

    for ch_id, data in channels_data.items():
        c_key = ch_id.lower()
        if c_key not in seen_channels:
            seen_channels.add(c_key)
            channel_xml_map[c_key] = (
                f'<channel id="{xml_esc(ch_id)}">'
                f'<display-name lang="it">{xml_esc(data["name"])}</display-name>'
                f"</channel>\n"
            )
        channels_with_progs.add(c_key)

        if "shows" in data:
            mapped_id = norm_to_canonical_id.get(normalize_name(data["name"]), ch_id).lower()
            ext_count = max(
                external_prog_counts.get(c_key, 0),
                external_prog_counts.get(mapped_id, 0),
                external_prog_counts.get(normalize_name(ch_id), 0),
                external_prog_counts.get(normalize_name(data["name"]), 0),
            )
            if ext_count < 4:
                for day in range(0, 3):
                    for i, (title, desc) in enumerate(data["shows"]):
                        start_time = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
                            days=day, hours=i * 6
                        )
                        stop_time = start_time + timedelta(hours=6)
                        fixed_prog_xml.append(make_fixed_programme_xml(ch_id, start_time, stop_time, title, desc))

        if "movie" in data:
            for day in range(0, 3):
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
                    fixed_prog_xml.append(make_fixed_programme_xml(ch_id, start_dt, stop_dt, title, desc))

        if data.get("is_prime"):
            prime_matches = [
                {"date": "2026-11-25", "time": "19:30", "title": "UEFA Champions League: PSG vs Roma", "desc": "Diretta esclusiva in streaming su Amazon Prime Video."},
                {"date": "2026-12-09", "time": "19:30", "title": "UEFA Champions League: Borussia Dortmund vs Inter", "desc": "Diretta esclusiva in streaming su Amazon Prime Video."},
            ]

            matches_by_date = {}
            for match in prime_matches:
                match_start = datetime.strptime(f"{match['date']} {match['time']}", "%Y-%m-%d %H:%M")
                match_stop = match_start + timedelta(hours=2, minutes=30)
                matches_by_date[match["date"]] = (match_start, match_stop, match["title"], match["desc"])

            for day in range(0, 5):
                base_date = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day)
                date_str = base_date.strftime("%Y-%m-%d")

                if date_str in matches_by_date:
                    m_start, m_stop, m_title, m_desc = matches_by_date[date_str]
                    day_start = base_date.replace(hour=0, minute=0, second=0)
                    day_end = base_date.replace(hour=23, minute=59, second=59)
                    morning_end = base_date.replace(hour=14, minute=0, second=0)

                    if m_start > morning_end:
                        fixed_prog_xml.append(make_fixed_programme_xml(ch_id, day_start, morning_end, "Amazon Prime Video - Serie e Cinema", "Panoramica delle produzioni originali e cataloghi in streaming."))
                        fixed_prog_xml.append(make_fixed_programme_xml(ch_id, morning_end, m_start, "Amazon Prime Video - Intrattenimento", "Show, film e programmi in onda sulla piattaforma."))
                    elif m_start > day_start:
                        fixed_prog_xml.append(make_fixed_programme_xml(ch_id, day_start, m_start, "Amazon Prime Video - Programmazione Prime", "Film, serie TV ed eventi in streaming esclusivo."))

                    fixed_prog_xml.append(make_fixed_programme_xml(ch_id, m_start, m_stop, m_title, m_desc))

                    if day_end > m_stop:
                        fixed_prog_xml.append(make_fixed_programme_xml(ch_id, m_stop, day_end, "Amazon Prime Video - Serata Prime", "Cinema in prima serata e grandi eventi sportivi in esclusiva."))
                else:
                    slots = [
                        ("00:00", "06:00", "Amazon Prime Video - Contenuti On Demand", "Film, serie TV ed eventi in streaming esclusivo."),
                        ("06:00", "14:00", "Amazon Prime Video - Serie e Cinema", "Panoramica delle produzioni originali e cataloghi in streaming."),
                        ("14:00", "20:00", "Amazon Prime Video - Intrattenimento", "Show, film e programmi in onda sulla piattaforma."),
                        ("20:00", "23:59", "Amazon Prime Video - Serata Prime", "Cinema in prima serata e grandi eventi sportivi in esclusiva."),
                    ]
                    for start_h, stop_h, title, desc in slots:
                        start_dt = datetime.strptime(f"{date_str} {start_h}", "%Y-%m-%d %H:%M")
                        stop_dt = (
                            datetime.strptime(f"{date_str} {stop_h}", "%Y-%m-%d %H:%M")
                            if stop_h != "23:59"
                            else base_date.replace(hour=23, minute=59, second=59)
                        )
                        fixed_prog_xml.append(make_fixed_programme_xml(ch_id, start_dt, stop_dt, title, desc))

    all_progs = prog_xml_list + fixed_prog_xml

    # Scrittura su epg.xml rispettando la soglia di sicurezza sotto i 100 MB di GitHub
    with open("epg.xml", "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n')
        f.write('<tv generator-info-name="Ultimate-Hybrid-EPG">\n')
        for c_key, ch_xml in channel_xml_map.items():
            if c_key in channels_with_progs:
                f.write(ch_xml)

        written_bytes = f.tell()
        max_bytes = int(MAX_FILE_SIZE_MB * 1024 * 1024)
        closing_tag = "</tv>\n"

        for p_xml in all_progs:
            p_bytes = len(p_xml.encode("utf-8"))
            if written_bytes + p_bytes + len(closing_tag.encode("utf-8")) > max_bytes:
                break
            f.write(p_xml)
            written_bytes += p_bytes

        f.write(closing_tag)

    size_mb = os.path.getsize("epg.xml") / (1024 * 1024)
    print(f"File epg.xml generato con successo! Dimensione: {size_mb:.2f} MB")


if __name__ == "__main__":
    generate_epg()
