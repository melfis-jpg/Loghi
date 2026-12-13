import os
import re
import gzip
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

SKY_UK_SOURCE = "https://www.open-epg.com/files/unitedkingdom.xml.gz"
PRIMARY_IT_SOURCE = "https://iptv-epg.org/files/epg-it.xml.gz"

SECONDARY_EPG_SOURCES = [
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

KEEP_DAYS_BACK = 0
KEEP_DAYS_FORWARD = 1
MAX_PROGS_PER_CHANNEL = 15
MAX_SKY_UK_PROGS = 60
MAX_FILE_SIZE_MB = 25.0

SKY_UK_ID = "SkySportsFootball.uk"
SKY_UK_ICON = "https://images.open-epg.com/x469.png"


def normalize_name(text):
    if not text:
        return ""
    text = str(text).lower().strip()
    text = re.sub(r"\.(it|uk|ch|de|fr|es|us|be)$", "", text)
    text = re.sub(r"\b(hd|fhd|uhd|4k|sd|plus|\+|it|ita)\b", "", text)
    text = re.sub(r"[^a-z0-9]+", "", text)
    return text


def parse_xmltv_date(date_str):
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
    start_dt = parse_xmltv_date(programme.get("start"))
    stop_dt = parse_xmltv_date(programme.get("stop"))
    if start_dt is None and stop_dt is None:
        return True
    effective_stop = stop_dt or start_dt
    effective_start = start_dt or stop_dt
    return effective_stop >= min_dt and effective_start <= max_dt


def download_and_parse_xml(url, timeout=15):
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


def add_programme(root, ch_id, start_dt, stop_dt, title, desc):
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


def clone_programme(programme, target_ch_id):
    prog_attrib = {
        k: v for k, v in programme.attrib.items() if k != "channel" and v is not None
    }
    prog_attrib["channel"] = target_ch_id
    prog_copy = ET.Element("programme", attrib=prog_attrib)

    for child in programme:
        if not isinstance(child.tag, str) or not child.tag.strip():
            continue
        c_attrib = {k: v for k, v in child.attrib.items() if isinstance(k, str) and v is not None}
        child_copy = ET.SubElement(prog_copy, child.tag.strip(), attrib=c_attrib)
        child_copy.text = child.text
        for sub in child:
            if not isinstance(sub.tag, str) or not sub.tag.strip():
                continue
            s_attrib = {k: v for k, v in sub.attrib.items() if isinstance(k, str) and v is not None}
            sub_copy = ET.SubElement(child_copy, sub.tag.strip(), attrib=s_attrib)
            sub_copy.text = sub.text

    return prog_copy


def append_prime_schedule(root, ch_id, now):
    prime_matches = [
        {"date": "2026-11-25", "time": "19:30", "title": "UEFA Champions League: PSG vs Roma", "desc": "Diretta esclusiva in streaming su Amazon Prime Video."},
        {"date": "2026-12-09", "time": "19:30", "title": "UEFA Champions League: Borussia Dortmund vs Inter", "desc": "Diretta esclusiva in streaming su Amazon Prime Video."},
    ]

    matches_by_date = {}
    for match in prime_matches:
        match_start = datetime.strptime(f"{match['date']} {match['time']}", "%Y-%m-%d %H:%M")
        match_stop = match_start + timedelta(hours=2, minutes=30)
        if match_stop >= now:
            matches_by_date[match["date"]] = (match_start, match_stop, match["title"], match["desc"])

    for day in range(-1, 5):
        base_date = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day)
        date_str = base_date.strftime("%Y-%m-%d")

        if date_str in matches_by_date:
            m_start, m_stop, m_title, m_desc = matches_by_date[date_str]
            day_start = base_date.replace(hour=0, minute=0, second=0)
            day_end = base_date.replace(hour=23, minute=59, second=59)
            morning_end = base_date.replace(hour=14, minute=0, second=0)

            if m_start > morning_end:
                if morning_end > now:
                    add_programme(root, ch_id, day_start, morning_end, "Amazon Prime Video - Serie e Cinema", "Panoramica delle produzioni originali e cataloghi in streaming.")
                if m_start > now:
                    add_programme(root, ch_id, max(morning_end, day_start), m_start, "Amazon Prime Video - Intrattenimento", "Show, film e programmi in onda sulla piattaforma.")
            elif m_start > day_start and m_start > now:
                add_programme(root, ch_id, day_start, m_start, "Amazon Prime Video - Programmazione Prime", "Film, serie TV ed eventi in streaming esclusivo.")

            if m_stop >= now:
                add_programme(root, ch_id, m_start, m_stop, m_title, m_desc)

            if day_end > m_stop and day_end > now:
                add_programme(root, ch_id, m_stop, day_end, "Amazon Prime Video - Serata Prime", "Cinema in prima serata e grandi eventi sportivi in esclusiva.")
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
                if stop_dt >= now:
                    add_programme(root, ch_id, start_dt, stop_dt, title, desc)


