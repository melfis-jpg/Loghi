import os
import gzip
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

INCLUDE_SKY_UK = True
SKY_UK_SOURCE = "https://www.open-epg.com/files/unitedkingdom.xml.gz"
SKY_UK_ID = "SkySportsFootball.uk"
SKY_UK_ICON = "https://images.open-epg.com/x469.png"
MAX_SKY_UK_PROGS = 60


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
    prog_attrib = {k: v for k, v in programme.attrib.items() if k != "channel" and v is not None}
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


def fetch_sky_uk(root, now):
    try:
        req = urllib.request.Request(SKY_UK_SOURCE, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
        xml_text = gzip.decompress(raw).decode("utf-8", errors="ignore") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8", errors="ignore")
        src = ET.fromstring(xml_text.lstrip("\ufeff").strip())

        ch_elem = ET.SubElement(root, "channel", attrib={"id": SKY_UK_ID})
        dn_text = "Sky Sports Football.uk"
        icon_src = SKY_UK_ICON
        for ch in src.findall("channel"):
            if (ch.get("id") or "").strip().lower() == SKY_UK_ID.lower():
                dn = ch.find("display-name")
                if dn is not None and (dn.text or "").strip():
                    dn_text = dn.text.strip()
                ic = ch.find("icon")
                if ic is not None and (ic.get("src") or "").strip():
                    icon_src = ic.get("src").strip()
                break
        ET.SubElement(ch_elem, "display-name").text = dn_text
        ET.SubElement(ch_elem, "icon", attrib={"src": icon_src})

        kept = 0
        for prog in src.findall("programme"):
            if (prog.get("channel") or "").strip().lower() == SKY_UK_ID.lower():
                root.append(clone_programme(prog, SKY_UK_ID))
                kept += 1
                if kept >= MAX_SKY_UK_PROGS:
                    break
        print(f"Sky UK programmi aggiunti: {kept}")
    except Exception as e:
        print(f"Avviso Sky UK: {e}")


def generate_fixed_epg():
    root = ET.Element("tv", attrib={"generator-info-name": "Fixed-Channels-EPG"})
    now = datetime.now()

    if INCLUDE_SKY_UK:
        fetch_sky_uk(root, now)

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
        "PrimeVideo.it": {"name": "Eventi Calcio Amazon Prime", "is_prime": True},
        "AmazonPrimeVideo.it": {"name": "Eventi Calcio Amazon Prime", "is_prime": True},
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
        ch_elem = ET.SubElement(root, "channel", attrib={"id": ch_id})
        ET.SubElement(ch_elem, "display-name", attrib={"lang": "it"}).text = data["name"]

        if "shows" in data:
            for day in range(-1, 3):
                for i, (title, desc) in enumerate(data["shows"]):
                    start_time = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day, hours=i * 6)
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

    tree = ET.ElementTree(root)
    tree.write("epg.xml", encoding="utf-8", xml_declaration=True)
    print(f"File epg.xml generato ({os.path.getsize('epg.xml') / 1024:.1f} KB)")


if __name__ == "__main__":
    generate_fixed_epg()
