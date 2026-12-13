import os
import re
import gzip
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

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

KEEP_DAYS_BACK = 0
KEEP_DAYS_FORWARD = 2
MAX_PROGS_PER_CHANNEL = 200
MAX_SKY_UK_PROGS = 120
MAX_FILE_SIZE_MB = 40.0

SKY_UK_ID = "SkySportsFootball.uk"
SKY_UK_ICON = "https://images.open-epg.com/x469.png"

# Fallback solo per Bernard (senza toccare le guide originali delle sorgenti)
EXPLICIT_FALLBACK_CHANNELS = {
    "Bernard.it": {
        "name": "Bernard",
        "shows": [
            ("Bernard - Episodi Classici", "Le comiche avventure dell'orso polare più sbadato della TV."),
            ("Bernard - Sport & Avventura", "Gaffe, sfide e situazioni esilaranti con Bernard e i suoi amici."),
            ("Bernard - Vacanze & Imprevisti", "Viaggi e imprevisti sempre fuori controllo per l'orso Bernard."),
            ("Bernard - Maratona Animazione", "Selezione di episodi d'animazione per tutta la famiglia."),
        ],
    },
}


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


def download_and_parse_xml(url, timeout=20):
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


def generate_epg():
    root = ET.Element("tv", attrib={"generator-info-name": "Ultimate-Hybrid-EPG"})
    now = datetime.now()
    min_dt = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=KEEP_DAYS_BACK)
    max_dt = now.replace(hour=23, minute=59, second=59, microsecond=0) + timedelta(days=KEEP_DAYS_FORWARD)

    seen_channels = set()
    per_channel_kept = {}
    sky_uk_progs = []
    other_progs = []

    for url in EPG_SOURCES:
        source = download_and_parse_xml(url)
        if source is None:
            continue

        try:
            for channel in source.findall("channel"):
                raw_ch_id = (channel.get("id") or "").strip()
                if not raw_ch_id:
                    continue

                if raw_ch_id.lower() not in seen_channels:
                    seen_channels.add(raw_ch_id.lower())
                    ch_copy = ET.SubElement(root, "channel", attrib={"id": raw_ch_id})
                    display_names = [
                        (dn.text or "").strip()
                        for dn in channel.findall("display-name")
                        if (dn.text or "").strip()
                    ]
                    if display_names:
                        for dn_text in display_names[:3]:
                            dn_elem = ET.SubElement(ch_copy, "display-name")
                            dn_elem.text = dn_text
                    else:
                        ET.SubElement(ch_copy, "display-name").text = raw_ch_id

                    icon_elem = channel.find("icon")
                    if icon_elem is not None and icon_elem.get("src"):
                        ET.SubElement(ch_copy, "icon", attrib={"src": icon_elem.get("src")})

            for programme in source.findall("programme"):
                if not is_programme_in_window(programme, min_dt, max_dt):
                    continue
                raw_ref = (programme.get("channel") or "").strip()
                if not raw_ref:
                    continue

                if raw_ref.lower() == SKY_UK_ID.lower():
                    if len(sky_uk_progs) < MAX_SKY_UK_PROGS:
                        sky_uk_progs.append(clone_programme(programme, SKY_UK_ID))
                    continue

                c_key = raw_ref.lower()
                kept = per_channel_kept.get(c_key, 0)
                if kept >= MAX_PROGS_PER_CHANNEL:
                    continue
                per_channel_kept[c_key] = kept + 1
                other_progs.append(clone_programme(programme, raw_ref))
        except Exception as e:
            print(f"Errore filtraggio sorgente {url}: {e}")

    for ch_id, data in EXPLICIT_FALLBACK_CHANNELS.items():
        if ch_id.lower() not in seen_channels:
            seen_channels.add(ch_id.lower())
            ch_elem = ET.SubElement(root, "channel", attrib={"id": ch_id})
            ET.SubElement(ch_elem, "display-name", attrib={"lang": "it"}).text = data["name"]

        for day in range(-1, KEEP_DAYS_FORWARD + 1):
            for i, (title, desc) in enumerate(data["shows"]):
                start_time = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
                    days=day, hours=i * 6
                )
                stop_time = start_time + timedelta(hours=6)
                if stop_time > now:
                    add_programme(root, ch_id, start_time, stop_time, title, desc)

    for p in sky_uk_progs:
        root.append(p)
    for p in other_progs:
        root.append(p)

    max_bytes = int(MAX_FILE_SIZE_MB * 1024 * 1024)
    batch_size = 250
    while len(ET.tostring(root, encoding="utf-8")) > max_bytes:
        all_progs = root.findall("programme")
        if len(all_progs) <= 200:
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
    print(f"File epg.xml generato! Canali: {len(seen_channels)} | Dimensione: {size_mb:.2f} MB")


if __name__ == "__main__":
    generate_epg()