def ingest_source(
    source,
    root,
    seen_channels,
    norm_to_canonical_id,
    source_id_to_canonical,
    per_channel_kept,
    sky_uk_progs,
    other_progs,
    min_dt,
    max_dt,
    allow_sky_uk=False,
):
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

        if raw_ch_id.lower() == SKY_UK_ID.lower():
            if not allow_sky_uk:
                continue
            canonical_id = SKY_UK_ID
            source_id_to_canonical[raw_ch_id.lower()] = SKY_UK_ID
            if canonical_id.lower() not in seen_channels:
                seen_channels.add(canonical_id.lower())
                ch_copy = ET.SubElement(root, "channel", attrib={"id": canonical_id})
                dn_elem = ET.SubElement(ch_copy, "display-name")
                dn_elem.text = display_names[0] if display_names else "Sky Sports Football.uk"
                icon_elem = channel.find("icon")
                icon_src = (icon_elem.get("src") if icon_elem is not None else "") or SKY_UK_ICON
                ET.SubElement(ch_copy, "icon", attrib={"src": icon_src})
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

        if canonical_id.lower() not in seen_channels:
            seen_channels.add(canonical_id.lower())
            ch_copy = ET.SubElement(root, "channel", attrib={"id": canonical_id})
            if display_names:
                for dn_text in display_names[:2]:
                    dn_elem = ET.SubElement(ch_copy, "display-name")
                    dn_elem.text = dn_text
            else:
                dn_elem = ET.SubElement(ch_copy, "display-name")
                dn_elem.text = canonical_id

    for programme in source.findall("programme"):
        if not is_programme_in_window(programme, min_dt, max_dt):
            continue
        raw_ref = (programme.get("channel") or "").strip()
        if not raw_ref:
            continue

        if raw_ref.lower() == SKY_UK_ID.lower():
            if allow_sky_uk and len(sky_uk_progs) < MAX_SKY_UK_PROGS:
                sky_uk_progs.append(clone_programme(programme, SKY_UK_ID))
            continue

        canonical_ref = source_id_to_canonical.get(
            raw_ref.lower(),
            norm_to_canonical_id.get(normalize_name(raw_ref), raw_ref),
        )
        c_key = canonical_ref.lower()
        kept = per_channel_kept.get(c_key, 0)
        if kept >= MAX_PROGS_PER_CHANNEL:
            continue
        per_channel_kept[c_key] = kept + 1
        other_progs.append(clone_programme(programme, canonical_ref))


def generate_epg():
    root = ET.Element("tv", attrib={"generator-info-name": "Ultimate-Hybrid-EPG"})
    now = datetime.now()
    min_dt = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=KEEP_DAYS_BACK)
    max_dt = now.replace(hour=23, minute=59, second=59, microsecond=0) + timedelta(days=KEEP_DAYS_FORWARD + 1)

    seen_channels = set()
    norm_to_canonical_id = {}
    source_id_to_canonical = {}
    per_channel_kept = {}
    sky_uk_progs = []
    other_progs = []

    # 1) Lista bianca esclusiva per SkySportsFootball.uk dal feed UK
    uk_source = download_and_parse_xml(SKY_UK_SOURCE)
    if uk_source is not None:
        try:
            ingest_source(
                uk_source,
                root,
                seen_channels,
                norm_to_canonical_id,
                source_id_to_canonical,
                per_channel_kept,
                sky_uk_progs,
                other_progs,
                min_dt,
                max_dt,
                allow_sky_uk=True,
            )
        except Exception as e:
            print(f"Errore filtraggio sorgente UK {SKY_UK_SOURCE}: {e}")

    # 2) Fonte principale IT completa
    primary_it = download_and_parse_xml(PRIMARY_IT_SOURCE)
    if primary_it is not None:
        try:
            ingest_source(
                primary_it,
                root,
                seen_channels,
                norm_to_canonical_id,
                source_id_to_canonical,
                per_channel_kept,
                sky_uk_progs,
                other_progs,
                min_dt,
                max_dt,
                allow_sky_uk=False,
            )
        except Exception as e:
            print(f"Errore filtraggio sorgente IT principale {PRIMARY_IT_SOURCE}: {e}")

    # 3) Rimanenze dalle altre fonti secondarie
    for url in SECONDARY_EPG_SOURCES:
        source = download_and_parse_xml(url)
        if source is None:
            continue
        try:
            ingest_source(
                source,
                root,
                seen_channels,
                norm_to_canonical_id,
                source_id_to_canonical,
                per_channel_kept,
                sky_uk_progs,
                other_progs,
                min_dt,
                max_dt,
                allow_sky_uk=False,
            )
        except Exception as e:
            print(f"Errore filtraggio sorgente secondaria {url}: {e}")

    print(f"Programmi raccolti per {SKY_UK_ID}: {len(sky_uk_progs)}")

    # 4) Canali fissi e fallback dedicati
    channels_data = {
        "Bernard.it": {
            "name": "Bernard",
            "shows": [
                ("Bernard - Episodi Classici", "Le avventure comiche dell'orso polare più sbadato della TV."),
                ("Bernard - Sport & Avventura", "Gaffe e situazioni esilaranti con Bernard e i suoi amici."),
                ("Bernard - Vacanze & Imprevisti", "Viaggi e imprevisti sempre fuori controllo per l'orso Bernard."),
                ("Bernard - Maratona Animazione", "Selezione di episodi d'animazione per tutta la famiglia."),
            ],
        },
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
        "PrimeVideo.it": {
            "name": "Eventi Calcio Amazon Prime",
            "is_prime": True,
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
        "Primafila1HD.it": {"name": "PRIMAFILA 1", "movie": "BLACK PHONE 2 2025", "desc": "Sky Primafila Premiere 1 HD - Prima visione cinematografica."},
        "Primafila2HD.it": {"name": "PRIMAFILA 2", "movie": "SUPERMAN 2025", "desc": "Sky Primafila Premiere 2 HD - Prima visione cinematografica."},
        "Primafila3HD.it": {"name": "PRIMAFILA 3", "movie": "MISSION IMPOSSIBLE 2025", "desc": "Sky Primafila Premiere 3 HD - Prima visione cinematografica."},
        "Primafila4HD.it": {"name": "PRIMAFILA 4", "movie": "WEAPONS 2025", "desc": "Sky Primafila Premiere 4 HD - Prima visione cinematografica."},
        "Primafila5HD.it": {"name": "PRIMAFILA 5", "movie": "TROLL 2025", "desc": "Sky Primafila Premiere 5 HD - Prima visione cinematografica."},
        "Primafila6.it": {"name": "PRIMAFILA 6", "movie": "E COLPA NOSTRA 2025", "desc": "Sky Primafila Premiere 6 HD - Prima visione cinematografica."},
        "Primafila7.it": {"name": "PRIMAFILA 7", "movie": "LILO E STITCH 2025", "desc": "Sky Primafila Premiere 7 HD - Prima visione cinematografica."},
        "Primafila8.it": {"name": "PRIMAFILA 8", "movie": "NOBODY 2 2025", "desc": "Sky Primafila Premiere 8 HD - Prima visione cinematografica."},
        "Primafila9.it": {"name": "PRIMAFILA 9", "movie": "JURASSIC WORLD 2025", "desc": "Sky Primafila Premiere 9 HD - Prima visione cinematografica."},
        "Primafila10.it": {"name": "PRIMAFILA 10", "movie": "THE CONJURING IL RITO 2025", "desc": "Sky Primafila Premiere 10 HD - Prima visione cinematografica."},
        "Primafila11.it": {"name": "PRIMAFILA 11", "movie": "LILO E STITCH 2025", "desc": "Sky Primafila 11 - Film in programmazione continuativa."},
        "Primafila12.it": {"name": "PRIMAFILA 12", "movie": "LILO E STITCH 2025", "desc": "Sky Primafila 12 - Film in programmazione continuativa."},
        "Primafila13.it": {"name": "PRIMAFILA 13", "movie": "LILO E STITCH 2025", "desc": "Sky Primafila 13 - Film in programmazione continuativa."},
        "Primafila14.it": {"name": "PRIMAFILA 14", "movie": "TROLL 2 2025", "desc": "Sky Primafila 14 - Film in programmazione continuativa."},
        "Primafila15.it": {"name": "PRIMAFILA 15", "movie": "TROLL 2 2025", "desc": "Sky Primafila 15 - Film in programmazione continuativa."},
        "Primafila16.it": {"name": "PRIMAFILA 16", "movie": "TROLL 2 2025", "desc": "Sky Primafila 16 - Film in programmazione continuativa."},
        "Primafila17.it": {"name": "PRIMAFILA 17", "movie": "TROLL 2 2025", "desc": "Sky Primafila 17 - Film in programmazione continuativa."},
        "Primafila18.it": {"name": "PRIMAFILA 18", "movie": "TROLL 2 2025", "desc": "Sky Primafila 18 - Film in programmazione continuativa."},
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
            for day in range(-1, 3):
                for i, (title, desc) in enumerate(data["shows"]):
                    start_time = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
                        days=day, hours=i * 6
                    )
                    stop_time = start_time + timedelta(hours=6)
                    if stop_time > now:
                        add_programme(root, ch_id, start_time, stop_time, title, desc)

        if "movie" in data:
            for day in range(-1, 3):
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
            append_prime_schedule(root, ch_id, now)

    for p in sky_uk_progs:
        root.append(p)
    for p in other_progs:
        root.append(p)

    max_bytes = int(MAX_FILE_SIZE_MB * 1024 * 1024)
    batch_size = 200
    while len(ET.tostring(root, encoding="utf-8")) > max_bytes:
        all_progs = root.findall("programme")
        if len(all_progs) <= 100:
            break
        removed_in_batch = 0
        for idx in range(len(all_progs) - 1, -1, -1):
            cand = all_progs[idx]
            if (cand.get("channel") or "").strip().lower() != SKY_UK_ID.lower():
                root.remove(cand)
                removed_in_batch += 1
                if removed_in_batch >= batch_size:
                    break
        if removed_in_batch == 0:
            break

    tree = ET.ElementTree(root)
    tree.write("epg.xml", encoding="utf-8", xml_declaration=True)
    size_mb = os.path.getsize("epg.xml") / (1024 * 1024)
    print(f"File epg.xml generato con successo! Dimensione: {size_mb:.2f} MB")


if __name__ == "__main__":
    generate_epg()
